# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Where notifications appear: My resources and the edit page (curators), the Django admin (administrators)."""

import smtplib

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.urls import reverse

from rdml.notifications import services
from rdml.notifications.channels import EmailChannel
from rdml.notifications.kinds import KINDS
from rdml.notifications.models import Delivery, Notification, NotificationSettings
from rdml.notifications.recipients import Recipient

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]

HOME = reverse("workspace:home")
REMINDER_TIMINGS = {"reminder_first_after_days": "14", "reminder_repeat_after_days": "30", "reminder_max_count": "3"}
DISMISS_ALL = reverse("workspace:notifications_dismiss_all")


def dismiss_url(notification):
    return reverse("workspace:notification_dismiss", args=[notification.pk])


def edit_url(resource):
    return reverse("workspace:resource_edit", args=[resource.pk])


def tell(user, resource, key="k", kind="curator_added"):
    (notification,) = services.notify(
        kind, recipients=[Recipient(user=user)], key=key, resource=resource, context={"title": resource.title_en}
    )
    return notification


def _raise(error):
    raise error


def grant(user, *codenames):
    user.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="notifications", codename__in=codenames)
    )


@pytest.fixture
def curator_client(client, curator):
    client.force_login(curator)
    return client


# My resources


def test_my_resources_lists_unread_notifications(curator_client, curator, resource):
    notification = tell(curator, resource)

    html = curator_client.get(HOME).content.decode()

    assert "You are now a curator of “Resource”." in html
    assert f'action="{dismiss_url(notification)}"' in html
    assert f'href="{edit_url(resource)}"' in html
    assert "Dismiss all" in html


def test_my_resources_shows_ten_and_counts_the_rest(curator_client, curator, resource):
    for number in range(12):
        tell(curator, resource, key=str(number))

    response = curator_client.get(HOME)

    assert len(response.context["notifications"]) == 10
    assert "(10 of 12)" in response.content.decode()


def test_without_notifications_there_is_no_block(curator_client, curator, resource):
    notification = tell(curator, resource)
    services.dismiss(Notification.objects.filter(pk=notification.pk))

    assert "Dismiss all" not in curator_client.get(HOME).content.decode()


def test_dismiss_marks_read_and_goes_back(curator_client, curator, resource):
    notification = tell(curator, resource)

    response = curator_client.post(dismiss_url(notification), {"next": edit_url(resource)})

    assert response.status_code == 302
    assert response.url == edit_url(resource)
    notification.refresh_from_db()
    assert notification.read_at is not None


def test_dismiss_all_marks_only_ones_own_read(curator_client, curator, other_user, resource):
    tell(curator, resource, key="1")
    tell(curator, resource, key="2")
    others = tell(other_user, resource)

    response = curator_client.post(DISMISS_ALL, {"next": "https://evil.example.org/"})

    assert response.url == HOME  # never to another site
    assert not Notification.objects.filter(recipient_user=curator).unread().exists()
    others.refresh_from_db()
    assert others.read_at is None


def test_others_notifications_are_a_404(curator_client, other_user, resource):
    notification = tell(other_user, resource)

    assert curator_client.post(dismiss_url(notification)).status_code == 404
    notification.refresh_from_db()
    assert notification.read_at is None


def test_dismissing_needs_a_post_and_a_login(client, curator_client, curator, resource):
    notification = tell(curator, resource)

    assert curator_client.get(dismiss_url(notification)).status_code == 405
    assert curator_client.get(DISMISS_ALL).status_code == 405
    client.logout()
    response = client.post(dismiss_url(notification))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_reading_does_not_mark_read(curator_client, curator, resource):
    """D17: only Dismiss does."""
    notification = tell(curator, resource)

    curator_client.get(HOME)
    curator_client.get(edit_url(resource))

    notification.refresh_from_db()
    assert notification.read_at is None


# Edit page


def test_the_edit_page_lists_the_resource_s_latest_notifications(curator_client, curator, resource, other_user):
    read = tell(curator, resource, key="read")
    services.dismiss(Notification.objects.filter(pk=read.pk))
    unread = tell(curator, resource, key="unread")
    tell(other_user, resource, key="others")

    response = curator_client.get(edit_url(resource))

    assert response.context["notifications"] == [unread, read]
    html = response.content.decode()
    assert f'action="{dismiss_url(unread)}"' in html
    assert f'action="{dismiss_url(read)}"' not in html


# Django admin


@pytest.fixture
def staff(django_user_model):
    user = django_user_model.objects.create_user(email="staff@example.org", password="secret")
    user.is_staff = True
    user.save()
    return user


