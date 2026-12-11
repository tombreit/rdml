# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""P5: published, embargo ending, resources without curators (doi_metadata_outdated dropped: D19)."""

import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from rdml.notifications import jobs, services, tasks
from rdml.notifications.models import Notification
from rdml.research.models import ResearchResource

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]

TODAY = datetime.date(2026, 12, 11)
NOW = datetime.datetime(2026, 12, 11, 6, 0, tzinfo=datetime.UTC)


def notified(kind):
    return sorted(Notification.objects.filter(kind=kind).values_list("recipient_email", flat=True))


# Published (Django admin)


def admin_post_data(response, **changes):
    """The admin change form as it is, plus ``changes``; inlines unchanged."""
    form = response.context["adminform"].form
    data = {}
    for name in form.fields:
        value = form[name].value()
        if value is None or value is False:
            continue
        data[name] = [str(item) for item in value] if isinstance(value, list) else str(value)
    for inline in response.context["inline_admin_formsets"]:
        management = inline.formset.management_form
        for name in ("TOTAL_FORMS", "INITIAL_FORMS"):
            data[f"{inline.formset.prefix}-{name}"] = str(management[name].value())
    data.update(changes)
    data["_save"] = "Save"
    return data


@pytest.fixture
def admin_client(client, django_user_model):
    root = django_user_model.objects.create_superuser(email="root@example.org", password="secret")
    client.force_login(root)
    return client


def test_publishing_tells_the_curators(admin_client, resource, curator, steward):
    url = reverse("admin:research_researchresource_change", args=[resource.pk])

    response = admin_client.post(url, admin_post_data(admin_client.get(url), is_public="on"))

    assert response.status_code == 302, response.context and response.context["adminform"].form.errors
    assert notified("resource_published") == ["curator@example.org"]
    assert Notification.objects.get(kind="resource_published").summary == "“Resource” is now public."

    admin_client.post(url, admin_post_data(admin_client.get(url)))  # saved again, still public
    assert notified("resource_published") == ["curator@example.org"]


# Embargo ending


@pytest.mark.parametrize(
    ("until", "told"),
    [(TODAY + datetime.timedelta(days=30), True), (TODAY, True), (TODAY + datetime.timedelta(days=31), False)],
)
def test_embargoes_ending_within_30_days(resource, curator, steward, until, told):
    resource.archiving_access_embargo_until = until
    resource.save()

    jobs.send_embargo_notices(NOW)
    jobs.send_embargo_notices(NOW + datetime.timedelta(hours=12))  # once per embargo date

    assert notified("embargo_ending") == (["curator@example.org", "steward@example.org"] if told else [])


def test_a_new_embargo_date_is_told_again(resource, curator, steward):
    resource.archiving_access_embargo_until = TODAY + datetime.timedelta(days=10)
    resource.save()
    jobs.send_embargo_notices(NOW)
    resource.archiving_access_embargo_until = TODAY + datetime.timedelta(days=20)
    resource.save()

    jobs.send_embargo_notices(NOW)

    assert len(notified("embargo_ending")) == 4


def test_the_embargo_email(resource, curator, steward, settings, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = ""
    resource.archiving_access_embargo_until = TODAY + datetime.timedelta(days=1)
    resource.save()
    jobs.send_embargo_notices(NOW)

    services.deliver(Notification.objects.get(recipient_user=curator).deliveries.get().pk)

    (message,) = mailoutbox
    assert message.subject == "Embargo ends on 2026-12-12: Resource"
    assert "  Embargo until:  2026-12-12 (in 1 day)\n" in message.body
    assert f"/workspace/resource/{resource.pk}/?open=access\n" in message.body


# Resources without curators


def test_the_weekly_list_of_resources_without_curators(
    resource, publisher, organizational_unit, steward, other_user, settings, mailoutbox
):
    settings.EMAIL_SUBJECT_PREFIX = ""
    orphan = ResearchResource.objects.create(
        title_en="Orphan", slug="orphan", publisher=publisher, organizational_unit=organizational_unit
    )
    other_user.is_active = False
    other_user.save()
    orphan.curators.add(other_user)  # inactive: counts as none

    (notification,) = jobs.send_no_curators(NOW)
    assert jobs.send_no_curators(NOW + datetime.timedelta(days=2)) == []  # the same week

    assert notification.key == "no_curators:2026-W50"
    assert notification.summary == "Research resources without a curator: 2."
    services.deliver(notification.deliveries.get().pk)
    (message,) = mailoutbox
    assert message.subject == "Research resources without a curator: 2"
    assert message.body.startswith("Hello,\n\n2 research resources have no active curator.")
    assert f"- Orphan\n  https://example.com/admin/research/researchresource/{orphan.pk}/change/\n" in message.body


def test_no_list_while_every_resource_has_a_curator(resource, curator, steward):
    assert jobs.send_no_curators(NOW) == []


def test_the_scheduled_tasks(resource, steward, send_notifications, mailoutbox):
    resource.archiving_access_embargo_until = timezone.localdate() + datetime.timedelta(days=3)
    resource.save()

    with send_notifications():
        tasks.send_embargo_notices.call_local()
        tasks.send_no_curators.call_local()

    assert sorted(message.extra_headers["X-RDML-Notification"] for message in mailoutbox) == [
        "embargo_ending",
        "no_curators",
    ]
