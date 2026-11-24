# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The stored DOI state: shown on landing pages without asking DataCite, synced nightly."""

import pytest
from django.urls import reverse

from rdml.doimanager import services
from rdml.doimanager.models import DataCiteResource
from rdml.research.models import Resource

State = DataCiteResource.State


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def _record(state):
    return {"data": {"attributes": {"state": state}}}


def _doi(doi, state=""):
    return DataCiteResource.objects.create(resource=Resource.objects.create(language="en"), doi=doi, state=state)


@pytest.mark.django_db
def test_landing_page_shows_the_stored_state_without_asking_datacite(client, fake_datacite, registrable_resource):
    registrable_resource.is_public = True
    registrable_resource.save()
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc", state=State.FINDABLE)

    response = client.get(reverse("doiresolver:landing-page", args=[registrable_resource.pk]))

    assert response.status_code == 200
    assert b"Findable" in response.content
    assert fake_datacite.calls == []


@pytest.mark.django_db
def test_record_state_saves_only_changes():
    datacite_resource = _doi("10.12345/abc")

    assert datacite_resource.record_state("findable") is True
    updated = DataCiteResource.objects.get(pk=datacite_resource.pk).updated
    assert datacite_resource.record_state("findable") is False
    assert datacite_resource.record_state("unset") is False  # no DataCite state
    stored = DataCiteResource.objects.get(pk=datacite_resource.pk)
    assert stored.state == State.FINDABLE
    assert stored.updated == updated


@pytest.mark.django_db
def test_sync_stores_states_and_continues_after_failures(fake_datacite):
    failing = _doi("10.12345/a", State.DRAFT)
    published = _doi("10.12345/b", State.REGISTERED)
    unknown = _doi("10.12345/c", State.DRAFT)
    _doi("10.57801/prod", State.FINDABLE)  # another prefix
    fake_datacite.queue(503, text="Service Unavailable")
    fake_datacite.queue(200, _record("findable"))
    fake_datacite.queue(404, {"errors": [{"status": "404", "title": "Not found"}]})

    assert services.sync_states() == (2, 1, 1)

    assert [call["url"].rsplit("/", 1)[-1] for call in fake_datacite.calls] == ["a", "b", "c"]
    states = dict(DataCiteResource.objects.values_list("pk", "state"))
    assert states[failing.pk] == State.DRAFT
    assert states[published.pk] == State.FINDABLE
    assert states[unknown.pk] == State.DRAFT  # unknown to DataCite: kept


@pytest.mark.django_db
def test_sync_stops_on_rejected_credentials(fake_datacite):
    _doi("10.12345/a")
    _doi("10.12345/b")
    fake_datacite.queue(401, {"errors": [{"status": "401", "title": "Bad credentials"}]})

    assert services.sync_states() == (0, 0, 1)
    assert len(fake_datacite.calls) == 1


@pytest.mark.django_db
def test_sync_without_configuration_does_nothing():
    _doi("10.12345/a")

    assert services.sync_states() == (0, 0, 0)
