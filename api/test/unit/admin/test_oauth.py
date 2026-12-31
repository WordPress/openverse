from django.contrib.admin.models import LogEntry
from django.urls import reverse

import pytest

from api.models import OAuth2Registration, ThrottledApplication
from test.factory.models.oauth2 import AccessTokenFactory, OAuth2RegistrationFactory


@pytest.mark.django_db(transaction=True)
def test_deleting_registration_deletes_application_and_sends_email(
    admin_client, mailoutbox, settings
):
    registration = OAuth2RegistrationFactory.create(application=True)
    other = OAuth2RegistrationFactory.create(application=True)
    application = ThrottledApplication.objects.get(name=registration.name)
    token = AccessTokenFactory.create(application=application)

    list_url = reverse("admin:api_oauth2registration_changelist")
    results = admin_client.get(list_url, {"q": application.client_id})
    assert list(results.context["cl"].queryset) == [registration]

    url = reverse("admin:api_oauth2registration_delete", args=[registration.pk])
    assert application.client_id in admin_client.get(url).content.decode()
    response = admin_client.post(url, {"post": "yes"})

    assert response.status_code == 302
    assert list(OAuth2Registration.objects.all()) == [other]
    assert [a.name for a in ThrottledApplication.objects.all()] == [other.name]
    assert not type(token).objects.filter(pk=token.pk).exists()

    (email,) = mailoutbox
    assert email.to == [registration.email]
    assert email.cc == [settings.CONTACT_EMAIL]
    assert registration.name in email.body
    assert application.client_id in email.body

    log_entry = LogEntry.objects.get()
    assert registration.email not in log_entry.object_repr
    assert registration.name not in log_entry.object_repr


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rates", [(), ("standard", "standard"), ("exempt",), ("frontend",)]
)
def test_deletion_requires_one_unprotected_application(admin_client, mailoutbox, rates):
    registration = OAuth2RegistrationFactory.create()
    applications = [
        ThrottledApplication.objects.create(
            name=registration.name, rate_limit_model=rate
        )
        for rate in rates
    ]
    tokens = [AccessTokenFactory.create(application=app) for app in applications]
    url = reverse("admin:api_oauth2registration_delete", args=[registration.pk])
    assert admin_client.get(url).status_code == 403
    assert admin_client.post(url, {"post": "yes"}).status_code == 403
    registration.refresh_from_db()
    for record in applications + tokens:
        record.refresh_from_db()
    assert not mailoutbox


@pytest.mark.django_db(transaction=True)
def test_email_failure_does_not_undo_deletion(admin_client, monkeypatch):
    registration = OAuth2RegistrationFactory.create(application=True)
    url = reverse("admin:api_oauth2registration_delete", args=[registration.pk])

    def fail_delivery(self):
        raise OSError

    monkeypatch.setattr("api.admin.oauth.EmailMessage.send", fail_delivery)
    response = admin_client.post(url, {"post": "yes"}, follow=True)
    assert b"Please send it from the Openverse inbox" in response.content
    assert not OAuth2Registration.objects.filter(pk=registration.pk).exists()
    assert not ThrottledApplication.objects.filter(name=registration.name).exists()
