from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.db import connections
from django.utils import timezone
from rest_framework.test import APIRequestFactory

import pytest

from api.models import OAuth2Registration, OAuth2Verification, ThrottledApplication
from api.views.oauth2_views import Register, VerifyEmail
from test.factory.models.oauth2 import (
    OAuth2RegistrationFactory,
    OAuth2VerificationFactory,
)


@pytest.fixture(autouse=True)
def isolate_mailbox_limits(monkeypatch):
    monkeypatch.setattr(Register, "throttle_classes", ())
    monkeypatch.setattr(VerifyEmail, "throttle_classes", ())


def register(email, name="New app"):
    request = APIRequestFactory().post(
        "/", {"name": name, "description": "Test", "email": email}
    )
    return Register.as_view()(request)


def verified_applications(count):
    for idx in range(count):
        OAuth2RegistrationFactory.create(
            email=f"first.last+{idx}@example.org", application__verified=True
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("email", "status"),
    [
        ("first.last@example.org", 400),
        ("First.Last+new@example.org", 400),
        ("firstxlast@example.org", 201),
        ("first.last@example.com", 201),
    ],
)
def test_verified_limit(email, status):
    verified_applications(5)
    assert register(email).status_code == status


@pytest.mark.django_db
def test_pending_mail_limit_expires_without_consuming_verified_slots(mailoutbox):
    for i in range(5):
        assert register(f"Ann+{i}@example.org", f"App {i}").status_code == 201
    assert register("ann@example.org").status_code == 400
    assert len(mailoutbox) == OAuth2Registration.objects.count() == 5
    ThrottledApplication.objects.update(created=timezone.now() - timedelta(hours=2))
    assert register("ann@example.org").status_code == 201
    assert len(mailoutbox) == 6


@pytest.mark.django_db(transaction=True)
def test_concurrent_verifications_share_the_last_slot():
    verified_applications(4)
    codes = []
    for address in ("First.Last+a@example.org", "first.last@example.org"):
        registration = OAuth2RegistrationFactory.create(email=address, application=True)
        app = ThrottledApplication.objects.get(name=registration.name)
        codes.append(
            OAuth2VerificationFactory.create(
                email=address, associated_application=app
            ).code
        )
    barrier = Barrier(2)

    def verify(code):
        try:
            request = APIRequestFactory().get("/")
            barrier.wait(timeout=10)
            return VerifyEmail.as_view()(request, code=code).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(verify, codes)) == [200, 400]
    assert ThrottledApplication.objects.filter(verified=True).count() == 5
    assert OAuth2Verification.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_registrations_share_the_last_email_slot(mailoutbox):
    for i in range(4):
        assert register("ann@example.org", f"App {i}").status_code == 201
    barrier = Barrier(2)

    def submit(address):
        try:
            barrier.wait(timeout=10)
            return register(address, address).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = pool.map(submit, ("Ann+new@example.org", "ann@example.org"))
        assert sorted(statuses) == [201, 400]
    assert len(mailoutbox) == OAuth2Verification.objects.count() == 5
