import hashlib
import re
from collections import defaultdict
from smtplib import SMTPException
from textwrap import dedent

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.core.mail import EmailMessage, get_connection
from django.db import transaction
from django.urls import reverse

import structlog
from redis.exceptions import ConnectionError

from api.models.oauth import OAuth2Registration, ThrottledApplication


logger = structlog.get_logger(__name__)

EMAIL_TIMEOUT_SECONDS = 10
LINK_MAX_AGE_SECONDS = 24 * 60 * 60
LINK_SALT = "application-deletion"
MAX_LINK_EMAILS_PER_HOUR = 3


def get_deletable_application(registration, *, lock=False):
    # Register assigns the same name, but only registration names are unique.
    applications = ThrottledApplication.objects.filter(name=registration.name)
    if lock:
        applications = applications.select_for_update()
    try:
        application = applications.get()
    except (
        ThrottledApplication.DoesNotExist,
        ThrottledApplication.MultipleObjectsReturned,
    ):
        return None
    if application.rate_limit_model in ("exempt", "frontend"):
        return None
    return application


def get_label(application):
    # Anyone can register someone else's address, so a name chosen by the
    # registrant is only sent to verified addresses.
    name = f' "{application.name}"' if application.verified else ""
    return f"application{name} (client ID {application.client_id})"


def delete_registration(registration):
    """
    Delete a registration with its application and access tokens.

    :return: the label of the deleted application, or ``None`` if it can't be deleted
    """
    with transaction.atomic():
        application = get_deletable_application(registration, lock=True)
        if application is None:
            return None
        label = get_label(application)
        application.delete()
        registration.delete()
    return label


def send_email(recipient, subject, body, *, to=None):
    """
    Send an email that people can reply to.

    :param to: the address to show in the ``To`` header instead of the recipient
    :return: whether the mail server accepted the email
    """
    message = EmailMessage(
        subject=subject,
        body=body,
        from_email=settings.EMAIL_SENDER,
        to=[recipient],
        reply_to=[settings.CONTACT_EMAIL],
        headers={"To": to or recipient},
        connection=get_connection(timeout=EMAIL_TIMEOUT_SECONDS),
    )
    try:
        message.send()
    except (SMTPException, OSError):
        # The exception can contain the email address, so it isn't logged.
        logger.error("Failed to send an application deletion email.")
        return False
    return True


def send_confirmation(email, label):
    """
    Confirm a deletion to the owner, with a copy to the Openverse inbox.

    :return: the addresses that the confirmation couldn't be sent to
    """
    body = dedent(
        f"""
        Hello,

        We have permanently deleted your Openverse API {label},
        its credentials and its registration details, including your email
        address.

        Technical logs and database backups may still contain some of this
        data until they expire. We keep this email as a record of the
        deletion.

        If you have any questions, please reply to this email.

        Openverse
        """
    ).strip()
    subject = "Your Openverse API registration has been deleted"

    # The copy is a separate message because SMTP only reports an error when
    # all recipients of a message are refused.
    return [
        recipient
        for recipient in (email, settings.CONTACT_EMAIL)
        if not send_email(recipient, subject, body, to=email)
    ]


def send_deletion_links(email):
    """
    Email the owner a deletion link for each application registered with an address.

    Run this in the background, so that the response is the same for every address.
    """
    if _is_mailbox_limited(email):
        return

    # Case-insensitive matching can treat different mailboxes as equal, so links
    # are only sent to the address that was registered.
    registrations = defaultdict(list)
    for registration in OAuth2Registration.objects.filter(email__iexact=email):
        registrations[registration.email].append(registration)

    for address, owned in registrations.items():
        send_email(
            address, "Delete your Openverse API applications", _get_links_body(owned)
        )


def _is_mailbox_limited(email):
    # Addresses that only differ in the part after the `+` share a mailbox
    mailbox = re.sub(r"\+[^@]*@", "@", email.lower())
    key = f"deletion_links_{hashlib.sha256(mailbox.encode()).hexdigest()}"
    try:
        cache.add(key, 0, timeout=60 * 60)
        return cache.incr(key) > MAX_LINK_EMAILS_PER_HOUR
    except ConnectionError:
        logger.warning("Redis connect failed, allowing deletion email.")
        return False


def _get_links_body(registrations):
    items = []
    for registration in registrations:
        if application := get_deletable_application(registration):
            token = signing.dumps(
                {"id": registration.pk, "client_id": application.client_id},
                salt=LINK_SALT,
            )
            path = reverse("confirm-deletion", args=[token])
            label = get_label(application)
            items.append(f"Delete {label}:\n{settings.CANONICAL_ORIGIN}{path}")
        else:
            items.append(
                "One application can't be deleted with a link. Reply to this email "
                "and we will help you."
            )

    return "\n\n".join(
        [
            "Someone asked to delete the Openverse API applications registered with "
            "this email address. To delete an application, open its link and confirm. "
            "The links work for 24 hours.",
            *items,
            "If it wasn't you, you can ignore this email. Nothing is deleted until "
            "you confirm.",
            "Openverse",
        ]
    )


def get_registration_from_token(token):
    """
    Find the registration that a deletion link is for.

    :return: the registration and its application, or ``None`` if the link is
        invalid, expired or already used
    """
    try:
        data = signing.loads(token, salt=LINK_SALT, max_age=LINK_MAX_AGE_SECONDS)
    except signing.BadSignature:
        return None
    registration = OAuth2Registration.objects.filter(pk=data["id"]).first()
    if registration is None:
        return None
    application = get_deletable_application(registration)
    if application is None or application.client_id != data["client_id"]:
        return None
    return registration, application
