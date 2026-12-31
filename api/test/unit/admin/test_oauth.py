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

    log_entry = LogEntry.objects.get()
    assert registration.email not in log_entry.object_repr
    assert registration.name not in log_entry.object_repr
