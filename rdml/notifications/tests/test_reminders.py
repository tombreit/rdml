# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Reminders to complete a record (PLANS/notifications.md, §8.3)."""

import datetime
from io import StringIO
from unittest import mock

import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.urls import reverse

from rdml.notifications import reminders, services, tasks
from rdml.notifications.models import Notification, NotificationSettings
from rdml.research.models import ResearchResource

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]

T0 = datetime.datetime(2026, 1, 5, 8, 0, tzinfo=datetime.UTC)


def days(number, hours=0):
    return T0 + datetime.timedelta(days=number, hours=hours)


def configure(**changes):
    settings = NotificationSettings.load()
    for name, value in {"reminders_enabled": True, "reminders_active_since": days(-100), **changes}.items():
        setattr(settings, name, value)
    settings.save()
    return settings


def remind(now):
    """The daily job at ``now``; notifications get ``now`` as their creation time."""
    with mock.patch("django.utils.timezone.now", return_value=now):
        return [(due.resource.slug, due.number) for due in reminders.send_due_reminders(now)]


def received(user):
    return list(
        Notification.objects.filter(kind="fields_reminder", recipient_user=user)
        .order_by("created")
        .values_list("key", flat=True)
    )


@pytest.fixture
def resource(resource, curator):
    """Created at T0, curated, every recommended field empty."""
    ResearchResource.objects.filter(pk=resource.pk).update(created=T0)
    resource.refresh_from_db()
    return resource


# The rules


def test_first_reminder_after_the_delay_then_repeats_up_to_the_maximum(resource, curator):
    configure()

    timeline = {at: remind(days(at)) for at in (13, 14, 14.5, 43, 44, 74, 104, 200)}

    assert timeline == {
        13: [],
        14: [("resource", 1)],
        14.5: [],
        43: [],
        44: [("resource", 2)],  # 30 days after the first
        74: [("resource", 3)],
        104: [],  # at most 3
        200: [],
    }
    assert received(curator) == [f"{resource.pk}:reminder:{number}" for number in (1, 2, 3)]


def test_older_resources_wait_for_the_delay_after_reminders_were_switched_on(resource):
    ResearchResource.objects.filter(pk=resource.pk).update(created=days(-365))
    configure(reminders_active_since=T0)

    assert remind(days(13)) == []
    assert remind(days(14)) == [("resource", 1)]


def test_switching_reminders_on_records_when(db):
    settings = NotificationSettings.load()
    assert settings.reminders_active_since is None

    with mock.patch("django.utils.timezone.now", return_value=T0):
        settings.reminders_enabled = True
        settings.save()
    settings.reminders_enabled = False
    settings.save()
    settings.reminders_enabled = True
    settings.save()

    assert NotificationSettings.load().reminders_active_since == T0  # the first time only


def test_nothing_is_due_while_reminders_were_never_on(resource):
    assert reminders.due_reminders(days(1000)) == ([], [])


def test_nothing_is_sent_while_reminders_are_off(resource):
    configure(reminders_enabled=False)

    due, _without_curators = reminders.due_reminders(days(14))
    assert len(due) == 1
    assert remind(days(14)) == []


def test_no_repeats(resource):
    configure(reminder_repeat_after_days=0)

    assert remind(days(14)) == [("resource", 1)]
    assert remind(days(400)) == []


def test_complete_records_get_no_reminder(resource):
    configure(recommended_checks=["website"])
    resource.website = "https://example.org"
    resource.save()

    assert remind(days(100)) == []


def test_without_recommended_fields_there_are_no_reminders(resource):
    configure(recommended_checks=[])

    assert reminders.due_reminders(days(100)) == ([], [])


def test_resources_without_an_active_curator_are_listed_not_reminded(resource, curator):
    configure()
    curator.is_active = False
    curator.save()

    due, without_curators = reminders.due_reminders(days(14))

    assert (due, without_curators) == ([], [resource])


