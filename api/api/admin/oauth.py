from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction

from oauth2_provider.models import AccessToken

from api.constants.restricted_features import RestrictedFeature
from api.models.oauth import OAuth2Registration, ThrottledApplication
from api.utils.application_deletion import (
    delete_registration,
    get_deletable_application,
    send_confirmation,
)


def register(site):
    site.register(OAuth2Registration, OAuth2RegistrationAdmin)
    site.register(ThrottledApplication, ThrottledApplicationAdmin)
    site.register(AccessToken, AccessTokenAdmin)


class OAuth2RegistrationAdmin(admin.ModelAdmin):
    search_fields = ("email", "name")
    search_help_text = "Search by email, name or client ID"
    list_display = ("name", "email")
    ordering = ("-id",)
    # Each deletion sends an email, so registrations are deleted one at a time.
    actions = None

    fieldsets = (
        (
            None,
            {
                "fields": ("name", "email", "description"),
                "description": (
                    "Deleting a registration also deletes its application and "
                    "access tokens. It sends a confirmation to the email address "
                    f"below, with a copy to {settings.CONTACT_EMAIL}."
                ),
            },
        ),
    )

    def has_add_permission(self, *args, **kwargs):
        return False

    def has_change_permission(self, *args, **kwargs):
        return False

    def has_delete_permission(self, request, obj=None):
        if not super().has_delete_permission(request, obj):
            return False
        if not request.user.has_perm("api.delete_throttledapplication"):
            return False
        return obj is None or get_deletable_application(obj) is not None

    def get_search_results(self, request, queryset, search_term):
        """Find registrations by the client ID of their application as well."""
        results, may_have_duplicates = super().get_search_results(
            request, queryset, search_term
        )
        names = ThrottledApplication.objects.filter(
            client_id=search_term.strip()
        ).values("name")
        return results | queryset.filter(name__in=names), may_have_duplicates

    def get_deleted_objects(self, objs, request):
        to_delete, model_count, perms_needed, protected = super().get_deleted_objects(
            objs, request
        )
        for obj in objs:
            if application := get_deletable_application(obj):
                to_delete.append(
                    f"Application: {application.name} ({application.client_id})"
                )
        return to_delete, model_count, perms_needed, protected

    def delete_model(self, request, obj):
        email = obj.email
        with transaction.atomic():
            label = delete_registration(obj)
            if label is None:
                raise PermissionDenied
            transaction.on_commit(
                lambda: self._send_confirmation(request, email, label)
            )

    def _send_confirmation(self, request, email, label):
        failed = send_confirmation(email, label)
        if email in failed:
            self.message_user(
                request,
                "The registration was deleted, but the confirmation email wasn't "
                f"sent. Please send it from the Openverse inbox to {email}, about "
                f"the {label}.",
                messages.ERROR,
            )
        elif failed:
            self.message_user(
                request,
                f"The confirmation email was sent to {email}, but the copy to "
                f"{settings.CONTACT_EMAIL} wasn't. It was about the {label}.",
                messages.WARNING,
            )
        else:
            self.message_user(
                request, "The confirmation email was sent.", messages.SUCCESS
            )


class ThrottledApplicationAdminForm(forms.ModelForm):
    class Meta:
        model = ThrottledApplication
        exclude = (
            "client_type",
            "redirect_uris",
            "post_logout_redirect_uris",
            "skip_authorization",
            "algorithm",
            "user",
        )

    # ArrayField doesn't have a good default field, so use a multiple choice field, but
    # override default widget of multi-<select>, which is much more annoying to use
    # and easy to accidentally un-select an option. The multi-checkbox is much easier to use
    privileges = forms.MultipleChoiceField(
        choices=RestrictedFeature.choices(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )


class ThrottledApplicationAdmin(admin.ModelAdmin):
    form = ThrottledApplicationAdminForm
    view_on_site = False

    search_fields = ("client_id", "name", "rate_limit_model", "privileges")
    list_display = ("client_id", "name", "created", "rate_limit_model", "privileges")
    list_filter = ("rate_limit_model", "verified")
    ordering = ("-created",)

    readonly_fields = (
        "name",
        "created",
        "client_id",
        "verified",
        "authorization_grant_type",
        "client_secret",
    )

    def has_delete_permission(self, *args, **kwargs):
        """
        Disallow deleting throttled applications. Use ``revoke`` instead.

        This also hides the delete button on the change view.
        """
        return False


class AccessTokenAdmin(admin.ModelAdmin):
    search_fields = ("token", "id")
    list_display = ("token", "id", "created", "scope", "expires")
    ordering = ("-created",)

    readonly_fields = (
        "id",
        "user",
        "source_refresh_token",
        "token",
        "id_token",
        "application",
        "expires",
        "scope",
        "created",
        "updated",
    )
