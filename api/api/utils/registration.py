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


def check_mailbox_limits(email, *, registering):
    """Call inside the transaction that creates or verifies the application."""
    # There may be no registration to lock yet. Serialize both operations for
    # the same mailbox until commit, including requests using different tags.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended("
            "lower(regexp_replace(%s, %s, '@')), 0))",
            [email, MAILBOX_TAG],
        )

    address = mailbox(Value(email))
    registrations = OAuth2Registration.objects.alias(address=mailbox("email")).filter(
        address=address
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

    if registering:
        pending = OAuth2Verification.objects.alias(address=mailbox("email")).filter(
            address=address,
            associated_application__created__gt=timezone.now() - timedelta(hours=1),
        )
        if pending.count() >= MAX_PENDING_EMAILS_PER_HOUR:
            raise ValidationError(
                {"email": "Too many verification emails. Try again in an hour."}
            )
