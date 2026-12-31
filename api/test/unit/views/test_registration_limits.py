import pytest

from test.factory.models.oauth2 import (
    OAuth2RegistrationFactory,
    OAuth2VerificationFactory,
)


pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "email, expected_status",
    [
        ("first.last@example.org", 400),
        ("First.Last+new@example.org", 400),
        ("firstxlast@example.org", 200),
        ("first.last@example.com", 200),
    ],
)
def test_verification_is_limited_by_verified_applications(
    api_client, email, expected_status
):
    for idx in range(5):
        OAuth2RegistrationFactory.create(
            email=f"first.last+{idx}@example.org", application__verified=True
        )
    verification = OAuth2VerificationFactory.create(email=email)

    res = api_client.get(f"/v1/auth_tokens/verify/{verification.code}/")

    assert res.status_code == expected_status


def test_registration_does_not_reveal_pending_verification_emails(
    api_client, mailoutbox, monkeypatch
):
    monkeypatch.setattr(
        "api.views.oauth2_views.run_in_background", lambda func, *args: func(*args)
    )
    OAuth2VerificationFactory.create_batch(5, email="ann+old@example.org")

    limited, allowed = (
        api_client.post(
            "/v1/auth_tokens/register/",
            {"name": f"App for {email}", "description": "An app", "email": email},
        )
        for email in ("ann@example.org", "bob@example.org")
    )

    assert limited.status_code == allowed.status_code == 201
    assert limited.json()["msg"] == allowed.json()["msg"]
    assert [email.to for email in mailoutbox] == [["bob@example.org"]]
