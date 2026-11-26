# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.contrib.auth.models import Group as DjangoGroup
from django.utils import translation
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .forms import CustomUserCreationForm
from .models import CustomUser


@admin.register(CustomUser)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = CustomUserCreationForm

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Personal info"), {"fields": ("first_name", "last_name")}),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    # add_fieldsets is not a standard ModelAdmin attribute. UserAdmin
    # overrides get_fieldsets to use this attribute when creating a user.
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2"),
            },
        ),
    )

    list_display = ("email", "first_name", "last_name", "is_staff")
    list_filter = ("is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("first_name", "last_name", "email")
    ordering = ("email",)
    filter_horizontal = (
        "groups",
        "user_permissions",
    )
    actions = ["remove_staff_status"]

    @admin.action(description=_("Remove staff status of selected users"), permissions=["change"])
    def remove_staff_status(self, request, queryset):
        """Curators need no staff status. Skips the acting user and superusers:
        without it neither could log in to the backend any more.

        The directory sets staff status again at the next login of members of
        AUTH_LDAP_GROUP_STAFF or AUTH_LDAP_GROUP_SUPERUSERS.
        """
        staff = queryset.filter(is_staff=True)
        kept = staff.filter(is_superuser=True) | staff.filter(pk=request.user.pk)
        changed = list(staff.exclude(pk__in=kept.values("pk")))
        with translation.override(None):  # Stored untranslated, as the admin's own change messages.
            field = str(capfirst(CustomUser._meta.get_field("is_staff").verbose_name))
        for user in changed:
            user.is_staff = False
            user.save(update_fields=["is_staff"])
            self.log_change(request, user, [{"changed": {"fields": [field]}}])

        count = len(changed)
        self.message_user(
            request,
            ngettext(
                "Removed the staff status of %(count)d user.",
                "Removed the staff status of %(count)d users.",
                count,
            )
            % {"count": count},
            messages.SUCCESS if count else messages.INFO,
        )
        if skipped := list(kept.values_list("email", flat=True)):
            self.message_user(
                request,
                _("Kept the staff status of yourself and of superusers: %(users)s.") % {"users": ", ".join(skipped)},
                messages.WARNING,
            )


class Group(DjangoGroup):
    """Instead of trying to get new user under existing `Aunthentication and Authorization`
    banner, create a proxy group model under our Accounts app label.
    Refer to: https://github.com/tmm/django-username-email/blob/master/cuser/admin.py
    """

    class Meta:
        verbose_name = _("group")
        verbose_name_plural = _("groups")
        proxy = True


admin.site.unregister(DjangoGroup)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin):
    pass
