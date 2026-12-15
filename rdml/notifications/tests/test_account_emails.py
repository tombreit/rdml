# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Account emails: a link to set a password, sent by the task consumer, always to the person, never stored."""

import datetime
import logging
import smtplib
from types import SimpleNamespace

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.contrib.auth.tokens import default_token_generator
from django.core.mail.backends import locmem
from django.urls import reverse
from django.utils import timezone

from rdml.notifications import services, tasks
from rdml.notifications.models import AccountEmail, NotificationSettings

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("no_directory", "allow_localhost", "plain_static_storage"),
]

NEW_ACCOUNT = AccountEmail.Kind.NEW_ACCOUNT
PASSWORD_RESET = AccountEmail.Kind.PASSWORD_RESET
LINK = "https://example.com/accounts/reset/"


@pytest.fixture
def new_curator(curator):
    """A curator as an administrator adds them without LDAP: no password yet."""
    curator.set_unusable_password()
    curator.save()
    return curator


@pytest.fixture
def smtp_error(monkeypatch):
    """``smtp_error(error)``: from now on, the mailer ``notifications`` raises ``error``; ``smtp_error(None)``: no
    more."""

    def install(error):
        def send_messages(self, messages):
            if self.alias == "notifications" and error is not None:
                raise error
            return original(self, messages)

        monkeypatch.setattr(locmem.EmailBackend, "send_messages", send_messages)

    original = locmem.EmailBackend.send_messages
    return install


@pytest.fixture
def staff(django_user_model):
    user = django_user_model.objects.create_user(email="staff@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="notifications",
            codename__in=["view_notification", "view_accountemail", "change_accountemail"],
        )
    )
    return user


def account_mails(mailoutbox):
    """Without the error mails to ADMINS (mailer ``admin-logging``)."""
    return [message for message in mailoutbox if message.sent_using == "notifications"]


def deliver(account_email, **kwargs):
    return services.deliver_account_email(account_email.pk, **kwargs)


# Queuing and sending


def test_queued_it_is_pending_and_sent_once_committed(new_curator, send_notifications, mailoutbox):
    with send_notifications():
        account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
        assert account_email.status == AccountEmail.Status.PENDING
        assert mailoutbox == []

    account_email.refresh_from_db()
    assert (account_email.status, account_email.attempts) == (AccountEmail.Status.SENT, 1)
    assert account_email.sent_at is not None
    assert [entry["outcome"] for entry in account_email.attempt_log] == [services.SENT]
    assert account_email.attempt_log[0]["recipient"] == "curator@example.org"


