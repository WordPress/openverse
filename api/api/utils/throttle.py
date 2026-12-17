import abc
from ipaddress import ip_address

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle as BaseSimpleRateThrottle

import structlog
from redis.exceptions import ConnectionError

from api.constants.media_types import IMAGE_TYPE


logger = structlog.get_logger(__name__)

# The block editor calls the API without a token, always with these filters:
# https://github.com/WordPress/gutenberg/blob/trunk/packages/editor/src/components/media-categories/index.ts
BLOCK_EDITOR_FILTERS = {
    "mature": "false",
    "excluded_source": "flickr,inaturalist,wikimedia",
    "license": "pdm,cc0",
}
BLOCK_EDITOR_PARAMS = {*BLOCK_EDITOR_FILTERS, "q", "page_size"}


def is_block_editor_search(request, view):
    """
    Check whether an image search looks like one from the block editor.

    Browsers add the ``Origin`` header to the editor's requests, and scripts don't
    unless they set it. Any client can copy the header and the parameters, so this
    must not lift the limits per IP address.
    """

    params = request.query_params
    return (
        getattr(view, "media_type", None) == IMAGE_TYPE
        and "Origin" in request.headers
        and params.keys() <= BLOCK_EDITOR_PARAMS
        and all(params.get(key) == val for key, val in BLOCK_EDITOR_FILTERS.items())
    )


class SimpleRateThrottle(BaseSimpleRateThrottle, metaclass=abc.ABCMeta):
    """
    Extends the ``SimpleRateThrottle`` class to provide additional functionality such as
    rate-limit headers in the response.
    """

    def allow_request(self, request, view):
        try:
            is_allowed = super().allow_request(request, view)
        except ConnectionError:
            logger.warning("Redis connect failed, allowing request.")
            is_allowed = True
        view.headers |= self.headers()
        return is_allowed

    def headers(self):
        """
        Get `X-RateLimit-` headers for this particular throttle. Each pair of headers
        contains the limit and the number of requests left in the limit. Since multiple
        rate limits can apply concurrently, the suffix identifies each pair uniquely.
        """
        prefix = "X-RateLimit"
        suffix = self.scope or self.__class__.__name__.lower()
        if hasattr(self, "history"):
            return {
                f"{prefix}-Limit-{suffix}": self.rate,
                f"{prefix}-Available-{suffix}": self.num_requests - len(self.history),
            }
        else:
            return {}

    def has_valid_token(self, request):
        if not request.auth:
            return False

        application = getattr(request.auth, "application", None)
        if application is None:
            return False

        return application.client_id and application.verified

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class AbstractAnonRateThrottle(SimpleRateThrottle, metaclass=abc.ABCMeta):
    """
    Limits the rate of API calls that may be made by a anonymous users.

    The IP address of the request will be used as the unique cache key.
    """

    def get_cache_key(self, request, view):
        # Do not apply this throttle to requests with valid tokens
        if self.has_valid_token(request):
            return None

        if request.headers.get("referrer") == "openverse.org":
            # Use `ov_referrer` throttles instead
            return None

        return super().get_cache_key(request, view)


class AbstractOpenverseReferrerRateThrottle(SimpleRateThrottle, metaclass=abc.ABCMeta):
    """Use a different limit for requests that appear to come from Openverse.org."""

    def get_cache_key(self, request, view):
        # Do not apply this throttle to requests with valid tokens
        if self.has_valid_token(request):
            return None

        if request.headers.get("referrer") != "openverse.org":
            # Use regular anon throttles instead
            return None

        return super().get_cache_key(request, view)


class BurstRateThrottle(AbstractAnonRateThrottle):
    scope = "anon_burst"


class SustainedRateThrottle(AbstractAnonRateThrottle):
    scope = "anon_sustained"


