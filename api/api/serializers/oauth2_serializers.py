import re

from rest_framework import serializers

from oauth2_provider.models import Application

from api.models import OAuth2Registration


MAX_APPLICATIONS_PER_EMAIL = 5


class OAuth2RegistrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OAuth2Registration
        fields = ("name", "description", "email")
        extra_kwargs = {
            "name": {
                "help_text": (
                    "A unique human-readable name for your application or project. "
                    "This name must be unique across all registered Openverse API "
                    "applications."
                )
            },
            "description": {
                "help_text": (
                    "A description of what you are trying to achieve with your "
                    "project using the API. Please provide as much detail as possible."
                )
            },
            "email": {
                "help_text": (
                    "A valid email address that Openverse can use to contact you about "
                    "your use case or data consumption."
                )
            },
        }

    def validate_email(self, value):
        local, domain = value.rsplit("@", 1)
        base = local.split("+", 1)[0]
        # Addresses that only differ in the part after the `+` share a mailbox
        same_mailbox = rf"^{re.escape(base)}(\+[^@]*)?@{re.escape(domain)}$"
        registrations = OAuth2Registration.objects.filter(email__iregex=same_mailbox)
        if registrations.count() >= MAX_APPLICATIONS_PER_EMAIL:
            raise serializers.ValidationError(
                "This email address has reached the limit of "
                f"{MAX_APPLICATIONS_PER_EMAIL} applications."
            )
        return value


class OAuth2ApplicationSerializer(serializers.Serializer):
    client_id = serializers.CharField(
        help_text="The unique, public identifier of your application.",
    )
    client_secret = serializers.CharField(
        help_text="The secret key used to authenticate your application.",
    )
    name = serializers.CharField(
        help_text="The name of your application or project.",
    )
    msg = serializers.CharField(
        help_text="Some additional information about the application.",
    )


class OAuth2DeletionRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(
        help_text="The email address that you registered your applications with.",
    )


class OAuth2DeletionResponseSerializer(serializers.Serializer):
    msg = serializers.CharField(
        help_text="Some additional information about the request.",
    )


class OAuth2RegistrationSuccessful(serializers.ModelSerializer):
    name = serializers.CharField(
        help_text="A unique human-readable name for your application "
        "or project requiring access to the Openverse API."
    )
    client_id = serializers.CharField(
        help_text="A publicly exposed string used by Openverse API "
        "to identify the application."
    )
    client_secret = serializers.CharField(
        help_text="A private string that authenticates the identity "
        "of the application to the Openverse API."
    )

    class Meta:
        model = Application
        fields = ("name", "client_id", "client_secret")


class OAuth2KeyInfoSerializer(serializers.Serializer):
    requests_this_minute = serializers.IntegerField(
        help_text="The number of requests your key has performed in the last minute.",
        allow_null=True,
    )
    requests_today = serializers.IntegerField(
        help_text="The number of requests your key has performed in the last day.",
        allow_null=True,
    )
    rate_limit_model = serializers.CharField(
        help_text="The type of rate limit applied to your key. Can be "
        "'standard' or 'enhanced'; enhanced users enjoy higher rate "
        "limits than their standard key counterparts. Contact "
        "Openverse if you need a higher rate limit."
    )
    verified = serializers.BooleanField(
        help_text="Whether the application has verified the submitted email address."
    )


class OAuth2TokenRequestSerializer(serializers.Serializer):
    """
    Serializes a request for an access token.

    This is a dummy serializer for OpenAPI and is not actually used.
    """

    client_id = serializers.CharField(
        help_text="The unique, public identifier of your application.",
    )

    client_secret = serializers.CharField(
        help_text="The secret key used to authenticate your application.",
    )

    grant_type = serializers.ChoiceField(choices=["client_credentials"])


class OAuth2TokenSerializer(serializers.Serializer):
    """
    Serializes the response for an access token.

    This is a dummy serializer for OpenAPI and is not actually used.
    """

    access_token = serializers.CharField(
        help_text="The access token that can be used to authenticate requests.",
    )
    token_type = serializers.CharField(
        help_text="The type of token. This will always be 'Bearer'.",
    )
    expires_in = serializers.IntegerField(
        help_text="The number of seconds until the token expires.",
    )
    scope = serializers.CharField(
        help_text="The scope of the token.",
    )
