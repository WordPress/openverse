from django.urls import reverse

import pytest

from api.models import OAuth2Registration, ThrottledApplication
from test.factory.models.oauth2 import OAuth2RegistrationFactory


@pytest.mark.django_db(transaction=True)
def test_deleting_registration_deletes_application_and_emails_owner(
    admin_client, mailoutbox, settings
):
    registration = OAuth2RegistrationFactory.create(application=True)
    url = reverse("admin:api_oauth2registration_delete", args=[registration.pk])

    admin_client.post(url, {"post": "yes"})

    assert not OAuth2Registration.objects.filter(pk=registration.pk).exists()
    assert not ThrottledApplication.objects.filter(name=registration.name).exists()
    assert [email.to for email in mailoutbox] == [
        [registration.email],
        [settings.CONTACT_EMAIL],
    ]