def test_the_settings_need_the_custom_permission(client, staff):
    grant(staff, "view_notification")
    client.force_login(staff)
    changelist = reverse("admin:notifications_notificationsettings_changelist")

    assert client.get(changelist).status_code == 403

    grant(staff, "configure_notifications")
    response = client.get(changelist)
    assert response.status_code == 302
    assert client.get(response.url).status_code == 200


def test_switching_a_kind_off(client, staff, resource):
    grant(staff, "configure_notifications")
    client.force_login(staff)
    settings = NotificationSettings.load()

    response = client.post(
        reverse("admin:notifications_notificationsettings_change", args=[settings.pk]),
        {**REMINDER_TIMINGS, "active_kinds": [key for key in KINDS if key != "resource_created"]},
    )

    assert response.status_code == 302
    settings.refresh_from_db()
    assert settings.disabled_kinds == ["resource_created"]
    assert not settings.is_active("resource_created")
    assert settings.is_active("curator_added")


def test_the_settings_warn_without_a_data_steward_address(client, staff):
    grant(staff, "configure_notifications")
    client.force_login(staff)
    url = reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])

    assert "No data steward email address" in client.get(url).content.decode()


def test_the_log_is_read_only(client, staff, curator, resource):
    grant(staff, "view_notification", "view_delivery")
    client.force_login(staff)
    notification = tell(curator, resource)

    assert client.get(reverse("admin:notifications_notification_changelist")).status_code == 200
    detail = client.get(reverse("admin:notifications_notification_change", args=[notification.pk]))
    assert detail.status_code == 200
    assert b'name="_save"' not in detail.content
    assert client.get(reverse("admin:notifications_notification_add")).status_code == 403
    assert client.get(reverse("admin:notifications_delivery_changelist")).status_code == 200


def test_a_delivery_shows_its_text_as_sent(client, staff, steward, resource):
    grant(staff, "view_delivery")
    client.force_login(staff)
    resource.title_en = "Panel <b>one</b>"
    resource.save()
    (notification,) = services.notify(
        "resource_created",
        recipients=[Recipient(email="steward@example.org")],
        key="k",
        resource=resource,
        context={"title": resource.title_en, "actor": "Mona Manager"},
    )
    delivery = services.deliver(notification.deliveries.get().pk)

    changelist = client.get(reverse("admin:notifications_delivery_changelist")).content.decode()
    detail = client.get(reverse("admin:notifications_delivery_change", args=[delivery.pk])).content.decode()

    assert "Panel &lt;b&gt;one&lt;/b&gt;" in changelist  # the subject
    assert "<pre" in detail
    assert "Panel &lt;b&gt;one&lt;/b&gt;" in detail
    assert "Panel <b>one</b>" not in detail  # escaped


def test_send_again_queues_failed_deliveries_and_records_it(
    client, staff, steward, resource, monkeypatch, send_notifications, mailoutbox
):
    grant(staff, "view_delivery", "change_delivery")
    client.force_login(staff)
    (notification,) = services.notify(
        "resource_created", recipients=[Recipient(email="steward@example.org")], key="k", resource=resource
    )
    delivery = notification.deliveries.get()
    with monkeypatch.context() as patch:
        patch.setattr(
            EmailChannel,
            "send",
            lambda self, notification: _raise(
                smtplib.SMTPRecipientsRefused({"steward@example.org": (550, b"User unknown")})
            ),
        )
        services.deliver(delivery.pk)

    with send_notifications():
        response = client.post(
            reverse("admin:notifications_delivery_changelist"),
            {"action": "send_again", "_selected_action": [delivery.pk]},
        )

    assert response.status_code == 302
    delivery.refresh_from_db()
    assert delivery.status == Delivery.Status.SENT
    assert [entry["outcome"] for entry in delivery.attempt_log] == [services.PERMANENT, services.SENT]
    assert [message.sent_using for message in mailoutbox].count("notifications") == 1  # also: the error to ADMINS
    assert LogEntry.objects.get(object_id=str(delivery.pk)).get_change_message() == (
        "Queued again: Send failed deliveries again."
    )


def test_the_admin_index_shows_notifications_and_warnings(client, staff, resource):
    grant(staff, "view_notification")
    client.force_login(staff)
    services.notify(
        "resource_created",
        recipients=[Recipient(email="")],
        key="k",
        resource=resource,
        context={"title": "Resource", "actor": "Mona Manager"},
    )
    Delivery.objects.update(status=Delivery.Status.FAILED)

    html = client.get(reverse("admin:index")).content.decode()

    assert "Latest notifications" in html
    assert "Research resource “Resource” was created by Mona Manager." in html
    assert "1 notification delivery failed in the last 7 days." in html
    assert "No data steward email address" in html


def test_the_admin_index_hides_notifications_without_the_permission(client, staff):
    client.force_login(staff)

    assert "Latest notifications" not in client.get(reverse("admin:index")).content.decode()