class AnonSearchRateThrottle(SimpleRateThrottle):
    """
    Limits anonymous searches to what testing needs, so that apps register.

    The IP address of the request will be used as the unique cache key. This
    ignores the ``Referrer`` header, which any client can set. Searches from the
    WordPress block editor are exempt.
    """

    scope = "anon_search"

    def get_cache_key(self, request, view):
        # adrf's viewsets don't set ``action``
        action = getattr(view, "action_map", {}).get(request.method.lower())
        if action != "list" or self.has_valid_token(request):
            return None

        if is_block_editor_search(request, view):
            return None

        return super().get_cache_key(request, view)


class SharedNetworkSearchRateThrottle(AnonSearchRateThrottle):
    """
    Limits all anonymous searches from one of ``THROTTLE_SHARED_NETWORKS`` together.

    The network of the request's IP address will be used as the unique cache key.
    """

    scope = "anon_shared_network"

    def get_cache_key(self, request, view):
        if super().get_cache_key(request, view) is None:
            return None

        try:
            address = ip_address(self.get_ident(request))
        except ValueError:
            return None

        for network in settings.THROTTLE_SHARED_NETWORKS:
            if address in network:
                return self.cache_format % {"scope": self.scope, "ident": network}

        return None


class HealthcheckAnonRateThrottle(AbstractAnonRateThrottle):
    scope = "anon_healthcheck"


class AnonThumbnailRateThrottle(AbstractAnonRateThrottle):
    scope = "anon_thumbnail"


class OpenverseReferrerBurstRateThrottle(AbstractOpenverseReferrerRateThrottle):
    scope = "ov_referrer_burst"


class OpenverseReferrerSustainedRateThrottle(AbstractOpenverseReferrerRateThrottle):
    scope = "ov_referrer_sustained"


class OpenverseReferrerAnonThumbnailRateThrottle(AbstractOpenverseReferrerRateThrottle):
    scope = "ov_referrer_thumbnail"


class TenPerDay(AbstractAnonRateThrottle):
    rate = "10/day"


class OnePerSecond(AbstractAnonRateThrottle):
    rate = "1/second"


class AbstractOAuth2IdRateThrottle(SimpleRateThrottle, metaclass=abc.ABCMeta):
    """
    Ties a particular throttling scope from ``settings.py`` to a rate limit model.

    See ``ThrottledApplication.rate_limit_model`` for an explanation of that concept.
    """

    scope: str
    """The name of the scope. Used to retrieve the rate limit from settings."""
    applies_to_rate_limit_model: set[str]
    """
    The set of ``ThrottledApplication.rate_limit_model`` to which the scope applies.

    Use a ``set`` specifically to make checks O(1). All default throttles run on
    almost every single request and must be performant.
    """

    def get_cache_key(self, request, view):
        # Find the client ID associated with the access token.
        if not self.has_valid_token(request):
            return None

        # `self.has_valid_token` call earlier ensures accessing `application` will not fail
        application = request.auth.application

        if application.rate_limit_model not in self.applies_to_rate_limit_model:
            return None

        return self.cache_format % {"scope": self.scope, "ident": application.client_id}


class OAuth2IdThumbnailRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"standard", "enhanced", "frontend"}
    scope = "oauth2_client_credentials_thumbnail"


class OAuth2IdSustainedRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"standard"}
    scope = "oauth2_client_credentials_sustained"


class OAuth2IdBurstRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"standard"}
    scope = "oauth2_client_credentials_burst"


class EnhancedOAuth2IdSustainedRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"enhanced"}
    scope = "enhanced_oauth2_client_credentials_sustained"


class EnhancedOAuth2IdBurstRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"enhanced"}
    scope = "enhanced_oauth2_client_credentials_burst"


class FrontendOAuth2IdSustainedRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"frontend"}
    scope = "frontend_oauth2_client_credentials_sustained"


class FrontendOAuth2IdBurstRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"frontend"}
    scope = "frontend_oauth2_client_credentials_burst"


class ExemptOAuth2IdRateThrottle(AbstractOAuth2IdRateThrottle):
    applies_to_rate_limit_model = {"exempt"}
    scope = "exempt_oauth2_client_credentials"
