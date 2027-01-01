import json
import secrets
import smtplib
from textwrap import dedent

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import DataError, transaction
from rest_framework.exceptions import APIException
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import APIView

import structlog
from drf_spectacular.utils import extend_schema
from oauth2_provider.contrib.rest_framework.permissions import TokenHasScope
from oauth2_provider.generators import generate_client_secret
from oauth2_provider.models import AccessToken
from oauth2_provider.signals import app_authorized
from oauth2_provider.views import TokenView as BaseTokenView
from redis.exceptions import ConnectionError

from api.docs.oauth2_docs import key_info, register, token
from api.models import OAuth2Verification, ThrottledApplication
from api.serializers.oauth2_serializers import (
    OAuth2KeyInfoSerializer,
    OAuth2RegistrationSerializer,
)
from api.utils.background import run_in_background
from api.utils.registration import (
    can_send_verification_email,
    check_verified_limit,
    lock_mailbox,
)
from api.utils.throttle import (
    OnePerSecond,
    TenPerDay,
    TokenBurstRateThrottle,
    TokenSustainedRateThrottle,
)


logger = structlog.get_logger(__name__)


class InvalidCredentials(APIException):
    status_code = 400
    default_detail = "Invalid credentials"
    default_code = "invalid_credentials"


@extend_schema(tags=["auth"])
class Register(APIView):
    throttle_classes = (TenPerDay,)
    # Registration implicitly does not require authentication
    authentication_classes = ()

    @register
    def post(self, request, format=None):
        """
        Register an application for access to the Openverse API via OAuth2.

        Provide a unique application `name`, a brief `description`, and an
        `email` address where Openverse can contact you. The application `name`
        must be unique across all registered Openverse API applications.

        Upon registering, you will receive a `client_id` and `client_secret`,
        which you can then use to authenticate using the standard OAuth2 flow.

        > ⚠️ **WARNINGS:**
        > - Store your `client_id` and `client_secret` because you will not be
        >   able to retrieve them later.
        > - You must keep `client_secret` confidential, as anybody with your
        >   `client_secret` can impersonate your application.

        You must verify your email address by clicking the link sent to you in
        an email. Until you do that, the application will be subject to the same
        rate limits as an anonymous user.

        Each email address can have up to five verified applications, and can
        receive up to five verification emails an hour.

        > ℹ️ **NOTE:** Some hosting providers are behind a bot check. Registering
        > from a server there fails with a 403 and a "Just a moment..." page (the
        > response has a `cf-mitigated: challenge` header). Register from your own
        > computer instead. Once you have the credentials, you can use your app on
        > these providers if you send an access token with every request for images
        > or audio. If you still get this 403 with a token, or when requesting one,
        > email openverse@wordpress.org.
        """

        # Store the registration information the developer gave us.
        serialized = OAuth2RegistrationSerializer(data=request.data)
        if not serialized.is_valid():
            return Response(status=400, data=serialized.errors)
        with transaction.atomic():
            email = serialized.validated_data["email"]
            lock_mailbox(email)
            serialized.save()
            # Produce a client ID, client secret, and authorize the application in
            # the OAuth2 backend.
            client_secret = generate_client_secret()
            new_application = ThrottledApplication(
                name=serialized.validated_data["name"],
                skip_authorization=False,
                client_type="Confidential",
                authorization_grant_type="client-credentials",
                verified=False,
                client_secret=client_secret,
            )
            new_application.save()
            # The response doesn't mention the limit, because that would reveal
            # that someone registered with this address.
            verification = None
            if can_send_verification_email(email):
                verification = OAuth2Verification.objects.create(
                    email=email,
                    code=secrets.token_urlsafe(64),
                    associated_application=new_application,
                )
        if verification:
            link = request.build_absolute_uri(
                reverse("verify-email", [verification.code])
            )
            run_in_background(self._send_verification_email, email, link)
        # Give the user their newly created credentials.
        return Response(
            status=201,
            data={
                "client_id": new_application.client_id,
                "client_secret": client_secret,
                "name": new_application.name,
                "msg": "Check your email for a verification link.",
            },
        )

    @staticmethod
    def _send_verification_email(email, link):
        verification_msg = dedent(
            f"""
            To verify your Openverse API credentials, click on the following link:

            {link}

            If you believe you received this message in error, please disregard it.
        """
        )
        try:
            send_mail(
                subject="Verify your API credentials",
                message=verification_msg,
                from_email=settings.EMAIL_SENDER,
                recipient_list=[email],
                fail_silently=False,
            )
        except smtplib.SMTPException as e:
            logger.error("Failed to send API verification email!", exc=e, exc_info=True)


