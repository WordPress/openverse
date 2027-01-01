import base64
import uuid

from django.conf import settings
from django.urls import reverse

import pytest
from oauth2_provider.models import AccessToken

from api.constants import restricted_features
from api.models import OAuth2Verification, ThrottledApplication
from api.utils.throttle import TokenBurstRateThrottle


pytestmark = pytest.mark.django_db

cache_availability_params = pytest.mark.parametrize(
    "is_cache_reachable, cache_name",
    [(True, "oauth_cache"), (False, "unreachable_oauth_cache")],
)
# This parametrize decorator runs the test function with two scenarios:
# - one where the API can connect to Redis
# - one where it cannot and raises ``ConnectionError``
# The fixtures referenced here are defined below.


@pytest.fixture(autouse=True)
def oauth_cache(django_cache, monkeypatch):
    cache = django_cache
    monkeypatch.setattr("rest_framework.throttling.SimpleRateThrottle.cache", cache)
    yield cache


@pytest.fixture
def unreachable_oauth_cache(unreachable_django_cache, monkeypatch):
    cache = unreachable_django_cache
    monkeypatch.setattr("api.views.oauth2_views.cache", cache)
    yield cache


@pytest.fixture
def test_auth_tokens_registration(api_client):
    data = {
        "name": f"INTEGRATION TEST APPLICATION {uuid.uuid4()}",
        "description": "A key for testing the OAuth2 registration process.",
        "email": "example@example.org",
    }
    res = api_client.post(
        "/v1/auth_tokens/register/",
        data,
        verify=False,
    )
    assert res.status_code == 201
    res_data = res.json()
    return res_data


@pytest.fixture
def test_auth_token_exchange(api_client, test_auth_tokens_registration):
    api_client_id = test_auth_tokens_registration["client_id"]
    api_client_secret = test_auth_tokens_registration["client_secret"]
    data = {
        "client_id": api_client_id,
        "client_secret": api_client_secret,
        "grant_type": "client_credentials",
    }

    res = api_client.post(
        "/v1/auth_tokens/token/",
        data,
        "multipart",
        verify=False,
    )
    res_data = res.json()
    assert "access_token" in res_data
    return res_data


def test_auth_token_exchange_unsupported_method(api_client):
    res = api_client.get(
        "/v1/auth_tokens/token/",
        verify=False,
    )
    assert res.status_code == 405
    assert res.json()["detail"] == 'Method "GET" not allowed.'


def _integration_verify_most_recent_token(api_client):
    verify = OAuth2Verification.objects.last()
    code = verify.code
    path = reverse("verify-email", args=[code])
    return api_client.get(path)


@pytest.mark.parametrize(
    "rate_limit_model",
    [x[0] for x in ThrottledApplication.RATE_LIMIT_MODELS],
)
@cache_availability_params
@pytest.mark.skipif(
    "localhost" not in settings.CANONICAL_DOMAIN,
    reason=(
        "This test needs to cheat by looking in the database,"
        " so it needs to skip in non-local environments where"
        " that isn't possible."
    ),
)
def test_auth_email_verification(
    request,
    api_client,
    oauth_cache,
    is_cache_reachable,
    cache_name,
    rate_limit_model,
    test_auth_token_exchange,
):
    res = _integration_verify_most_recent_token(api_client)
    assert res.status_code == 200
    test_auth_rate_limit_reporting(
        request,
        api_client,
        oauth_cache,
        is_cache_reachable,
        cache_name,
        rate_limit_model,
        test_auth_token_exchange,
        verified=True,
    )


