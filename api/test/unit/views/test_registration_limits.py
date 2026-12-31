import pytest

from test.factory.models.oauth2 import (
    OAuth2RegistrationFactory,
    OAuth2VerificationFactory,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email, expected_status",
    [
        ("first.last@example.org", 400),
        ("First.Last+new@example.org", 400),
        ("firstxlast@example.org", 201),
        ("first.last@example.com", 201),
    ],
)
def test_registration_is_limited_by_verified_applications(
    api_client, email, expected_status
):
    for idx in range(5):
        OAuth2RegistrationFactory.create(
            email=f"first.last+{idx}@example.org", application__verified=True
        )

    data = {"name": "New app", "description": "An app", "email": email}
    res = api_client.post("/v1/auth_tokens/register/", data)

    assert res.status_code == expected_status


@pytest.mark.django_db
def test_registration_is_limited_by_pending_verification_emails(api_client, mailoutbox):
    OAuth2VerificationFactory.create_batch(5, email="ann+old@example.org")

    data = {"name": "New app", "description": "An app", "email": "ann@example.org"}
    res = api_client.post("/v1/auth_tokens/register/", data)

    assert res.status_code == 400
    assert len(mailoutbox) == 0
