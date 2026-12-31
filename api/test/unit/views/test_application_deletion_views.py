import re

import pytest

from api.models import OAuth2Registration, ThrottledApplication
from test.factory.models.oauth2 import AccessTokenFactory, OAuth2RegistrationFactory


pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def send_emails_immediately(monkeypatch):
    monkeypatch.setattr(
        "api.views.application_deletion_views.run_in_background",
        lambda func, *args: func(*args),
    )


def test_owner_can_delete_application_with_access_token(api_client, mailoutbox):
    registration = OAuth2RegistrationFactory.create(application=True)
    other = OAuth2RegistrationFactory.create(application=True)
    application = ThrottledApplication.objects.get(name=registration.name)
    token = AccessTokenFactory.create(application=application, scope="read write")

    res = api_client.delete(
        "/v1/auth_tokens/application/", HTTP_AUTHORIZATION=f"Bearer {token.token}"
    )

    assert res.status_code == 204
    assert OAuth2Registration.objects.get() == other
    assert ThrottledApplication.objects.get().name == other.name
    assert mailoutbox[0].to == [registration.email]


def test_owner_can_delete_application_with_emailed_link(api_client, mailoutbox):
    registration = OAuth2RegistrationFactory.create(application=True)

    api_client.post("/v1/auth_tokens/delete/", {"email": registration.email})
    link = re.search(r"https?://\S+", mailoutbox[0].body).group()

    # Opening the link doesn't delete anything, because mail scanners do that too
    assert api_client.get(link).status_code == 200
    assert OAuth2Registration.objects.filter(pk=registration.pk).exists()

    assert api_client.post(link).status_code == 200
    assert not OAuth2Registration.objects.filter(pk=registration.pk).exists()
    assert not ThrottledApplication.objects.filter(name=registration.name).exists()


def test_deletion_request_does_not_reveal_registered_addresses(api_client, mailoutbox):
    OAuth2RegistrationFactory.create(email="ann@example.org", application=True)

    registered, unregistered = (
        api_client.post("/v1/auth_tokens/delete/", {"email": email})
        for email in ("ann@example.org", "bob@example.org")
    )

    assert registered.status_code == unregistered.status_code == 202
    assert registered.json() == unregistered.json()
    assert [email.to for email in mailoutbox] == [["ann@example.org"]]
