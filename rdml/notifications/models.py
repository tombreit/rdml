# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, validate_email
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from ..core.models import SingletonBaseModel, TimeStampedBaseModel, UUIDBaseModel
from .channels import channel_choices
from .kinds import KINDS, kind_choices


class _Defaults(dict):
    """Context for a summary: a missing key shows as "?" instead of raising."""

    def __missing__(self, key):
        return "?"


def split_addresses(text):
    """The addresses in ``text`` (separated by line breaks, spaces, commas or semicolons), once each, in order."""
    return list(dict.fromkeys(address for address in re.split(r"[\s,;]+", text or "") if address))


def validate_addresses(text):
    invalid = []
    for address in split_addresses(text):
        try:
            validate_email(address)
        except ValidationError:
            invalid.append(address)
    if invalid:
        raise ValidationError(
            _("Not an email address: %(addresses)s"), params={"addresses": ", ".join(invalid)}, code="invalid"
        )


def default_recommended_checks():
    from rdml.workspace.completeness import DEFAULT_CHECKS

    return list(DEFAULT_CHECKS)


class NotificationSettings(SingletonBaseModel):
    """What RDML notifies about, and what a complete record has; edited in the Django admin
    (``configure_notifications``)."""

    # The email test drive (D20): while set, no stakeholder gets an email.
    test_drive_addresses = models.TextField(
        _("Test drive addresses"),
        blank=True,
        validators=[validate_addresses],
        help_text=_(
            "One email address per line. While set, every notification email goes to these addresses "
            "instead of its recipients (curators, data steward): a test drive. Empty: emails go to their "
            "recipients. The notifications in RDML are not affected."
        ),
    )
    # The kinds switched off, so that a kind added later starts active.
    disabled_kinds = models.JSONField(default=list, blank=True)
    # Keys of rdml.workspace.completeness.catalog(): the recommended fields (D4).
    recommended_checks = models.JSONField(default=default_recommended_checks, blank=True)

    # Reminders to complete a record (rdml.notifications.reminders). Off until
    # an administrator switches them on: no flood of reminders on deploy.
    reminders_enabled = models.BooleanField(
        _("Send reminders"),
        default=False,
        help_text=_("Daily at 06:00 UTC: remind the curators of records with recommended fields still empty."),
    )
    reminders_active_since = models.DateTimeField(
        _("Reminders on since"),
        null=True,
        blank=True,
        editable=False,
        help_text=_(
            "Set when reminders are first switched on: no first reminder comes earlier than the delay after it."
        ),
    )
    reminder_first_after_days = models.PositiveSmallIntegerField(
        _("First reminder after (days)"),
        default=14,
        help_text=_("Days after the resource was created."),
    )
    reminder_repeat_after_days = models.PositiveSmallIntegerField(
        _("Repeat after (days)"),
        default=30,
        help_text=_("Days after the previous reminder; 0: no repeats."),
    )
    reminder_max_count = models.PositiveSmallIntegerField(
        _("Reminders at most"),
        default=3,
        validators=[MinValueValidator(1)],
        help_text=_("Per resource, the first one included."),
    )

    def __str__(self):
        return "Notification settings"

    def save(self, *args, **kwargs):
        if self.reminders_enabled and self.reminders_active_since is None:
            self.reminders_active_since = timezone.now()
        super().save(*args, **kwargs)

    def is_active(self, kind):
        return kind not in self.disabled_kinds

    def test_drive_recipients(self):
        """Where every notification email goes instead of its recipient; empty: no test drive."""
        return split_addresses(self.test_drive_addresses)

    class Meta:
        verbose_name = "Notification settings"
        verbose_name_plural = "Notification settings"
        default_permissions = ()
        permissions = [("configure_notifications", "Can configure notifications and recommended fields")]


class NotificationQuerySet(models.QuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)


class Notification(TimeStampedBaseModel, UUIDBaseModel):
    """One event for one recipient: listed in the app until dismissed, delivered by its channels."""

    objects = NotificationQuerySet.as_manager()

    kind = models.CharField(max_length=50, choices=kind_choices)
    resource = models.ForeignKey(
        "research.Resource",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    recipient_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
        help_text="Empty for the data steward address.",
    )
    recipient_email = models.EmailField(blank=True, help_text="The address when the notification was created.")
    context = models.JSONField(default=dict, blank=True, help_text="What the texts need: title, DOI, actor, …")
    key = models.CharField(max_length=255, help_text="Identifies the event: never twice per kind and recipient.")
    read_at = models.DateTimeField(null=True, blank=True, help_text="When the recipient dismissed it.")

    @property
    def kind_label(self):
        kind = KINDS.get(self.kind)
        return kind.label if kind else self.kind

    @property
    def summary(self):
        kind = KINDS.get(self.kind)
        if kind is None:
            return self.kind
        return str(kind.summary) % _Defaults(self.context)

    @property
    def recipient_label(self):
        if self.recipient_user_id is None:
            return f"data steward ({self.recipient_email or 'no address'})"
        return self.recipient_email

    def __str__(self):
        return f"{self.kind_label} → {self.recipient_label}"

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "recipient_email", "key"], name="notification_once_per_recipient"),
        ]
        indexes = [models.Index(fields=["recipient_user", "read_at"], name="notification_inbox")]


