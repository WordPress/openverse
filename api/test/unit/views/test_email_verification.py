import pytest
from structlog.testing import capture_logs

from api.models import OAuth2Verification
from test.factory.models.oauth2 import OAuth2VerificationFactory


pytestmark = pytest.mark.django_db

INVALID_CODE_MSG = (
    "Invalid verification code. Did you validate your credentials already?"
)


def _verify(api_client, code):
    return api_client.get(f"/v1/auth_tokens/verify/{code}/")


def test_missing_verification_code_is_a_logged_client_error(api_client):
    with capture_logs() as logs:
        res = _verify(api_client, "not-a-real-code")

    assert res.status_code == 400
    assert res.json()["msg"] == INVALID_CODE_MSG
    assert {
        "event": "OAuth email verification code was not found.",
        "log_level": "warning",
    } in logs


def test_reused_verification_code_is_a_logged_client_error(api_client):
    verification = OAuth2VerificationFactory.create()
    application = verification.associated_application
    code = verification.code

    first = _verify(api_client, code)

    assert first.status_code == 200
    application.refresh_from_db()
    assert application.verified is True
    assert not OAuth2Verification.objects.filter(code=code).exists()

    with capture_logs() as logs:
        second = _verify(api_client, code)

    assert second.status_code == 400
    assert second.json()["msg"] == INVALID_CODE_MSG
    application.refresh_from_db()
    assert application.verified is True
    assert {
        "event": "OAuth email verification code was not found.",
        "log_level": "warning",
    } in logs
