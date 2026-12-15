# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The administrators' side of the notifications: settings, the log, every delivery attempt, account emails."""

import json

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import Truncator
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from . import jobs, reminders, services
from .emails import data_steward_email
from .kinds import KINDS, kind_choices
from .models import AccountEmail, Delivery, LinkCheck, Notification, NotificationSettings, split_addresses

CONFIGURE_PERMISSION = "notifications.configure_notifications"
VIEW_PERMISSION = "notifications.view_notification"


def _pre(data):
    return _pre_text(json.dumps(data, indent=2, ensure_ascii=False))


def _pre_text(text):
    """Plain text as it is, escaped."""
    return format_html('<pre style="white-space: pre-wrap; max-height: 40em; overflow: auto;">{}</pre>', text)


def delivery_warnings():
    """Failed deliveries and account emails of the last days, and pending ones the consumer has not picked up."""
    changelist = reverse("admin:notifications_delivery_changelist")
    warnings = []
    if failed := Delivery.objects.failed_recently().count():
        warnings.append(
            format_html(
                '{} <a href="{}?status__exact=failed">{}</a>',
                ngettext(
                    "%(count)d notification delivery failed in the last 7 days.",
                    "%(count)d notification deliveries failed in the last 7 days.",
                    failed,
                )
                % {"count": failed},
                changelist,
                _("Show failed deliveries"),
            )
        )
    if stuck := Delivery.objects.stuck().count():
        warnings.append(
            format_html(
                '{} <a href="{}?status__exact=pending">{}</a>',
                ngettext(
                    "%(count)d notification delivery has been pending for over an hour: is the task consumer running?",
                    "%(count)d notification deliveries have been pending for over an hour: "
                    "is the task consumer running?",
                    stuck,
                )
                % {"count": stuck},
                changelist,
                _("Show pending deliveries"),
            )
        )
    changelist = reverse("admin:notifications_accountemail_changelist")
    if failed := AccountEmail.objects.failed_recently().count():
        warnings.append(
            format_html(
                '{} <a href="{}?status__exact=failed">{}</a>',
                ngettext(
                    "%(count)d account email failed in the last 7 days: someone did not get their link.",
                    "%(count)d account emails failed in the last 7 days: people did not get their link.",
                    failed,
                )
                % {"count": failed},
                changelist,
                _("Show failed account emails"),
            )
        )
    if stuck := AccountEmail.objects.stuck().count():
        warnings.append(
            format_html(
                '{} <a href="{}?status__exact=pending">{}</a>',
                ngettext(
                    "%(count)d account email has been pending for over an hour: is the task consumer running?",
                    "%(count)d account emails have been pending for over an hour: is the task consumer running?",
                    stuck,
                )
                % {"count": stuck},
                changelist,
                _("Show pending account emails"),
            )
        )
    return warnings


def test_drive_warning():
    """While test drive addresses are set (D20), every page that warns says so."""
    addresses = NotificationSettings.load().test_drive_recipients()
    if not addresses:
        return None
    return format_html(
        '{} <a href="{}">{}</a>',
        _("Test drive: notification emails go to %(addresses)s, not to their recipients.")
        % {"addresses": ", ".join(addresses)},
        reverse("admin:notifications_notificationsettings_changelist"),
        _("Notification settings"),
    )


def configuration_warnings():
    warnings = delivery_warnings()
    if warning := test_drive_warning():
        warnings.insert(0, warning)
    if not data_steward_email():
        warnings.insert(
            0,
            format_html(
                '{} <a href="{}">{}</a>.',
                _("No data steward email address: notifications for the administrators are not sent. Set it under"),
                reverse("admin:organization_branding_changelist"),
                _("Organization › Branding"),
            ),
        )
    return warnings


def index_overview(request):
    """The *Notifications* block of the admin index: warnings and the latest notifications."""
    if not request.user.has_perm(VIEW_PERMISSION):
        return None
    return {
        "warnings": configuration_warnings(),
        "recent": Notification.objects.select_related("resource").prefetch_related("deliveries")[:10],
        "changelist_url": reverse("admin:notifications_notification_changelist"),
    }


def _checks():
    from rdml.workspace import completeness

    return completeness