# A pending delivery not updated for this long is stuck: the task consumer is
# probably not running.
STUCK_AFTER = datetime.timedelta(hours=1)
FAILED_RECENTLY = datetime.timedelta(days=7)


class DeliveryQuerySet(models.QuerySet):
    """For :py:class:`Delivery` and :py:class:`AccountEmail`: both have these statuses."""

    def failed_recently(self, now=None):
        now = now or timezone.now()
        return self.filter(status=self.model.Status.FAILED, updated__gte=now - FAILED_RECENTLY)

    def stuck(self, now=None):
        now = now or timezone.now()
        return self.filter(status=self.model.Status.PENDING, updated__lt=now - STUCK_AFTER)


class Delivery(TimeStampedBaseModel, UUIDBaseModel):
    """One notification sent through one channel; every attempt is kept in ``attempt_log``."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SENT = "sent", _("Sent")
        # Test drive (D20): sent, but only to the test drive addresses.
        REDIRECTED = "redirected", _("Sent to the test drive")
        FAILED = "failed", _("Failed")
        SKIPPED = "skipped", _("Skipped")

    objects = DeliveryQuerySet.as_manager()

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=30, choices=channel_choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True, help_text="When the mail server accepted it.")
    last_error = models.TextField(blank=True)
    attempt_log = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "One entry per attempt (and per skip): when, outcome, error, SMTP code, recipient, "
            "test drive addresses. Append-only."
        ),
    )
    # The email as the mail server accepted it: during a test drive, as the
    # testers got it. Deleted with the notification (RETENTION).
    subject = models.TextField(blank=True, help_text="As sent; empty until sent.")
    body = models.TextField(blank=True, help_text="As sent; empty until sent.")

    def __str__(self):
        return f"{self.get_channel_display()} to {self.notification.recipient_label}: {self.get_status_display()}"

    class Meta:
        ordering = ["-created"]
        verbose_name_plural = "deliveries"
        constraints = [
            models.UniqueConstraint(fields=["notification", "channel"], name="delivery_once_per_channel"),
        ]


class AccountEmail(TimeStampedBaseModel, UUIDBaseModel):
    """One email with a link to set a password (rdml.accounts.passwords): to whom, when, and whether it went out.

    No notification: never listed in *My resources*, never switched off, and
    never sent to the test drive addresses. Its text is not stored, because the
    link in it would let anyone who reads it set the person's password.
    """

    class Kind(models.TextChoices):
        NEW_ACCOUNT = "new_account", _("New account: set your password")
        PASSWORD_RESET = "password_reset", _("Forgot password: new link")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SENT = "sent", _("Sent")
        FAILED = "failed", _("Failed")
        SKIPPED = "skipped", _("Skipped")

    objects = DeliveryQuerySet.as_manager()

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="account_emails")
    recipient_email = models.EmailField(help_text="The address it goes to: the user's, when it was last tried.")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True, help_text="When the mail server accepted it.")
    last_error = models.TextField(blank=True)
    attempt_log = models.JSONField(
        default=list,
        blank=True,
        help_text="One entry per attempt (and per skip): when, outcome, error, SMTP code, recipient. Append-only.",
    )

    def __str__(self):
        return f"{self.get_kind_display()} to {self.recipient_email}: {self.get_status_display()}"

    class Meta:
        ordering = ["-created"]


class LinkCheckQuerySet(models.QuerySet):
    def broken(self):
        """The checks that count as unreachable now: failed often enough, and the
        resource still has the URL checked (a changed or emptied field is no outage)."""
        still_current = models.Q()
        for field in LinkCheck.FIELDS:
            still_current |= models.Q(field=field, url=models.F(f"resource__{field}"))
        return self.filter(still_current, failures__gte=LinkCheck.BROKEN_AFTER)


class LinkCheck(models.Model):
    """The daily reachability check of one URL field of a resource (rdml.notifications.linkchecks)."""

    # Consecutive failed checks before a URL counts as unreachable: one
    # failure may be a short outage.
    BROKEN_AFTER = 2
    # The URL fields of a resource, as LinkCheckMixin checks them when saving.
    FIELDS = ("website", "preregistration")

    objects = LinkCheckQuerySet.as_manager()

    resource = models.ForeignKey("research.Resource", on_delete=models.CASCADE, related_name="link_checks")
    field = models.CharField(max_length=50)
    url = models.URLField(max_length=500, help_text="The URL checked; a changed URL starts over.")
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    failures = models.PositiveIntegerField(default=0, help_text="Consecutive failed checks.")
    failing_since = models.DateTimeField(null=True, blank=True, help_text="The first of these failed checks.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["resource", "field"], name="link_check_once_per_field")]

    def __str__(self):
        return f"{self.field}: {self.url}"

    @property
    def is_broken(self):
        """Failed often enough (whether the resource still has this URL is up to the caller)."""
        return self.failures >= self.BROKEN_AFTER
