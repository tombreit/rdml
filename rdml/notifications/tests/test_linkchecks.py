# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The daily URL check (PLANS/notifications.md, §8.4)."""

import datetime

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from rdml.notifications import linkchecks, services, tasks
from rdml.notifications.models import LinkCheck, Notification, NotificationSettings

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck", "curator"),
]

T0 = datetime.datetime(2026, 3, 2, 4, 0, tzinfo=datetime.UTC)
WEBSITE = "https://civic.example.org/"


def day(number):
    return T0 + datetime.timedelta(days=number)


@pytest.fixture
def reachable(monkeypatch):
    """``reachable[url] = False``: from now on the daily check cannot reach ``url``."""
    urls = {}
    monkeypatch.setattr(linkchecks, "linkchecker", lambda url: urls.get(url, True))
    return urls


@pytest.fixture
def resource(resource, steward):
    """With a website, a curator (pytestmark) and a data steward."""
    resource.website = WEBSITE
    resource.save()
    return resource


def run(number):
    return [(row.field, row.url) for row in linkchecks.check_urls(day(number))]


def told():
    return sorted(Notification.objects.filter(kind="url_unreachable").values_list("recipient_email", "key"))


def test_two_failures_in_a_row_tell_the_curators_and_the_data_steward_once(resource, reachable):
    reachable[WEBSITE] = False

    assert run(0) == []  # once may be a short outage
    assert run(1) == [("website", WEBSITE)]
    assert run(2) == []  # still down: told already

    key = f"{resource.pk}:website:2026-03-02"
    assert told() == [("curator@example.org", key), ("steward@example.org", key)]
    check = LinkCheck.objects.get()
    assert (check.failures, check.failing_since, check.last_ok_at) == (3, day(0), None)
    assert check.is_broken


def test_a_link_that_works_again_starts_over(resource, reachable):
    reachable[WEBSITE] = False
    run(0)
    run(1)
    reachable[WEBSITE] = True
    run(2)

    check = LinkCheck.objects.get()
    assert (check.failures, check.failing_since, check.last_ok_at) == (0, None, day(2))
    assert linkchecks.unreachable(resource) == {}

    reachable[WEBSITE] = False
    run(10)
    run(11)  # a new outage: told again
    keys = [f"{resource.pk}:website:2026-03-02", f"{resource.pk}:website:2026-03-12"]
    assert told() == [(email, key) for email in ("curator@example.org", "steward@example.org") for key in keys]


def test_one_failure_between_successes_is_no_outage(resource, reachable):
    reachable[WEBSITE] = False
    run(0)
    reachable[WEBSITE] = True
    run(1)
    reachable[WEBSITE] = False
    run(2)

    assert told() == []


def test_a_changed_url_starts_over(resource, reachable):
    reachable[WEBSITE] = False
    run(0)
    resource.website = "https://new.example.org/"
    resource.save()
    reachable["https://new.example.org/"] = False

    assert run(1) == []  # the first failure of the new URL
    assert LinkCheck.objects.get().failures == 1


def test_empty_fields_are_not_checked(resource, reachable):
    run(0)
    assert list(LinkCheck.objects.values_list("field", flat=True)) == ["website"]

    resource.website = ""
    resource.preregistration = "https://osf.example.org/abc"
    resource.save()
    run(1)

    assert list(LinkCheck.objects.values_list("field", "url")) == [("preregistration", "https://osf.example.org/abc")]


def test_the_daily_task(resource, reachable, send_notifications, mailoutbox):
    reachable[WEBSITE] = False
    LinkCheck.objects.create(resource=resource, field="website", url=WEBSITE, failures=1, failing_since=day(-1))

    with send_notifications():
        tasks.check_urls.call_local()

    assert sorted(message.to[0] for message in mailoutbox) == ["curator@example.org", "steward@example.org"]