@pytest.mark.parametrize(
    "rate_limit_model",
    [x[0] for x in ThrottledApplication.RATE_LIMIT_MODELS],
)
@cache_availability_params
def test_auth_rate_limit_reporting(
    request,
    api_client,
    oauth_cache,
    is_cache_reachable,
    cache_name,
    rate_limit_model,
    test_auth_token_exchange,
    verified=False,
):
    request.getfixturevalue(cache_name)

    # We're anonymous still, so forget the token request, which counts towards
    # the same limit of one request per second.
    oauth_cache.clear()
    token = test_auth_token_exchange["access_token"]
    application = AccessToken.objects.get(token=token).application
    application.rate_limit_model = rate_limit_model
    application.save()
    res = api_client.get("/v1/rate_limit/", HTTP_AUTHORIZATION=f"Bearer {token}")
    res_data = res.json()
    if is_cache_reachable:
        assert res.status_code == 200
    else:
        assert res.status_code == 424
        assert res_data["requests_this_minute"] is None
        assert res_data["requests_today"] is None

    if verified:
        assert res_data["rate_limit_model"] == rate_limit_model
        assert res_data["verified"] is True
    else:
        assert res_data["rate_limit_model"] == rate_limit_model
        assert res_data["verified"] is False


@pytest.mark.parametrize(
    "sort_dir, exp_indexed_on",
    [
        ("desc", "2022-12-31"),
        ("asc", "2022-01-01"),
    ],
)
def test_sorting_authed(api_client, test_auth_token_exchange, sort_dir, exp_indexed_on):
    token = test_auth_token_exchange["access_token"]
    query_params = {
        "unstable__sort_by": "indexed_on",
        "unstable__sort_dir": sort_dir,
    }
    res = api_client.get(
        "/v1/images/", query_params, HTTP_AUTHORIZATION=f"Bearer {token}"
    )
    assert res.status_code == 200

    res_data = res.json()
    indexed_on = res_data["results"][0]["indexed_on"][:10]  # ``indexed_on`` is ISO.
    assert indexed_on == exp_indexed_on


@pytest.mark.parametrize(
    "authority_boost, exp_source",
    [
        ("1.0", "stocksnap"),
        ("0.0", "flickr"),  # Authority boost is disabled
    ],
)
def test_authority_authed(
    api_client, test_auth_token_exchange, authority_boost, exp_source
):
    token = test_auth_token_exchange["access_token"]
    query_params = {
        "q": "cat",
        "unstable__authority": "true",
        "unstable__authority_boost": authority_boost,
    }
    res = api_client.get(
        "/v1/images/", query_params, HTTP_AUTHORIZATION=f"Bearer {token}"
    )
    assert res.status_code == 200

    res_data = res.json()
    source = res_data["results"][0]["source"]
    assert source == exp_source


def test_invalid_credentials_401(api_client):
    res = api_client.get(
        "/v1/images/", HTTP_AUTHORIZATION="Bearer thisIsNot_ARealToken"
    )
    assert res.status_code == 401


def test_revoked_application_access(api_client, test_auth_token_exchange):
    token = test_auth_token_exchange["access_token"]
    application = AccessToken.objects.get(token=token).application
    application.save()

    res = api_client.get("/v1/images/", HTTP_AUTHORIZATION=f"Bearer {token}")

    assert res.status_code == 200

    # Now revoke access
    application.revoked = True
    application.save()

    res = api_client.get("/v1/images/", HTTP_AUTHORIZATION=f"Bearer {token}")

    assert res.status_code == 403


@pytest.mark.parametrize(
    "level, page_size_modification, allowed",
    (
        config
        for level in restricted_features.ACCESS_LEVELS
        for config in (
            (level, -1, True),
            (level, 0, True),
            (level, +1, False),
        )
    ),
)
def test_page_size_privileges(
    api_client, test_auth_token_exchange, level, page_size_modification, allowed
):
    if level == restricted_features.ANONYMOUS:
        authorization = ""
    else:
        token = test_auth_token_exchange["access_token"]
        application = AccessToken.objects.get(token=token).application

        if level == restricted_features.PRIVILEGED:
            application.privileges.append(restricted_features.MAX_PAGE_SIZE.slug)

        application.save()
        authorization = f"Bearer {token}"

    limit = getattr(restricted_features.MAX_PAGE_SIZE, level)

    res = api_client.get(
        "/v1/images/",
        {"page_size": limit + page_size_modification},
        HTTP_AUTHORIZATION=authorization,
    )

    if allowed:
        assert res.status_code == 200
    elif level != restricted_features.PRIVILEGED:
        assert res.status_code == 401
    else:
        # When privileged, the request errors on bad request, rather than unauthorized
        # maybe we should just always use bad request instead?
        assert res.status_code == 400