def test_the_email_goes_to_the_person_with_a_fresh_link(new_curator, settings, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = "[rdml]: "

    deliver(services.queue_account_email(new_curator, NEW_ACCOUNT))

    (message,) = account_mails(mailoutbox)
    assert message.to == ["curator@example.org"]
    assert message.subject == "[rdml]: Your new account: set your password"
    assert f"\n{LINK}" in message.body
    assert message.extra_headers["X-RDML-Account-Email"] == "new_account"
    assert message.extra_headers["Auto-Submitted"] == "auto-generated"
    message.message()  # serializes: headers are valid


def test_a_reset_email_has_its_own_text(curator, settings, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = "[rdml]: "

    deliver(services.queue_account_email(curator, PASSWORD_RESET))

    (message,) = account_mails(mailoutbox)
    assert message.subject == "[rdml]: Set your password"
    assert f"\n{LINK}" in message.body


def test_an_address_corrected_since_counts(new_curator, mailoutbox):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    new_curator.email = "cleo@example.org"
    new_curator.save()

    account_email = deliver(account_email)

    assert [message.to for message in account_mails(mailoutbox)] == [["cleo@example.org"]]
    assert account_email.recipient_email == "cleo@example.org"


def test_sent_once_even_if_queued_twice(new_curator, mailoutbox):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)

    deliver(account_email)
    deliver(account_email)

    assert len(account_mails(mailoutbox)) == 1


# Skipped when sending


def test_skipped_once_the_password_is_set(new_curator, mailoutbox):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    new_curator.set_password("a-new-Passw0rd!")
    new_curator.save()

    account_email = deliver(account_email)

    assert account_email.status == AccountEmail.Status.SKIPPED
    assert account_email.attempt_log[-1]["error"] == "The user has set a password meanwhile."
    assert mailoutbox == []


def test_skipped_for_an_inactive_user(curator, mailoutbox):
    account_email = services.queue_account_email(curator, PASSWORD_RESET)
    curator.is_active = False
    curator.save()

    assert deliver(account_email).status == AccountEmail.Status.SKIPPED
    assert mailoutbox == []


def test_skipped_with_ldap(new_curator, settings, mailoutbox):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    settings.AUTH_LDAP = True

    account_email = deliver(account_email)

    assert account_email.status == AccountEmail.Status.SKIPPED
    assert account_email.attempt_log[-1]["error"] == "LDAP is on: RDML sets no passwords."
    assert mailoutbox == []


# Errors


def test_a_transient_error_is_raised_for_a_retry(new_curator, smtp_error, caplog):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    smtp_error(smtplib.SMTPServerDisconnected("Connection unexpectedly closed"))

    with caplog.at_level(logging.WARNING, logger="rdml.notifications"), pytest.raises(smtplib.SMTPServerDisconnected):
        deliver(account_email, final_attempt=False)

    account_email.refresh_from_db()
    assert (account_email.status, account_email.attempts) == (AccountEmail.Status.PENDING, 1)
    assert account_email.last_error == "SMTPServerDisconnected: Connection unexpectedly closed"
    assert [record.levelname for record in caplog.records] == ["WARNING"]


def test_the_last_attempt_fails_and_logs_an_error_for_the_admins(new_curator, smtp_error, caplog, settings, mailoutbox):
    settings.ADMINS = ["it@example.org"]
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    smtp_error(ConnectionRefusedError(111, "Connection refused"))

    with caplog.at_level(logging.WARNING, logger="rdml.notifications"):
        account_email = deliver(account_email, final_attempt=True)

    assert account_email.status == AccountEmail.Status.FAILED
    assert [record.levelname for record in caplog.records] == ["ERROR"]
    assert "Account email new_account to curator@example.org could not be sent" in caplog.records[0].getMessage()
    (error_mail,) = mailoutbox
    assert error_mail.to == ["it@example.org"]
    assert LINK not in error_mail.body


def test_an_unexpected_error_is_mailed_to_the_admins_without_the_link(new_curator, monkeypatch, settings, mailoutbox):
    """A traceback in the mail to ADMINS would show the variables of every frame: the token, too."""
    settings.ADMINS = ["it@example.org"]
    tokens = []
    make_token = default_token_generator.make_token
    monkeypatch.setattr(
        default_token_generator, "make_token", lambda user: tokens.append(make_token(user)) or tokens[-1]
    )

    def broken(template_name, context):
        raise KeyError("a broken translation")  # after the token is made: it is in the caller's variables

    monkeypatch.setattr("rdml.accounts.passwords.render_to_string", broken)

    account_email = deliver(services.queue_account_email(new_curator, NEW_ACCOUNT))

    assert account_email.status == AccountEmail.Status.FAILED
    (error_mail,) = mailoutbox
    assert error_mail.to == ["it@example.org"]
    assert "KeyError: 'a broken translation'" in error_mail.body
    (token,) = tokens
    for text in [error_mail.body, *(content for content, _type in getattr(error_mail, "alternatives", []))]:
        assert token not in text


def test_the_task_retries_until_the_last_attempt(new_curator, smtp_error):
    account_email_id = str(services.queue_account_email(new_curator, NEW_ACCOUNT).pk)
    smtp_error(TimeoutError("timed out"))

    with pytest.raises(TimeoutError):
        tasks.deliver_account_email.call_local(account_email_id, task=SimpleNamespace(retries=2))
    tasks.deliver_account_email.call_local(account_email_id, task=SimpleNamespace(retries=0))

    account_email = AccountEmail.objects.get()
    assert (account_email.status, account_email.attempts) == (AccountEmail.Status.FAILED, 2)


# The test drive


def test_the_test_drive_never_gets_an_account_email(new_curator, mailoutbox):
    settings = NotificationSettings.load()
    settings.test_drive_addresses = "tester@example.org"
    settings.save()

    account_email = deliver(services.queue_account_email(new_curator, NEW_ACCOUNT))

    (message,) = account_mails(mailoutbox)
    assert message.to == ["curator@example.org"]
    assert "Test drive" not in message.subject + message.body
    assert account_email.status == AccountEmail.Status.SENT
    assert "redirected_to" not in account_email.attempt_log[-1]


# Upkeep


def test_pending_account_emails_are_queued_again(new_curator, send_notifications, mailoutbox):
    services.queue_account_email(new_curator, NEW_ACCOUNT)  # queued on commit: never, in a test

    with send_notifications():
        assert services.requeue_pending() == 1

    assert AccountEmail.objects.get().status == AccountEmail.Status.SENT
    assert len(account_mails(mailoutbox)) == 1


def test_purge_deletes_account_emails_after_a_year(new_curator):
    old = services.queue_account_email(new_curator, NEW_ACCOUNT)
    new = services.queue_account_email(new_curator, PASSWORD_RESET)
    AccountEmail.objects.filter(pk=old.pk).update(created=timezone.now() - datetime.timedelta(days=366))

    services.purge()

    assert list(AccountEmail.objects.all()) == [new]


def test_failed_and_stuck_account_emails(new_curator):
    failed = services.queue_account_email(new_curator, NEW_ACCOUNT)
    stuck = services.queue_account_email(new_curator, NEW_ACCOUNT)
    services.queue_account_email(new_curator, NEW_ACCOUNT)  # fresh
    AccountEmail.objects.filter(pk=failed.pk).update(status=AccountEmail.Status.FAILED)
    AccountEmail.objects.filter(pk=stuck.pk).update(updated=timezone.now() - datetime.timedelta(hours=2))

    assert AccountEmail.objects.failed_recently().get() == failed
    assert AccountEmail.objects.stuck().get() == stuck


# The backend


def test_the_backend_shows_who_and_when_but_never_the_link(client, staff, new_curator, mailoutbox):
    account_email = deliver(services.queue_account_email(new_curator, NEW_ACCOUNT))
    assert LINK in account_mails(mailoutbox)[0].body
    client.force_login(staff)

    changelist = client.get(reverse("admin:notifications_accountemail_changelist")).content.decode()
    detail = client.get(reverse("admin:notifications_accountemail_change", args=[account_email.pk])).content.decode()

    assert "curator@example.org" in changelist
    assert "New account: set your password" in changelist
    assert 'name="_save"' not in detail
    for html in [changelist, detail]:
        assert "/accounts/reset/" not in html
    assert client.get(reverse("admin:notifications_accountemail_add")).status_code == 403


def test_send_again_makes_a_new_link_and_records_it(
    client, staff, new_curator, smtp_error, send_notifications, mailoutbox
):
    account_email = services.queue_account_email(new_curator, NEW_ACCOUNT)
    smtp_error(smtplib.SMTPRecipientsRefused({"curator@example.org": (550, b"User unknown")}))
    deliver(account_email)
    smtp_error(None)  # the cause is fixed
    client.force_login(staff)

    with send_notifications():
        response = client.post(
            reverse("admin:notifications_accountemail_changelist"),
            {"action": "send_again", "_selected_action": [account_email.pk]},
        )

    assert response.status_code == 302
    account_email.refresh_from_db()
    assert account_email.status == AccountEmail.Status.SENT
    assert [entry["outcome"] for entry in account_email.attempt_log] == [services.PERMANENT, services.SENT]
    (message,) = account_mails(mailoutbox)
    assert f"\n{LINK}" in message.body
    assert LogEntry.objects.get(object_id=str(account_email.pk)).get_change_message() == (
        "Queued again: Send failed account emails again."
    )


def test_the_admin_index_warns_about_failed_and_stuck_account_emails(client, staff, new_curator):
    failed = services.queue_account_email(new_curator, NEW_ACCOUNT)
    stuck = services.queue_account_email(new_curator, NEW_ACCOUNT)
    AccountEmail.objects.filter(pk=failed.pk).update(status=AccountEmail.Status.FAILED)
    AccountEmail.objects.filter(pk=stuck.pk).update(updated=timezone.now() - datetime.timedelta(hours=2))
    client.force_login(staff)

    html = client.get(reverse("admin:index")).content.decode()

    assert "1 account email failed in the last 7 days: someone did not get their link." in html
    assert "1 account email has been pending for over an hour: is the task consumer running?" in html
