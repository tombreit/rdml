# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.urls import reverse

from rdml.classification.models import CVGeographicArea

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost")]


def lookup_url(resource, name="cv_geographic_areas"):
    return reverse("workspace:resource_lookup", args=[resource.pk, name])


@pytest.fixture
def areas(db):
    return [CVGeographicArea.objects.create(country_code="DE", country_name=f"Germany {n:02}") for n in range(25)]


def test_lookup_returns_pages_of_id_and_text(client, curator, resource, areas):
    client.force_login(curator)

    first = client.get(lookup_url(resource), {"q": "germany"}).json()
    second = client.get(lookup_url(resource), {"q": "germany", "page": 2}).json()

    assert len(first["results"]) == 20
    assert first["more"] is True
    assert set(first["results"][0]) == {"id", "text"}
    assert len(second["results"]) == 5
    assert second["more"] is False


@pytest.mark.parametrize("name", ["person", "child_resource", "curators", "publisher", "bogus"])
def test_only_whitelisted_lookups_exist(client, curator, resource, name):
    client.force_login(curator)

    assert client.get(lookup_url(resource, name)).status_code == 404


def test_lookup_is_get_only(client, curator, resource):
    client.force_login(curator)

    assert client.post(lookup_url(resource)).status_code == 405


def test_lookup_access(client, other_user, resource, areas):
    assert client.get(lookup_url(resource)).status_code == 302
    client.force_login(other_user)
    assert client.get(lookup_url(resource)).status_code == 404
