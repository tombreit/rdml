# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Creating notifications, delivering them, and auditing every attempt."""

import datetime
import logging
import smtplib
from types import SimpleNamespace

import pytest
from django.core.mail import MailerDoesNotExist
from django.core.mail.backends import locmem
from django.utils import timezone

from rdml.notifications import services, tasks
from rdml.notifications.models import Delivery, Notification, NotificationSettings
from rdml.notifications.recipients import Recipient

pytestmark = pytest.mark.django_db

STEWARD = Recipient(email="steward@example.org")


def notify(**kwargs):
    arguments = {"recipients": [STEWARD], "key": "event-1", "context": {"title": "Civic panel", "actor": "Mona"}}
    return services.notify("resource_created", **{**arguments, **kwargs})


def delivery_of(notification):
    return notification.deliveries.get()


def notification_mails(mailoutbox):
    """Without the error mails to ADMINS (``mail_admins``, mailer ``admin-logging``)."""
    return [message for message in mailoutbox if message.sent_using == "notifications"]


@pytest.fixture
def smtp_error(monkeypatch):
    """``smtp_error(error)``: from now on, the mailer ``notifications`` raises ``error``."""

    def install(error):
        def send_messages(self, messages):
            if self.alias == "notifications":
                raise error
            return original(self, messages)

        monkeypatch.setattr(locmem.EmailBackend, "send_messages", send_messages)

    original = locmem.EmailBackend.send_messages
    return install


# Creating


def test_notify_creates_a_notification_with_a_queued_delivery(resource, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks() as callbacks:
        (notification,) = notify(resource=resource)

    assert notification.resource == resource
    assert notification.recipient_email == "steward@example.org"
    assert notification.summary == "Research resource “Civic panel” was created by Mona."
    delivery = delivery_of(notification)
    assert (delivery.channel, delivery.status, delivery.attempts) == ("email", Delivery.Status.PENDING, 0)
    assert len(callbacks) == 1  # queued for the consumer once committed


def test_the_same_event_reaches_a_recipient_once(db):
    notify()

    assert notify() == []
    assert Notification.objects.count() == Delivery.objects.count() == 1


def test_a_switched_off_kind_creates_nothing(db):
    settings = NotificationSettings.load()
    settings.disabled_kinds = ["resource_created"]
    settings.save()

    assert notify() == []
    assert not Notification.objects.exists()


def test_the_actor_is_left_out_but_never_the_data_steward(curator):
    notifications = services.notify(
        "doi_registered", recipients=[Recipient(user=curator), STEWARD], key="10.12345/abc:registered", actor=curator
    )

    assert [notification.recipient_email for notification in notifications] == ["steward@example.org"]


def test_without_a_data_steward_address_the_delivery_is_skipped(db, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks() as callbacks:
        (notification,) = notify(recipients=[Recipient(email="")])

    delivery = delivery_of(notification)
    assert delivery.status == Delivery.Status.SKIPPED
    (entry,) = delivery.attempt_log
    assert entry["outcome"] == services.SKIPPED
    assert "Organization › Branding" in entry["error"]
    assert callbacks == []  # nothing to send


def test_unknown_kinds_are_refused(db):
    with pytest.raises(ValueError):
        services.notify("no_such_kind", recipients=[STEWARD], key="x")


# Delivering


def test_deliver_sends_the_email_and_logs_the_attempt(resource, steward, mailoutbox):
    (notification,) = notify(resource=resource)

    delivery = services.deliver(delivery_of(notification).pk)

    assert delivery.status == Delivery.Status.SENT
    assert delivery.sent_at is not None
    assert delivery.attempts == 1
    assert [entry["outcome"] for entry in delivery.attempt_log] == [services.SENT]
    assert delivery.attempt_log[0]["recipient"] == "steward@example.org"
    assert [message.to for message in mailoutbox] == [["steward@example.org"]]


def test_a_sent_delivery_keeps_the_text_it_was_sent_with(resource, steward, mailoutbox):
    (notification,) = notify(resource=resource)

    delivery = services.deliver(delivery_of(notification).pk)

    (message,) = notification_mails(mailoutbox)
    delivery.refresh_from_db()
    assert (delivery.subject, delivery.body) == (message.subject, message.body)
    assert "Civic panel" in delivery.body


def test_a_delivery_queued_twice_is_sent_once(resource, steward, mailoutbox):
    (notification,) = notify(resource=resource)

    services.deliver(delivery_of(notification).pk)
    services.deliver(delivery_of(notification).pk)

    assert len(mailoutbox) == 1


def test_a_transient_error_is_logged_and_raised_for_a_retry(resource, smtp_error, caplog):
    (notification,) = notify(resource=resource)
    smtp_error(smtplib.SMTPServerDisconnected("Connection unexpectedly closed"))

    with caplog.at_level(logging.WARNING, logger="rdml.notifications"), pytest.raises(smtplib.SMTPServerDisconnected):
        services.deliver(delivery_of(notification).pk, final_attempt=False)

    delivery = delivery_of(notification)
    assert (delivery.status, delivery.attempts) == (Delivery.Status.PENDING, 1)
    assert delivery.attempt_log[-1]["outcome"] == services.TRANSIENT
    assert delivery.last_error == "SMTPServerDisconnected: Connection unexpectedly closed"
    assert [record.levelname for record in caplog.records] == ["WARNING"]


def test_the_last_attempt_fails_and_logs_an_error_for_the_admins(resource, smtp_error, caplog, settings, mailoutbox):
    settings.ADMINS = ["it@example.org"]
    (notification,) = notify(resource=resource)
    smtp_error(ConnectionRefusedError(111, "Connection refused"))

    with caplog.at_level(logging.WARNING, logger="rdml.notifications"):
        delivery = services.deliver(delivery_of(notification).pk, final_attempt=True)

    assert delivery.status == Delivery.Status.FAILED
    assert delivery.attempt_log[-1]["outcome"] == services.TRANSIENT
    assert (delivery.subject, delivery.body) == ("", "")  # never sent
    assert [record.levelname for record in caplog.records] == ["ERROR"]
    (error_mail,) = mailoutbox
    assert error_mail.to == ["it@example.org"]
    assert "could not be sent" in error_mail.subject


def test_a_refused_recipient_fails_at_once_with_its_smtp_code(resource, smtp_error):
    (notification,) = notify(resource=resource)
    smtp_error(smtplib.SMTPRecipientsRefused({"steward@example.org": (550, b"5.1.1 User unknown")}))

    delivery = services.deliver(delivery_of(notification).pk, final_attempt=False)  # no retry: no raise

    assert delivery.status == Delivery.Status.FAILED
    entry = delivery.attempt_log[-1]
    assert (entry["outcome"], entry["smtp_code"]) == (services.PERMANENT, 550)


def test_greylisting_is_retried(resource, smtp_error):
    (notification,) = notify(resource=resource)
    smtp_error(smtplib.SMTPRecipientsRefused({"steward@example.org": (451, b"4.7.1 Try again later")}))

    with pytest.raises(smtplib.SMTPRecipientsRefused):
        services.deliver(delivery_of(notification).pk, final_attempt=False)

    assert delivery_of(notification).attempt_log[-1]["smtp_code"] == 451


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (ConnectionRefusedError(111, "Connection refused"), services.TRANSIENT),
        (TimeoutError("timed out"), services.TRANSIENT),
        (smtplib.SMTPServerDisconnected(), services.TRANSIENT),
        (smtplib.SMTPDataError(452, b"Insufficient storage"), services.TRANSIENT),
        (smtplib.SMTPDataError(554, b"Rejected"), services.PERMANENT),
        (smtplib.SMTPSenderRefused(553, b"Sender refused", "rdml@example.org"), services.PERMANENT),
        (ValueError("Invalid address"), services.PERMANENT),
        (KeyError("context"), services.PERMANENT),
        (MailerDoesNotExist(alias="notifications"), services.CONFIGURATION),
    ],
)
def test_classify(error, outcome):
    assert services.classify(error) == outcome


