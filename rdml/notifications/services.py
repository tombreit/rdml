# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Creating notifications, delivering them, and auditing every attempt (PLANS/notifications.md, §9.1).

Account emails (a link to set a password) are sent and audited the same way,
but they are no notifications: :py:class:`~rdml.notifications.models.AccountEmail`.
"""

import datetime
import logging
import smtplib
from functools import partial

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone

from .channels import CHANNELS
from .kinds import KINDS
from .models import AccountEmail, Delivery, Notification, NotificationSettings

logger = logging.getLogger(__name__)

# Outcomes of an attempt, in ``Delivery.attempt_log``.
SENT = "sent"
REDIRECTED = "redirected"  # sent to the test drive addresses only (D20)
TRANSIENT = "transient"  # retried
PERMANENT = "permanent"  # never retried
CONFIGURATION = "configuration"  # every message would fail the same way
SKIPPED = "skipped"

# Notifications and their deliveries, and account emails, are deleted after this long.
RETENTION = datetime.timedelta(days=365)

# Account emails go through this mailer, never through a channel: no test drive.
ACCOUNT_EMAIL_MAILER = "notifications"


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


def _log_entry(recipient, outcome, *, error="", smtp_code=None, now=None, redirected_to=None):
    entry = {
        "at": (now or timezone.now()).isoformat(),
        "outcome": outcome,
        "error": error,
        "smtp_code": smtp_code,
        "recipient": recipient,
    }
    if redirected_to:
        entry["redirected_to"] = list(redirected_to)
    return entry


def _create_delivery(notification, channel_key):
    delivery = Delivery(notification=notification, channel=channel_key)
    reason = CHANNELS[channel_key].skip_reason(notification)
    if reason:
        delivery.status = Delivery.Status.SKIPPED
        delivery.attempt_log = [_log_entry(notification.recipient_email, SKIPPED, error=reason)]
        delivery.save()
        return delivery
    delivery.save()
    enqueue(delivery)
    return delivery


def enqueue(record):
    """Hand ``record``, a delivery or an account email, to the task consumer once the transaction is committed."""
    from .tasks import deliver_account_email, deliver_notification

    task = deliver_account_email if isinstance(record, AccountEmail) else deliver_notification
    transaction.on_commit(partial(task, str(record.pk)))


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


def _record_failure(record, error, *, final_attempt, label, recipient, traceback=True):
    """Log a failed attempt on ``record``, a delivery or an account email.

    :param traceback: Whether the ERROR of an unexpected error carries its
        traceback. The mail to ADMINS then shows the variables of every frame.
    :return: True if the task consumer should retry: the caller re-raises.
        Otherwise the record failed, and an ERROR is logged (mailed to ADMINS).
    """
    outcome = classify(error)
    message = f"{type(error).__name__}: {error}"
    record.attempt_log = [
        *record.attempt_log,
        _log_entry(recipient, outcome, error=message, smtp_code=smtp_code(error)),
    ]
    record.last_error = message
    retry = outcome == TRANSIENT and not final_attempt
    record.status = record.Status.PENDING if retry else record.Status.FAILED
    record.save(update_fields=["attempts", "attempt_log", "last_error", "status", "updated"])
    if retry:
        logger.warning("%s to %s, attempt %s failed, retrying: %s", label, recipient, record.attempts, message)
        return True
    logger.error(
        "%s to %s could not be sent (%s, %s attempts): %s",
        label,
        recipient,
        outcome,
        record.attempts,
        message,
        exc_info=traceback and outcome == PERMANENT and not isinstance(error, (OSError, ValueError)),
    )
    return False


def deliver(delivery_id, *, final_attempt=True):
    """Send one pending delivery and record the attempt, and what was sent.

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
        sent = channel.send(notification)
    except Exception as error:
        label = f"Notification {notification.kind}"
        if _record_failure(
            delivery, error, final_attempt=final_attempt, label=label, recipient=notification.recipient_email
        ):
            raise
        return delivery

    now = timezone.now()
    # A test drive (D20) sent it to its addresses only: the recipient got nothing.
    redirected_to = sent.redirected_to
    delivery.status = Delivery.Status.REDIRECTED if redirected_to else Delivery.Status.SENT
    delivery.sent_at = now
    delivery.subject = sent.subject
    delivery.body = sent.body
    outcome = REDIRECTED if redirected_to else SENT
    delivery.attempt_log = [
        *delivery.attempt_log,
        _log_entry(notification.recipient_email, outcome, now=now, redirected_to=redirected_to),
    ]
    delivery.save(update_fields=["attempts", "attempt_log", "status", "sent_at", "subject", "body", "updated"])
    return delivery


