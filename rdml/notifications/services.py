# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Creating notifications, delivering them, and auditing every attempt (PLANS/notifications.md, §9.1)."""

import datetime
import logging
import smtplib
from functools import partial

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone

from .channels import CHANNELS
from .kinds import KINDS
from .models import Delivery, Notification, NotificationSettings

logger = logging.getLogger(__name__)

# Outcomes of an attempt, in ``Delivery.attempt_log``.
SENT = "sent"
REDIRECTED = "redirected"  # sent to the test drive addresses only (D20)
TRANSIENT = "transient"  # retried
PERMANENT = "permanent"  # never retried
CONFIGURATION = "configuration"  # every message would fail the same way
SKIPPED = "skipped"

# Notifications and their deliveries are deleted after this long.
RETENTION = datetime.timedelta(days=365)


def notify(kind, *, recipients, key, resource=None, context=None, actor=None):
    """Create a notification of ``kind`` for each recipient, and queue its deliveries.

    :param recipients: :py:class:`~rdml.notifications.recipients.Recipient` objects.
    :param key: Identifies the event; a recipient never gets the same kind and
        key twice, so jobs and retries may call this again.
    :param actor: The user who caused the event; never notified about it. The
        data steward address is never excluded (D14).
    :return: The notifications created now.
    """
    if kind not in KINDS:
        raise ValueError(f"Unknown notification kind {kind!r}.")
    if not NotificationSettings.load().is_active(kind):
        return []

    created_notifications = []
    for recipient in recipients:
        if recipient.user is not None and actor is not None and recipient.user.pk == actor.pk:
            continue
        notification, created = Notification.objects.get_or_create(
            kind=kind,
            recipient_email=recipient.address or "",
            key=key,
            defaults={"resource": resource, "recipient_user": recipient.user, "context": context or {}},
        )
        if not created:
            continue
        for channel_key in KINDS[kind].channels:
            _create_delivery(notification, channel_key)
        created_notifications.append(notification)
    return created_notifications


def _log_entry(delivery, outcome, *, error="", smtp_code=None, now=None, redirected_to=None):
    entry = {
        "at": (now or timezone.now()).isoformat(),
        "outcome": outcome,
        "error": error,
        "smtp_code": smtp_code,
        "recipient": delivery.notification.recipient_email,
    }
    if redirected_to:
        entry["redirected_to"] = list(redirected_to)
    return entry


def _create_delivery(notification, channel_key):
    delivery = Delivery(notification=notification, channel=channel_key)
    reason = CHANNELS[channel_key].skip_reason(notification)
    if reason:
        delivery.status = Delivery.Status.SKIPPED
        delivery.attempt_log = [_log_entry(delivery, SKIPPED, error=reason)]
        delivery.save()
        return delivery
    delivery.save()
    enqueue(delivery)
    return delivery


def enqueue(delivery):
    """Hand ``delivery`` to the task consumer once the transaction is committed."""
    from .tasks import deliver_notification

    transaction.on_commit(partial(deliver_notification, str(delivery.pk)))


def smtp_code(error):
    """The SMTP reply code of ``error``, if the server sent one."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        codes = [code for code, _message in error.recipients.values()]
        return codes[0] if codes else None
    return getattr(error, "smtp_code", None)


def classify(error):
    """:py:data:`TRANSIENT`, :py:data:`PERMANENT` or :py:data:`CONFIGURATION` (PLANS/notifications.md, §9.1)."""
    if isinstance(error, ImproperlyConfigured):  # MailerDoesNotExist, InvalidMailer
        return CONFIGURATION
    code = smtp_code(error)
    if code is not None:
        return TRANSIENT if 400 <= code < 500 else PERMANENT
    if isinstance(error, OSError):  # connection refused, DNS, timeout, SMTPServerDisconnected
        return TRANSIENT
    return PERMANENT  # ValueError (invalid address, header injection), template errors, bugs


def deliver(delivery_id, *, final_attempt=True):
    """Send one pending delivery and record the attempt.

    A transient error re-raises unless ``final_attempt``, so the task consumer
    retries; otherwise the delivery fails and an ERROR is logged (mailed to
    ADMINS). Deliveries that are no longer pending are left alone, so a
    delivery queued twice is sent once.

    :return: The delivery, or None if it no longer exists.
    """
    delivery = (
        Delivery.objects.select_related("notification__recipient_user", "notification__resource")
        .filter(pk=delivery_id)
        .first()
    )
    if delivery is None or delivery.status != Delivery.Status.PENDING:
        return delivery

    notification = delivery.notification
    channel = CHANNELS[delivery.channel]
    delivery.attempts += 1
    try:
        redirected_to = channel.send(notification)
    except Exception as error:
        outcome = classify(error)
        message = f"{type(error).__name__}: {error}"
        delivery.attempt_log = [
            *delivery.attempt_log,
            _log_entry(delivery, outcome, error=message, smtp_code=smtp_code(error)),
        ]
        delivery.last_error = message
        retry = outcome == TRANSIENT and not final_attempt
        delivery.status = Delivery.Status.PENDING if retry else Delivery.Status.FAILED
        delivery.save(update_fields=["attempts", "attempt_log", "last_error", "status", "updated"])
        if retry:
            logger.warning(
                "Notification %s to %s, attempt %s failed, retrying: %s",
                notification.kind,
                notification.recipient_email,
                delivery.attempts,
                message,
            )
            raise
        logger.error(
            "Notification %s to %s could not be sent (%s, %s attempts): %s",
            notification.kind,
            notification.recipient_email,
            outcome,
            delivery.attempts,
            message,
            exc_info=outcome == PERMANENT and not isinstance(error, (OSError, ValueError)),
        )
        return delivery

    now = timezone.now()
    # A test drive (D20) sent it to its addresses only: the recipient got nothing.
    delivery.status = Delivery.Status.REDIRECTED if redirected_to else Delivery.Status.SENT
    delivery.sent_at = now
    outcome = REDIRECTED if redirected_to else SENT
    delivery.attempt_log = [*delivery.attempt_log, _log_entry(delivery, outcome, now=now, redirected_to=redirected_to)]
    delivery.save(update_fields=["attempts", "attempt_log", "status", "sent_at", "updated"])
    return delivery


def send_again(deliveries):
    """Queue failed deliveries again; their next attempts go on the same log.

    :return: The deliveries queued.
    """
    queued = []
    for delivery in deliveries:
        if delivery.status != Delivery.Status.FAILED:
            continue
        delivery.status = Delivery.Status.PENDING
        delivery.save(update_fields=["status", "updated"])
        enqueue(delivery)
        queued.append(delivery)
    return queued


def requeue_pending():
    """Queue every pending delivery again, e.g. when the task consumer starts.

    Safe: :py:func:`deliver` skips deliveries that were sent meanwhile.

    :return: The number of deliveries queued.
    """
    pending = list(Delivery.objects.filter(status=Delivery.Status.PENDING))
    for delivery in pending:
        enqueue(delivery)
    return len(pending)


def dismiss(notifications):
    """Mark ``notifications`` (a queryset) as read. :return: The number dismissed."""
    return notifications.unread().update(read_at=timezone.now())


def purge(now=None):
    """Delete notifications (and their deliveries) older than :py:data:`RETENTION`."""
    now = now or timezone.now()
    deleted, _per_model = Notification.objects.filter(created__lt=now - RETENTION).delete()
    return deleted