def test_send_again_continues_the_same_log(resource, steward, smtp_error, monkeypatch, mailoutbox):
    (notification,) = notify(resource=resource)
    smtp_error(smtplib.SMTPRecipientsRefused({"steward@example.org": (550, b"User unknown")}))
    services.deliver(delivery_of(notification).pk)
    monkeypatch.undo()

    (queued,) = services.send_again(Delivery.objects.all())
    delivery = services.deliver(queued.pk)

    assert delivery.status == Delivery.Status.SENT
    assert delivery.attempts == 2
    assert [entry["outcome"] for entry in delivery.attempt_log] == [services.PERMANENT, services.SENT]
    assert len(notification_mails(mailoutbox)) == 1


def test_send_again_leaves_sent_deliveries_alone(resource, steward):
    (notification,) = notify(resource=resource)
    services.deliver(delivery_of(notification).pk)

    assert services.send_again(Delivery.objects.all()) == []


def test_pending_deliveries_are_queued_again(resource, steward, send_notifications, mailoutbox):
    notify(resource=resource)  # queued on commit: never, in a test

    with send_notifications():
        assert services.requeue_pending() == 1

    assert Delivery.objects.get().status == Delivery.Status.SENT
    assert len(mailoutbox) == 1


def test_the_task_retries_until_the_last_attempt(resource, smtp_error):
    (notification,) = notify(resource=resource)
    delivery_id = str(delivery_of(notification).pk)
    smtp_error(TimeoutError("timed out"))

    with pytest.raises(TimeoutError):
        tasks.deliver_notification.call_local(delivery_id, task=SimpleNamespace(retries=2))
    tasks.deliver_notification.call_local(delivery_id, task=SimpleNamespace(retries=0))

    delivery = delivery_of(notification)
    assert (delivery.status, delivery.attempts) == (Delivery.Status.FAILED, 2)


# Reading, retention


def test_dismiss_marks_notifications_read(db):
    notify()

    assert services.dismiss(Notification.objects.all()) == 1
    assert services.dismiss(Notification.objects.all()) == 0
    assert Notification.objects.get().read_at is not None


def test_purge_deletes_notifications_after_a_year(db):
    (old,) = notify(key="old")
    notify(key="new")
    Notification.objects.filter(pk=old.pk).update(created=timezone.now() - datetime.timedelta(days=366))

    services.purge()

    assert list(Notification.objects.values_list("key", flat=True)) == ["new"]
    assert Delivery.objects.count() == 1


def test_failed_and_stuck_deliveries(db):
    (failed,) = notify(key="failed")
    (stuck,) = notify(key="stuck")
    notify(key="fresh")
    Delivery.objects.filter(notification=failed).update(status=Delivery.Status.FAILED)
    Delivery.objects.filter(notification=stuck).update(updated=timezone.now() - datetime.timedelta(hours=2))

    assert Delivery.objects.failed_recently().get().notification == failed
    assert Delivery.objects.stuck().get().notification == stuck
