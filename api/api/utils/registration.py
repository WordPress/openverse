from datetime import timedelta

from django.db import connection
from django.db.models import Func, Value
from django.db.models.functions import Lower
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from api.models import OAuth2Registration, OAuth2Verification, ThrottledApplication


MAX_VERIFIED_APPLICATIONS = 5
MAX_PENDING_EMAILS_PER_HOUR = 5
MAILBOX_TAG = r"\+[^@]*@"


def mailbox(field):
    """Normalize stored and submitted addresses with the same PostgreSQL rules."""
    return Lower(Func(field, Value(MAILBOX_TAG), Value("@"), function="regexp_replace"))


def lock_mailbox(email):
    """Call inside the transaction that creates or verifies the application."""
    # There may be no registration to lock yet. Serialize both operations for
    # the same mailbox until commit, including requests using different tags.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended("
            "lower(regexp_replace(%s, %s, '@')), 0))",
            [email, MAILBOX_TAG],
        )


def check_verified_limit(email):
    """
    Raise an error if the mailbox has too many verified applications.

    Only call this for people who can read the mailbox. The error would tell anyone
    else that the address is registered.
    """
    registrations = OAuth2Registration.objects.alias(address=mailbox("email")).filter(
        address=mailbox(Value(email))
    )
    verified = ThrottledApplication.objects.filter(
        name__in=registrations.values("name"), verified=True
    )
    if verified.count() >= MAX_VERIFIED_APPLICATIONS:
        raise ValidationError(
            {
                "email": (
                    "This email address has reached the limit of "
                    f"{MAX_VERIFIED_APPLICATIONS} verified applications."
                )
            }
        )


def can_send_verification_email(email):
    pending = OAuth2Verification.objects.alias(address=mailbox("email")).filter(
        address=mailbox(Value(email)),
        associated_application__created__gt=timezone.now() - timedelta(hours=1),
    )
    return pending.count() < MAX_PENDING_EMAILS_PER_HOUR
