import pytest

from api.models import OAuth2Registration
from api.serializers.oauth2_serializers import (
    MAX_APPLICATIONS_PER_EMAIL,
    OAuth2RegistrationSerializer,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("email", "is_valid"),
    [
        ("first.last@example.org", False),
        ("First.Last+new@example.org", False),
        ("firstxlast@example.org", True),
        ("first.last@example.com", True),
    ],
)
def test_registrations_per_mailbox_are_limited(email, is_valid):
    for idx in range(MAX_APPLICATIONS_PER_EMAIL):
        OAuth2Registration.objects.create(
            name=f"App {idx}",
            description="An app",
            email=f"first.last+{idx}@example.org",
        )

    serializer = OAuth2RegistrationSerializer(
        data={"name": "New app", "description": "An app", "email": email}
    )

    assert serializer.is_valid() is is_valid
