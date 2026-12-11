# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Deleting a research resource: its DOI record decides (keep_resource_with_doi)."""

import pytest
from django.db.models import ProtectedError
from django.urls import reverse

from rdml.doimanager.models import DataCiteResource
from rdml.research.models import Resource

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]


def set_doi(resource, doi, state):
    DataCiteResource.objects.filter(resource=resource).update(doi=doi, state=state)


def delete_in_backend(admin_client, resource):
    url = reverse("admin:research_researchresource_delete", args=[resource.pk])
    return admin_client.post(url, {"post": "yes"})


@pytest.mark.parametrize(
    ("doi", "state"),
    [
        (None, ""),  # opened in the DOI manager, no DOI yet
        ("10.80000/draft-1", "draft"),
    ],
)
def test_a_resource_without_a_public_doi_can_be_deleted(admin_client, resource, doi, state):
    set_doi(resource, doi, state)

    response = delete_in_backend(admin_client, resource)

    assert response.status_code == 302
    assert not Resource.objects.filter(pk=resource.pk).exists()
    assert not DataCiteResource.objects.exists()


@pytest.mark.parametrize("state", ["registered", "findable", ""])  # "": unknown, maybe public
def test_a_resource_with_a_doi_beyond_draft_stays(admin_client, resource, state):
    set_doi(resource, "10.80000/kept-1", state)

    response = delete_in_backend(admin_client, resource)

    assert response.status_code == 200  # the delete page again, listing the protected DOI
    assert "10.80000/kept-1" in response.content.decode()
    assert Resource.objects.filter(pk=resource.pk).exists()
    assert DataCiteResource.objects.filter(resource=resource).exists()


def test_the_model_refuses_too(resource):
    set_doi(resource, "10.80000/kept-2", "findable")

    with pytest.raises(ProtectedError):
        Resource.objects.get(pk=resource.pk).delete()
