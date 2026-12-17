from ipaddress import ip_network

from decouple import Csv, config

from conf.settings.base import INSTALLED_APPS


if "rest_framework" not in INSTALLED_APPS:
    INSTALLED_APPS.append("rest_framework")


THROTTLE_ANON_BURST = config("THROTTLE_ANON_BURST", default="5/hour")
THROTTLE_ANON_SUSTAINED = config("THROTTLE_ANON_SUSTAINED", default="100/day")
THROTTLE_ANON_THUMBS = config("THROTTLE_ANON_THUMBS", default="150/minute")
THROTTLE_OAUTH2_THUMBS = config("THROTTLE_OAUTH2_THUMBS", default="500/minute")
THROTTLE_ANON_HEALTHCHECK = config("THROTTLE_ANON_HEALTHCHECK", default="3/minute")
# The openverse.org frontend sends the requests of all its users with one key.
# Live environments should size these from the frontend's request rate.
THROTTLE_FRONTEND_BURST = config("THROTTLE_FRONTEND_BURST", default="3000/min")
THROTTLE_FRONTEND_SUSTAINED = config(
    "THROTTLE_FRONTEND_SUSTAINED", default="2000000/day"
)

THROTTLE_OV_REFERRER_BURST = config(
    "THROTTLE_OV_REFERRER_BURST", default=THROTTLE_ANON_BURST
)
THROTTLE_OV_REFERRER_SUSTAINED = config(
    "THROTTLE_OV_REFERRER_SUSTAINED", default=THROTTLE_ANON_SUSTAINED
)
THROTTLE_OV_REFERRER_THUMBS = config(
    "THROTTLE_OV_REFERRER_THUMBS", default=THROTTLE_ANON_THUMBS
)

# Anonymous searches are for the WordPress block editor, which is exempt from this
# limit, and for testing. Unset means no limit other than the ones above.
THROTTLE_ANON_SEARCH = config("THROTTLE_ANON_SEARCH", default=None)

# Clients in these networks send each request from a different address, so the
# limits per IP address don't hold them back. All anonymous searches from one
# network share a single limit instead, which leaves only enough for testing.
# Searches from the WordPress block editor are exempt.
# 2606:54c1::/32 is a Cloudflare range with the shared exit addresses of many
# unrelated scripts.
THROTTLE_SHARED_NETWORKS = config(
    "THROTTLE_SHARED_NETWORKS",
    default="2606:54c1::/32",
    cast=Csv(cast=ip_network, post_process=tuple),
)
THROTTLE_ANON_SHARED_NETWORK = config("THROTTLE_ANON_SHARED_NETWORK", default="1/min")

DEFAULT_THROTTLE_RATES = {
    "anon_burst": THROTTLE_ANON_BURST,
    "anon_sustained": THROTTLE_ANON_SUSTAINED,
    "anon_healthcheck": THROTTLE_ANON_HEALTHCHECK,
    "anon_thumbnail": THROTTLE_ANON_THUMBS,
    "anon_search": THROTTLE_ANON_SEARCH,
    "anon_shared_network": THROTTLE_ANON_SHARED_NETWORK,
    "ov_referrer_burst": THROTTLE_OV_REFERRER_BURST,
    "ov_referrer_sustained": THROTTLE_OV_REFERRER_SUSTAINED,
    "ov_referrer_thumbnail": THROTTLE_OV_REFERRER_THUMBS,
    "oauth2_client_credentials_thumbnail": THROTTLE_OAUTH2_THUMBS,
    "oauth2_client_credentials_sustained": "10000/day",
    "oauth2_client_credentials_burst": "100/min",
    "enhanced_oauth2_client_credentials_sustained": "20000/day",
    "enhanced_oauth2_client_credentials_burst": "200/min",
    "frontend_oauth2_client_credentials_sustained": THROTTLE_FRONTEND_SUSTAINED,
    "frontend_oauth2_client_credentials_burst": THROTTLE_FRONTEND_BURST,
    # ``None`` completely bypasses the rate limiting
    "exempt_oauth2_client_credentials": None,
}

DEFAULT_THROTTLE_CLASSES = (
    "api.utils.throttle.BurstRateThrottle",
    "api.utils.throttle.SustainedRateThrottle",
    "api.utils.throttle.AnonSearchRateThrottle",
    "api.utils.throttle.SharedNetworkSearchRateThrottle",
    "api.utils.throttle.OpenverseReferrerBurstRateThrottle",
    "api.utils.throttle.OpenverseReferrerSustainedRateThrottle",
    "api.utils.throttle.OAuth2IdBurstRateThrottle",
    "api.utils.throttle.OAuth2IdSustainedRateThrottle",
    "api.utils.throttle.EnhancedOAuth2IdBurstRateThrottle",
    "api.utils.throttle.EnhancedOAuth2IdSustainedRateThrottle",
    "api.utils.throttle.FrontendOAuth2IdBurstRateThrottle",
    "api.utils.throttle.FrontendOAuth2IdSustainedRateThrottle",
    "api.utils.throttle.ExemptOAuth2IdRateThrottle",
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("conf.oauth2_extensions.OAuth2Authentication",),
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.URLPathVersioning",
    "DEFAULT_RENDERER_CLASSES": (
        "rest_framework.renderers.JSONRenderer",
        "api.utils.drf_renderer.BrowsableAPIRendererWithoutForms",
    ),
    "DEFAULT_THROTTLE_CLASSES": DEFAULT_THROTTLE_CLASSES,
    "DEFAULT_THROTTLE_RATES": DEFAULT_THROTTLE_RATES.copy(),
    "EXCEPTION_HANDLER": "api.utils.exceptions.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "api.docs.base_docs.MediaSchema",
    # https://www.django-rest-framework.org/api-guide/throttling/#how-clients-are-identified
    # Live environments should configure this to an appropriate number
    "NUM_PROXIES": config(
        "NUM_PROXIES", default=None, cast=lambda x: int(x) if x is not None else None
    ),
}

if config("DISABLE_GLOBAL_THROTTLING", default=True, cast=bool):
    # Set all to ``None`` rather than deleting so that explicitly configured
    # throttled views in tests still have the default rates to fall back onto
    REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].update(
        **{k: None for k, _ in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"].items()}
    )
    del REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