class VerifyEmail(APIView):
    """Enable a user's OAuth2 key upon visiting the emailed verification link."""

    schema = None  # Hide this view from the OpenAPI schema.

    @transaction.atomic
    def get(self, request, code, format=None):
        try:
            verification = OAuth2Verification.objects.select_for_update().get(code=code)
            lock_mailbox(verification.email)
            check_verified_limit(verification.email)
            application_pk = verification.associated_application.pk
            ThrottledApplication.objects.filter(pk=application_pk).update(verified=True)
            verification.delete()
            return Response(
                status=200,
                data={
                    "msg": "Successfully verified email. Your OAuth2 "
                    "credentials are now active."
                },
            )
        except OAuth2Verification.DoesNotExist:
            return Response(
                status=500,
                data={
                    "msg": "Invalid verification code. Did you validate your "
                    "credentials already?"
                },
            )


@extend_schema(tags=["auth"])
class TokenView(APIView, BaseTokenView):
    throttle_classes = (TokenBurstRateThrottle, TokenSustainedRateThrottle)
    # Token view is pre-authentication
    authentication_classes = ()
    permission_classes = ()

    @token
    def post(self, request):
        """
        Get an access token using client credentials.

        To authenticate your requests to the Openverse API, you need to provide
        an access token as a bearer token in the `Authorization` header of your
        requests. This endpoint takes your client ID and secret, and issues an
        access token.

        > **NOTE:** This endpoint only accepts data as
        > `application/x-www-form-urlencoded`. Any other encoding will not work.

        Once your access token expires, you can request another one from this
        endpoint.
        """

        # OAuth allows only one way of sending credentials in a request. If one fails,
        # the parent view tries the other, which would bypass the limit per client ID.
        if (
            request.headers.get("Authorization", "").startswith("Basic ")
            and "client_secret" in request._request.POST
        ):
            return Response(
                {
                    "error": "invalid_request",
                    "error_description": (
                        "Send the client credentials in the Authorization header"
                        " or in the form, not both."
                    ),
                },
                status=400,
            )

        try:
            res = super().post(request._request)
        except DataError:
            raise InvalidCredentials()
        data = json.loads(res.content)
        return Response(data, status=res.status_code)


@app_authorized.connect
def log_app_authorized(request, token: AccessToken, **kwargs):
    application = token.application
    logger.info(
        "client_application_authorized",
        application_id=application.id,
        application_name=application.name,
        application_verified=application.verified,
    )


@extend_schema(tags=["auth"])
class CheckRates(APIView):
    throttle_classes = (OnePerSecond,)
    permission_classes = (TokenHasScope,)
    required_scopes = ("read",)

    @key_info
    def get(self, request: Request, format=None):
        """
        Get information about your API key.

        You can use this endpoint to get information about your API key such as
        `requests_this_minute`, `requests_today`, and `rate_limit_model`.

        > ℹ️ **NOTE:** If you get a 401 Unauthorized, it means your token is invalid
        > (malformed, non-existent, or expired).
        """
        application: ThrottledApplication = request.auth.application

        client_id = application.client_id

        throttle_type = application.rate_limit_model
        throttle_key = "throttle_{scope}_{client_id}"
        if throttle_type == "standard":
            sustained_throttle_key = throttle_key.format(
                scope="oauth2_client_credentials_sustained", client_id=client_id
            )
            burst_throttle_key = throttle_key.format(
                scope="oauth2_client_credentials_burst", client_id=client_id
            )
        elif throttle_type == "enhanced":
            sustained_throttle_key = throttle_key.format(
                scope="enhanced_oauth2_client_credentials_sustained",
                client_id=client_id,
            )
            burst_throttle_key = throttle_key.format(
                scope="enhanced_oauth2_client_credentials_burst", client_id=client_id
            )
        elif throttle_type == "frontend":
            sustained_throttle_key = throttle_key.format(
                scope="frontend_oauth2_client_credentials_sustained",
                client_id=client_id,
            )
            burst_throttle_key = throttle_key.format(
                scope="frontend_oauth2_client_credentials_burst", client_id=client_id
            )
        elif throttle_type == "exempt":
            burst_throttle_key = sustained_throttle_key = throttle_key.format(
                scope="exempt_oauth2_client_credentials_burst", client_id=client_id
            )
        else:
            return APIException("Unknown API key rate limit type")

        try:
            sustained_requests_list = cache.get(sustained_throttle_key)
            sustained_requests = (
                len(sustained_requests_list) if sustained_requests_list else None
            )
            burst_requests_list = cache.get(burst_throttle_key)
            burst_requests = len(burst_requests_list) if burst_requests_list else None
            status = 200
        except ConnectionError:
            logger.warning("Redis connect failed, cannot get key usage.")
            burst_requests = None
            sustained_requests = None
            status = 424

        response_data = OAuth2KeyInfoSerializer(
            {
                "requests_this_minute": burst_requests,
                "requests_today": sustained_requests,
                "rate_limit_model": throttle_type,
                "verified": application.verified,
            }
        )
        return Response(status=status, data=response_data.data)