def queue_account_email(user, kind):
    """Queue an email with a link to set the password of ``user``; sent once the transaction is committed.

    :param kind: An :py:class:`AccountEmail.Kind`.
    """
    account_email = AccountEmail.objects.create(user=user, recipient_email=user.email, kind=kind)
    enqueue(account_email)
    return account_email


def account_email_skip_reason(account_email):
    """Why ``account_email`` is not sent after all; empty if it is. Checked when sending."""
    from ..accounts.directory import uses_directory

    user = account_email.user
    if uses_directory():
        return "LDAP is on: RDML sets no passwords."
    if not user.is_active:
        return "The user is not active."
    if account_email.kind == AccountEmail.Kind.NEW_ACCOUNT and user.has_usable_password():
        return "The user has set a password meanwhile."
    return ""


def deliver_account_email(account_email_id, *, final_attempt=True):
    """Send one pending account email to its person, and record the attempt, as :py:func:`deliver` does.

    Never through a channel, so never to the test drive addresses: the link in
    it sets the person's password. Its text is not kept, for the same reason.

    :return: The account email, or None if it no longer exists.
    """
    from ..accounts.passwords import account_email_message

    account_email = AccountEmail.objects.select_related("user").filter(pk=account_email_id).first()
    if account_email is None or account_email.status != AccountEmail.Status.PENDING:
        return account_email

    recipient = account_email.user.email
    if account_email.recipient_email != recipient:
        # Corrected since it was queued: the email goes to the current address.
        account_email.recipient_email = recipient
        account_email.save(update_fields=["recipient_email", "updated"])
    if reason := account_email_skip_reason(account_email):
        account_email.status = AccountEmail.Status.SKIPPED
        account_email.attempt_log = [*account_email.attempt_log, _log_entry(recipient, SKIPPED, error=reason)]
        account_email.save(update_fields=["attempt_log", "status", "updated"])
        return account_email

    account_email.attempts += 1
    try:
        account_email_message(account_email).send(using=ACCOUNT_EMAIL_MAILER)
    except Exception as error:
        label = f"Account email {account_email.kind}"
        # Never a traceback: its variables would show the link (the token) in
        # the mail to ADMINS.
        if _record_failure(
            account_email, error, final_attempt=final_attempt, label=label, recipient=recipient, traceback=False
        ):
            raise
        return account_email

    now = timezone.now()
    account_email.status = AccountEmail.Status.SENT
    account_email.sent_at = now
    account_email.attempt_log = [*account_email.attempt_log, _log_entry(recipient, SENT, now=now)]
    account_email.save(update_fields=["attempts", "attempt_log", "status", "sent_at", "updated"])
    return account_email


def send_again(records):
    """Queue failed deliveries or account emails again; their next attempts go on the same log.

    :return: The records queued.
    """
    queued = []
    for record in records:
        if record.status != record.Status.FAILED:
            continue
        record.status = record.Status.PENDING
        record.save(update_fields=["status", "updated"])
        enqueue(record)
        queued.append(record)
    return queued


def requeue_pending():
    """Queue every pending delivery and account email again, e.g. when the task consumer starts.

    Safe: :py:func:`deliver` and :py:func:`deliver_account_email` skip what
    was sent meanwhile.

    :return: The number queued.
    """
    pending = [
        *Delivery.objects.filter(status=Delivery.Status.PENDING),
        *AccountEmail.objects.filter(status=AccountEmail.Status.PENDING),
    ]
    for record in pending:
        enqueue(record)
    return len(pending)


def dismiss(notifications):
    """Mark ``notifications`` (a queryset) as read. :return: The number dismissed."""
    return notifications.unread().update(read_at=timezone.now())


def purge(now=None):
    """Delete notifications (and their deliveries), and account emails, older than :py:data:`RETENTION`."""
    now = now or timezone.now()
    deleted, _per_model = Notification.objects.filter(created__lt=now - RETENTION).delete()
    deleted_account_emails, _per_model = AccountEmail.objects.filter(created__lt=now - RETENTION).delete()
    return deleted + deleted_account_emails