def test_the_email(resource, reachable, settings, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = ""
    reachable[WEBSITE] = False
    run(0)
    run(1)

    for notification in Notification.objects.all():
        services.deliver(notification.deliveries.get().pk)

    curator_mail, steward_mail = sorted(mailoutbox, key=lambda message: message.to)
    assert curator_mail.subject == "Unreachable link: Resource"
    assert f"  Link:      {WEBSITE}\n  Since:     2026-03-02\n" in curator_mail.body
    assert f"/workspace/resource/{resource.pk}/?open=basics\n" in curator_mail.body
    assert "/admin/research/researchresource/" in steward_mail.body
    assert (
        Notification.objects.first().summary == f"Project website of “Resource” unreachable since 2026-03-02: {WEBSITE}"
    )


# Where it shows


@pytest.fixture
def broken(resource):
    return LinkCheck.objects.create(resource=resource, field="website", url=WEBSITE, failures=2, failing_since=T0)


def test_the_edit_page_warns_on_the_field(client, curator, resource, broken):
    client.force_login(curator)

    response = client.get(reverse("workspace:resource_edit", args=[resource.pk]))

    basics = next(section for section in response.context["sections"] if section.id == "basics")
    (warning,) = [notice for notice in basics.notices if notice.level == "warning"]
    assert warning.target == "website"
    assert warning.message.startswith(
        f"Unreachable since 2026-03-02: Research Data Management could not reach {WEBSITE}"
    )


def test_my_resources_shows_unreachable_links(client, curator, resource, broken):
    client.force_login(curator)

    response = client.get(reverse("workspace:home"))

    assert response.context["rows"][0]["unreachable"] == ["Project website"]
    assert "<dt>Unreachable</dt><dd>Project website</dd>" in response.content.decode()


def test_one_failure_shows_nowhere(client, curator, resource, broken):
    LinkCheck.objects.update(failures=1)
    client.force_login(curator)

    assert client.get(reverse("workspace:home")).context["rows"][0]["unreachable"] == []


@pytest.mark.parametrize("website", ["https://new.example.org/", ""])
def test_a_changed_or_emptied_url_is_no_longer_unreachable(client, curator, resource, broken, website):
    """Until the next daily check starts over, the old URL's failures must not show."""
    resource.website = website
    resource.save()
    client.force_login(curator)

    assert linkchecks.unreachable(resource) == {}
    assert not LinkCheck.objects.broken().exists()
    assert client.get(reverse("workspace:home")).context["rows"][0]["unreachable"] == []
    response = client.get(reverse("workspace:resource_edit", args=[resource.pk]))
    basics = next(section for section in response.context["sections"] if section.id == "basics")
    assert [notice for notice in basics.notices if notice.level == "warning"] == []


def test_the_backend_filter_ignores_a_changed_url(client, resource, broken, django_user_model):
    resource.website = "https://new.example.org/"
    resource.save()
    superuser = django_user_model.objects.create_superuser(email="root@example.org", password="secret")
    client.force_login(superuser)

    response = client.get(reverse("admin:research_researchresource_changelist") + "?unreachable_url=yes")

    assert list(response.context["cl"].result_list) == []


def test_the_backend_filters_resources_with_unreachable_links(
    client, resource, broken, publisher, organizational_unit, django_user_model
):
    from rdml.research.models import ResearchResource

    ResearchResource.objects.create(
        title_en="Fine", slug="fine", publisher=publisher, organizational_unit=organizational_unit
    )
    superuser = django_user_model.objects.create_superuser(email="root@example.org", password="secret")
    client.force_login(superuser)

    response = client.get(reverse("admin:research_researchresource_changelist") + "?unreachable_url=yes")

    assert [row.slug for row in response.context["cl"].result_list] == ["resource"]


def test_the_settings_page_lists_unreachable_links(client, resource, broken, django_user_model):
    user = django_user_model.objects.create_user(email="steward@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(Permission.objects.get(codename="configure_notifications"))
    client.force_login(user)

    response = client.get(
        reverse("admin:notifications_notificationsettings_change", args=[NotificationSettings.load().pk])
    )

    assert response.context["preview"]["unreachable_count"] == 1
    assert WEBSITE in response.content.decode()
