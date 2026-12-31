from django.conf import settings
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import extend_schema
from oauth2_provider.contrib.rest_framework.permissions import TokenHasScope

from api.docs.oauth2_docs import delete_application, request_deletion
from api.models import OAuth2Registration
from api.serializers.oauth2_serializers import OAuth2DeletionRequestSerializer
from api.utils.application_deletion import (
    delete_registration,
    get_label,
    get_registration_from_token,
    send_confirmation,
    send_deletion_links,
)
from api.utils.background import run_in_background
from api.utils.throttle import DeletionRequestRateThrottle


@extend_schema(tags=["auth"])
class DeleteApplication(APIView):
    permission_classes = (TokenHasScope,)
    required_scopes = ("write",)

    @delete_application
    def delete(self, request, format=None):
        """
        Delete your application and the personal data in its registration.

        This permanently deletes the application that your access token belongs to,
        its access tokens and its registration details. You will receive an email
        that confirms the deletion.

        If you lost your credentials, request a deletion link by email instead.
        """

        application = request.auth.application
        registration = OAuth2Registration.objects.filter(name=application.name).first()
        label = registration and delete_registration(registration)
        if not label:
            raise PermissionDenied(
                "This application can't be deleted here. "
                f"Please contact {settings.CONTACT_EMAIL}."
            )
        run_in_background(send_confirmation, registration.email, label)
        return Response(status=204)


@extend_schema(tags=["auth"])
class RequestDeletion(APIView):
    throttle_classes = (DeletionRequestRateThrottle,)
    # Owners who lost their credentials can also delete their applications
    authentication_classes = ()

    @request_deletion
    def post(self, request, format=None):
        """
        Delete your applications and the personal data in their registrations.

        Provide the `email` address that you registered with. If it has
        applications, you will receive an email with a link for each of them. Open
        the link and confirm to permanently delete the application, its access
        tokens and its registration details. The links work for 24 hours.

        The response is the same whether or not the address is registered. Each
        address can receive up to three of these emails an hour.
        """

        serialized = OAuth2DeletionRequestSerializer(data=request.data)
        serialized.is_valid(raise_exception=True)
        run_in_background(send_deletion_links, serialized.validated_data["email"])
        return Response(
            status=202,
            data={
                "msg": "If this address has applications, we will email you links to delete them."
            },
        )


@method_decorator(never_cache, name="dispatch")
class ConfirmDeletion(View):
    """
    Delete an application from the link in the email.

    Mail scanners open links, so only submitting the form deletes the application.
    """

    template_name = "application_deletion.html"

    def get(self, request, token):
        if (found := get_registration_from_token(token)) is None:
            return self._render_invalid_link(request)
        _, application = found
        return render(request, self.template_name, {"label": get_label(application)})

    def post(self, request, token):
        if (found := get_registration_from_token(token)) is None:
            return self._render_invalid_link(request)
        registration, _ = found
        email = registration.email
        if (label := delete_registration(registration)) is None:
            return self._render_invalid_link(request)
        run_in_background(send_confirmation, email, label)
        return render(request, self.template_name, {"label": label, "is_deleted": True})

    def _render_invalid_link(self, request):
        return render(request, self.template_name, status=404)