@pytest.mark.parametrize(
    "level, pagination_depth_modification, allowed",
    (
        config
        for level in restricted_features.ACCESS_LEVELS
        for config in (
            (level, -1, True),
            (level, 0, True),
            (level, +1, False),
        )
    ),
)
def test_pagination_depth_privileges(
    api_client, test_auth_token_exchange, level, pagination_depth_modification, allowed
):
    if level == restricted_features.ANONYMOUS:
        authorization = ""
    else:
        token = test_auth_token_exchange["access_token"]
        application = AccessToken.objects.get(token=token).application

        if level == restricted_features.PRIVILEGED:
            application.privileges.append(restricted_features.MAX_RESULT_COUNT.slug)

        application.save()
        authorization = f"Bearer {token}"

    depth_limit = getattr(restricted_features.MAX_RESULT_COUNT, level)

    page_size_limit = restricted_features.MAX_PAGE_SIZE.anonymous

    last_page = int(depth_limit / page_size_limit)

    res = api_client.get(
        "/v1/images/",
        {
            "page_size": page_size_limit,
            "page": last_page + pagination_depth_modification,
        },
        HTTP_AUTHORIZATION=authorization,
    )

    if allowed:
        assert res.status_code == 200
    elif level != restricted_features.PRIVILEGED:
        assert res.status_code == 401
    else:
        # When privileged, the request errors on bad request, rather than unauthorized
        # maybe we should just always use bad request instead?
        assert res.status_code == 400


def test_registration_limit_applies_to_all_clients(api_client):
    for idx in range(11):
        res = api_client.post(
            "/v1/auth_tokens/register/",
            {
                "name": f"Throttle test {idx}",
                "description": "A key for testing the registration limit.",
                "email": f"example{idx}@example.org",
            },
            headers={"Referrer": "openverse.org"},
        )
        assert res.status_code == (429 if idx == 10 else 201)


def test_token_limit_is_per_client_id(api_client, monkeypatch):
    monkeypatch.setattr(TokenBurstRateThrottle, "rate", "1/day", raising=False)

    def request_token(client_id):
        return api_client.post(
            "/v1/auth_tokens/token/",
            {
                "client_id": client_id,
                "client_secret": "wrong",
                "grant_type": "client_credentials",
            },
        ).status_code

    assert request_token("first") == 401
    assert request_token("first") == 429
    assert request_token("second") == 401


def test_token_request_rejects_two_sets_of_credentials(
    api_client, test_auth_tokens_registration
):
    client_id = test_auth_tokens_registration["client_id"]
    client_secret = test_auth_tokens_registration["client_secret"]
    form = {"grant_type": "client_credentials"}
    form_credentials = {"client_id": client_id, "client_secret": client_secret}

    def request_token(data, header_credentials=None):
        headers = {}
        if header_credentials:
            encoded = base64.b64encode(header_credentials.encode()).decode()
            headers["Authorization"] = f"Basic {encoded}"
        return api_client.post("/v1/auth_tokens/token/", data, headers=headers)

    assert request_token(form | form_credentials).status_code == 200
    assert request_token(form, f"{client_id}:{client_secret}").status_code == 200

    res = request_token(form | form_credentials, "made-up:secret")
    assert res.status_code == 400
    assert res.json()["error"] == "invalid_request"
