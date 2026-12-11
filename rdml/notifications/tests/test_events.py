# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Who gets which notification, per event. The call sites are tested where they are."""

import pytest

from rdml.doimanager.models import DataCiteResource
from rdml.notifications import events
from rdml.notifications.models import Notification

pytestmark = pytest.mark.django_db


def recipients(kind):
    return sorted(Notification.objects.filter(kind=kind).values_list("recipient_email", flat=True))


@pytest.fixture
def datacite(resource):
    return DataCiteResource.objects.get(resource=resource)


@pytest.mark.parametrize("state", [DataCiteResource.State.DRAFT, ""])
def test_drafts_and_missing_dois_notify_nobody(resource, datacite, curator, steward, state):
    datacite.doi, datacite.state = "10.12345/abc", state
    events.doi_registered(resource, datacite, actor=None)

    datacite.doi, datacite.state = "", DataCiteResource.State.FINDABLE
    events.doi_registered(resource, datacite, actor=None)

    assert not Notification.objects.exists()


def test_registered_then_findable_notify_twice_each(resource, datacite, curator, steward):
    datacite.doi = "10.12345/abc"
    for state in ("registered", "registered", "findable"):
        datacite.state = state
        events.doi_registered(resource, datacite, actor=None)

    assert recipients("doi_registered") == ["curator@example.org", "curator@example.org"] + ["steward@example.org"] * 2
    assert set(Notification.objects.values_list("key", flat=True)) == {
        "10.12345/abc:findable",
        "10.12345/abc:registered",
    }
    notification = Notification.objects.get(recipient_user=curator, key="10.12345/abc:findable")
    assert notification.summary == f"The DOI 10.12345/abc of “{resource.title_en}” is now findable."
    assert notification.context["doi_url"] == "https://doi.org/10.12345/abc"


def test_inactive_curators_are_not_notified(resource, curator, other_user, steward):
    other_user.is_active = False
    other_user.save()
    resource.curators.add(other_user)

    events.curators_changed(resource, before=set(), actor=None)

    assert recipients("curator_added") == ["curator@example.org"]


def test_the_data_steward_hears_of_every_new_resource_even_their_own(resource, steward, django_user_model):
    steward_user = django_user_model.objects.create_user(email="steward@example.org")

    events.resource_created(resource, actor=steward_user)

    (notification,) = Notification.objects.all()
    assert (notification.kind, notification.recipient_user) == ("resource_created", None)
    assert notification.context["actor"] == "steward@example.org"


def test_without_a_data_steward_address_the_notification_is_kept_but_skipped(resource):
    events.resource_created(resource, actor=None)

    (notification,) = Notification.objects.all()
    assert notification.recipient_email == ""
    assert notification.context["actor"] == "Research Data Management"
    assert notification.deliveries.get().status == "skipped"