def test_a_curator_added_later_gets_the_next_reminder(resource, curator, other_user):
    configure()
    remind(days(14))
    resource.curators.add(other_user)

    remind(days(44))

    assert received(curator) == [f"{resource.pk}:reminder:1", f"{resource.pk}:reminder:2"]
    assert received(other_user) == [f"{resource.pk}:reminder:2"]


def test_the_daily_task(resource, curator, send_notifications, mailoutbox):
    configure(reminders_active_since=days(-1000))
    ResearchResource.objects.filter(pk=resource.pk).update(created=days(-1000))

    with send_notifications():
        tasks.send_due_reminders.call_local()

    assert [message.to for message in mailoutbox] == [["curator@example.org"]]


# The email


def test_the_email_lists_what_is_open_and_links_to_it(resource, curator, settings, steward, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = ""
    configure(recommended_checks=["website", "creators", "abstract_en", "keywords"])
    remind(days(14))

    services.deliver(Notification.objects.get().deliveries.get().pk)

    (message,) = mailoutbox
    assert message.subject == "Reminder: complete the record of Resource"
    assert "Still open:\n  - Project website\n  - At least one creator\n  - Abstract (English)\n  - Keywords\n" in (
        message.body
    )
    assert f"/workspace/resource/{resource.pk}/?open=basics,creators,description\n" in message.body
    assert "Reminder 1 of at most 3: reminders stop once the recommended\nfields are filled in." in message.body
    notification = Notification.objects.get()
    assert notification.summary == "Reminder: “Resource” has 4 open items."


# The edit page


def test_the_edit_page_recalls_the_reminder_while_items_are_open(client, resource, curator):
    configure(recommended_checks=["website", "abstract_en"])
    remind(days(14))
    client.force_login(curator)
    url = reverse("workspace:resource_edit", args=[resource.pk])

    response = client.get(url)

    assert [notice.message for notice in response.context["sections"].page_notices] == [
        f"Reminder of {days(14).date().isoformat()}: 2 recommended items are still open."
    ]

    resource.website, resource.abstract_en = "https://example.org", "An abstract."
    resource.save()
    assert client.get(url).context["sections"].page_notices == []


# The command and the preview


def call(*args):
    out, err = StringIO(), StringIO()
    call_command("notifications_due", *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_the_command_lists_and_sends(resource, other_user):
    configure(reminders_active_since=days(-1000))
    ResearchResource.objects.filter(pk=resource.pk).update(created=days(-1000))
    orphan = ResearchResource.objects.create(
        title_en="Orphan", slug="orphan", publisher=resource.publisher, organizational_unit=resource.organizational_unit
    )
    ResearchResource.objects.filter(pk=orphan.pk).update(created=days(-1000))

    out, _err = call()

    assert "Resource: reminder 1 to curator@example.org. Open: Project start, Abstract (English)" in out
    assert "Orphan: no curator to remind." in out
    assert "1 reminders due, 1 resources without curators." in out
    assert not Notification.objects.exists()  # a dry run

    out, _err = call("--send")
    assert "1 reminders queued" in out
    assert Notification.objects.filter(kind="fields_reminder").count() == 1


def test_the_command_sends_nothing_while_reminders_are_off(resource):
    _out, err = call()
    assert "Reminders are off" in err

    with pytest.raises(CommandError, match="Reminders are off"):
        call("--send")


def test_the_settings_page_previews_the_reminders(client, django_user_model, resource):
    configure(reminders_active_since=days(-1000))
    ResearchResource.objects.filter(pk=resource.pk).update(created=days(-1000))
    user = django_user_model.objects.create_user(email="steward@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(Permission.objects.get(codename="configure_notifications"))
    client.force_login(user)

    response = client.get(
        reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])
    )

    preview = response.context["preview"]
    assert (preview["due_count"], preview["without_curators_count"]) == (1, 0)
    html = response.content.decode()
    assert "1 reminder due now" in html
    assert "curator@example.org" in html
