# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The email test drive (D20): while addresses are set, every notification email goes to them only."""

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.urls import reverse

from rdml.notifications import events, services
from rdml.notifications.models import Delivery, Notification, NotificationSettings, split_addresses, validate_addresses

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]

TESTERS = ["tester@example.org", "second@example.org"]
REMINDER_TIMINGS = {"reminder_first_after_days": "14", "reminder_repeat_after_days": "30", "reminder_max_count": "3"}


def set_test_drive_addresses(addresses):
    settings = NotificationSettings.load()
    settings.test_drive_addresses = "\n".join(addresses)
    settings.save()


def notification_mails(mailoutbox):
    """Without the error mails to ADMINS (mailer ``admin-logging``)."""
    return [message for message in mailoutbox if message.sent_using == "notifications"]


@pytest.fixture
def staff(django_user_model):
    user = django_user_model.objects.create_user(email="staff@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(*Permission.objects.filter(codename__in=["configure_notifications", "view_notification"]))
    return user


# The addresses


def test_split_addresses():
    assert split_addresses(" a@example.org\nb@example.org, c@example.org;a@example.org\n\n") == [
        "a@example.org",
        "b@example.org",
        "c@example.org",
    ]
    assert split_addresses("") == split_addresses(None) == []


def test_validate_addresses_names_the_invalid_ones():
    validate_addresses("a@example.org\nb@example.org")
    validate_addresses("")

    with pytest.raises(ValidationError) as error:
        validate_addresses("a@example.org\nnot-an-address\nb@")

    assert error.value.messages == ["Not an email address: not-an-address, b@"]


def test_no_addresses_no_test_drive(db):
    assert NotificationSettings.load().test_drive_recipients() == []


# The emails


def test_curators_emails_go_to_the_test_drive_only(
    resource, curator, steward, settings, send_notifications, mailoutbox
):
    settings.EMAIL_SUBJECT_PREFIX = "[RDML] "
    set_test_drive_addresses(TESTERS)

    with send_notifications():
        events.curators_changed(resource, set(), None)

    (message,) = notification_mails(mailoutbox)
    assert message.to == TESTERS
    assert message.cc == message.bcc == message.reply_to == []
    assert message.subject == "[RDML] [Test drive] You are now a curator of Resource"
    assert message.extra_headers["X-RDML-Original-To"] == "curator@example.org"
    assert message.extra_headers["X-RDML-Notification"] == "curator_added"
    assert message.body.startswith(
        "Test drive: RDML would have sent this email to\n"
        "  To:        Cleo Curator <curator@example.org>\n"
        "  Reply-To:  steward@example.org\n" + "-" * 72 + "\n\nHello Cleo Curator,\n"
    )

    delivery = Delivery.objects.get()
    assert delivery.status == Delivery.Status.REDIRECTED
    assert delivery.get_status_display() == "Sent to the test drive"
    assert delivery.sent_at is not None
    # The text the testers got: tagged, with whom it was meant for.
    assert (delivery.subject, delivery.body) == (message.subject, message.body)
    (entry,) = delivery.attempt_log
    assert (entry["outcome"], entry["recipient"], entry["redirected_to"]) == (
        "redirected",
        "curator@example.org",
        TESTERS,
    )


def test_the_data_steward_s_emails_go_to_the_test_drive_too(resource, curator, steward, send_notifications, mailoutbox):
    set_test_drive_addresses(["tester@example.org"])

    with send_notifications():
        events.resource_created(resource, curator)

    (message,) = notification_mails(mailoutbox)
    assert message.to == ["tester@example.org"]
    assert message.extra_headers["X-RDML-Original-To"] == "steward@example.org"
    assert "  To:        steward@example.org\n" + "-" * 72 in message.body
    assert "Reply-To" not in message.body  # the data steward's own emails have none


def test_the_addresses_count_when_the_email_is_sent(resource, curator, steward, mailoutbox):
    """Queued before the test drive started: it still goes to the test drive."""
    events.curators_changed(resource, set(), None)  # queued; tests never commit, so not yet sent
    notification = Notification.objects.get()
    set_test_drive_addresses(["tester@example.org"])

    services.deliver(notification.deliveries.get().pk)

    assert [message.to for message in notification_mails(mailoutbox)] == [["tester@example.org"]]


def test_without_addresses_emails_go_to_their_recipients(resource, curator, steward, send_notifications, mailoutbox):
    set_test_drive_addresses(TESTERS)
    set_test_drive_addresses([])

    with send_notifications():
        events.curators_changed(resource, set(), None)

    (message,) = notification_mails(mailoutbox)
    assert message.to == ["curator@example.org"]
    assert message.reply_to == ["steward@example.org"]
    assert "X-RDML-Original-To" not in message.extra_headers
    assert not message.subject.startswith("[Test drive]")
    assert Delivery.objects.get().status == Delivery.Status.SENT


def test_the_app_still_lists_the_notifications(client, resource, curator, steward, send_notifications):
    """Only the emails are redirected: curators see their notifications in RDML as always."""
    set_test_drive_addresses(TESTERS)
    with send_notifications():
        events.curators_changed(resource, set(), None)
    client.force_login(curator)

    response = client.get(reverse("workspace:home"))

    assert [notification.kind for notification in response.context["notifications"]] == ["curator_added"]


# The settings


def test_the_settings_save_the_addresses_one_per_line(client, staff):
    client.force_login(staff)
    url = reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])

    response = client.post(
        url, {**REMINDER_TIMINGS, "test_drive_addresses": "tester@example.org, second@example.org tester@example.org"}
    )

    assert response.status_code == 302
    settings = NotificationSettings.load()
    assert settings.test_drive_addresses == "tester@example.org\nsecond@example.org"
    assert settings.test_drive_recipients() == TESTERS


def test_the_settings_refuse_an_invalid_address(client, staff):
    client.force_login(staff)
    url = reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])

    response = client.post(url, {**REMINDER_TIMINGS, "test_drive_addresses": "tester@example.org\ntester"})

    assert response.status_code == 200
    assert response.context["adminform"].form.errors["test_drive_addresses"] == ["Not an email address: tester"]
    assert NotificationSettings.load().test_drive_addresses == ""


def test_the_backend_warns_during_the_test_drive(client, staff, steward):
    client.force_login(staff)
    settings_url = reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])
    warning = "Test drive: notification emails go to tester@example.org, second@example.org, not to their recipients."

    assert warning not in client.get(settings_url).content.decode()

    set_test_drive_addresses(TESTERS)

    assert warning in client.get(settings_url).content.decode()
    assert warning in client.get(reverse("admin:index")).content.decode()