class NotificationSettingsForm(forms.ModelForm):
    recommended_checks = forms.MultipleChoiceField(
        choices=lambda: _checks().catalog_choices(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label=_("Recommended fields"),
        help_text=_(
            "Flagged “recommended” on the edit page while empty, counted as Completeness, "
            "and listed in reminders. Nothing blocks saving."
        ),
    )
    active_kinds = forms.MultipleChoiceField(
        choices=kind_choices,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label=_("Active notifications"),
        help_text=_("Switched off: no notification of this kind is created, so none is listed or sent."),
    )

    class Meta:
        model = NotificationSettings
        fields = [
            "test_drive_addresses",
            "reminders_enabled",
            "reminder_first_after_days",
            "reminder_repeat_after_days",
            "reminder_max_count",
        ]
        widgets = {"test_drive_addresses": forms.Textarea(attrs={"rows": 3, "cols": 60})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["active_kinds"].initial = [key for key in KINDS if self.instance.is_active(key)]
        self.fields["recommended_checks"].initial = self.instance.recommended_checks

    def clean_test_drive_addresses(self):
        """One per line, each once: stored as the field shows them."""
        return "\n".join(split_addresses(self.cleaned_data["test_drive_addresses"]))

    def save(self, commit=True):
        active = set(self.cleaned_data["active_kinds"])
        self.instance.disabled_kinds = [key for key in KINDS if key not in active]
        # In page order; keys without a check (a field removed since) are dropped.
        chosen = set(self.cleaned_data["recommended_checks"])
        self.instance.recommended_checks = [check.key for check in _checks().catalog() if check.key in chosen]
        return super().save(commit)


@admin.register(NotificationSettings)
class NotificationSettingsAdmin(admin.ModelAdmin):
    """One page (a singleton); needs ``configure_notifications``."""

    form = NotificationSettingsForm
    fieldsets = (
        (_("Test drive"), {"fields": ("test_drive_addresses",)}),
        (_("Recommended fields"), {"fields": ("recommended_checks",)}),
        (
            _("Reminders"),
            {
                "fields": (
                    "reminders_enabled",
                    "reminders_active_since",
                    "reminder_first_after_days",
                    "reminder_repeat_after_days",
                    "reminder_max_count",
                )
            },
        ),
        (_("Notifications"), {"fields": ("active_kinds",)}),
    )
    readonly_fields = ("reminders_active_since",)
    # How many due reminders and resources without curators the preview lists.
    PREVIEW_ROWS = 50

    def has_module_permission(self, request):
        return request.user.has_perm(CONFIGURE_PERMISSION)

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm(CONFIGURE_PERMISSION)

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm(CONFIGURE_PERMISSION)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied
        settings = NotificationSettings.load()
        return redirect("admin:notifications_notificationsettings_change", settings.pk)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if request.method == "GET" and self.has_view_permission(request):
            for warning in configuration_warnings():
                messages.warning(request, warning)
            if unknown := _checks().unknown_keys(NotificationSettings.load().recommended_checks):
                messages.warning(
                    request,
                    _("Recommended fields that no longer exist, dropped when you save: %(keys)s")
                    % {"keys": ", ".join(unknown)},
                )
            extra_context = {**(extra_context or {}), "preview": self.preview()}
        return super().change_view(request, object_id, form_url, extra_context)

    def preview(self):
        """What the daily reminder job would do now."""
        settings = NotificationSettings.load()
        due, _without_curators = reminders.due_reminders(settings=settings)
        without_curators = list(jobs.resources_without_curators())
        unreachable = LinkCheck.objects.broken().select_related("resource").order_by("failing_since")
        return {
            "reminders_enabled": settings.reminders_enabled,
            "due": due[: self.PREVIEW_ROWS],
            "due_count": len(due),
            "without_curators": without_curators[: self.PREVIEW_ROWS],
            "without_curators_count": len(without_curators),
            "unreachable": unreachable[: self.PREVIEW_ROWS],
            "unreachable_count": unreachable.count(),
        }


class ReadOnlyAdmin(admin.ModelAdmin):
    """A log: never added, edited or deleted here. ``change`` only allows the *send again* actions."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # The change form of an object stays read-only (view permission).
        return obj is None and super().has_change_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def _send_again(self, request, records):
        queued = services.send_again(records)
        for record in queued:
            self.log_change(request, record, "Queued again: Send failed deliveries again.")
        count = len(queued)
        self.message_user(
            request,
            ngettext(
                "%(count)d failed delivery queued again.",
                "%(count)d failed deliveries queued again.",
                count,
            )
            % {"count": count},
            messages.SUCCESS if count else messages.INFO,
        )


class DeliveryInline(admin.TabularInline):
    model = Delivery
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("channel", "status", "attempts", "sent_at", "last_error")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(ReadOnlyAdmin):
    list_display = ("created", "kind", "summary", "resource", "recipient_label", "delivery_status", "read_at")
    list_filter = ("kind", "deliveries__status", "created")
    search_fields = ("recipient_email", "resource__title_en", "key")
    fields = (
        "created",
        "kind",
        "summary",
        "resource",
        "recipient_user",
        "recipient_email",
        "key",
        "context_formatted",
        "read_at",
    )
    readonly_fields = fields
    inlines = [DeliveryInline]
    actions = ["send_failed_again"]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("resource").prefetch_related("deliveries")

    @admin.display(description=_("Recipient"))
    def recipient_label(self, obj):
        return obj.recipient_label

    @admin.display(description=_("Delivery"))
    def delivery_status(self, obj):
        return ", ".join(delivery.get_status_display() for delivery in obj.deliveries.all()) or "–"

    @admin.display(description=_("Context"))
    def context_formatted(self, obj):
        return _pre(obj.context)

    @admin.action(description=_("Send failed deliveries again"), permissions=["change"])
    def send_failed_again(self, request, queryset):
        self._send_again(request, Delivery.objects.filter(notification__in=queryset))


@admin.register(Delivery)
class DeliveryAdmin(ReadOnlyAdmin):
    list_display = (
        "created",
        "kind",
        "recipient",
        "channel",
        "status",
        "attempts",
        "sent_at",
        "subject",
        "short_error",
    )
    list_filter = ("status", "channel", "notification__kind", "created")
    search_fields = ("notification__recipient_email", "notification__resource__title_en", "subject", "last_error")
    fields = (
        "notification",
        "channel",
        "status",
        "attempts",
        "sent_at",
        "created",
        "updated",
        "subject",
        "body_formatted",
        "last_error",
        "attempt_log_formatted",
    )
    readonly_fields = fields
    actions = ["send_again"]

    def get_queryset(self, request):
        notifications = Notification.objects.select_related("resource")
        return super().get_queryset(request).prefetch_related(Prefetch("notification", queryset=notifications))

    @admin.display(description=_("Kind"), ordering="notification__kind")
    def kind(self, obj):
        return obj.notification.kind_label

    @admin.display(description=_("Recipient"))
    def recipient(self, obj):
        return obj.notification.recipient_label

    @admin.display(description=_("Last error"))
    def short_error(self, obj):
        return Truncator(obj.last_error).chars(80)

    @admin.display(description=_("Text"))
    def body_formatted(self, obj):
        """The text as sent; during a test drive, as the testers got it."""
        return _pre_text(obj.body) if obj.body else "–"

    @admin.display(description=_("Attempts (log)"))
    def attempt_log_formatted(self, obj):
        return _pre(obj.attempt_log)

    @admin.action(description=_("Send failed deliveries again"), permissions=["change"])
    def send_again(self, request, queryset):
        self._send_again(request, queryset)


@admin.register(AccountEmail)
class AccountEmailAdmin(ReadOnlyAdmin):
    """Emails with a link to set a password: to whom, when, whether sent. Never their text: the link opens the
    account."""

    list_display = ("created", "kind", "recipient_email", "status", "attempts", "sent_at", "short_error")
    list_filter = ("status", "kind", "created")
    search_fields = ("recipient_email", "last_error")
    fields = (
        "kind",
        "user",
        "recipient_email",
        "status",
        "attempts",
        "sent_at",
        "created",
        "updated",
        "last_error",
        "attempt_log_formatted",
    )
    readonly_fields = fields
    actions = ["send_again"]

    @admin.display(description=_("Last error"))
    def short_error(self, obj):
        return Truncator(obj.last_error).chars(80)

    @admin.display(description=_("Attempts (log)"))
    def attempt_log_formatted(self, obj):
        return _pre(obj.attempt_log)

    @admin.action(description=_("Send failed account emails again"), permissions=["change"])
    def send_again(self, request, queryset):
        """With a new link: it is made when sending."""
        queued = services.send_again(queryset)
        for account_email in queued:
            self.log_change(request, account_email, "Queued again: Send failed account emails again.")
        count = len(queued)
        self.message_user(
            request,
            ngettext(
                "%(count)d failed account email queued again.",
                "%(count)d failed account emails queued again.",
                count,
            )
            % {"count": count},
            messages.SUCCESS if count else messages.INFO,
        )
