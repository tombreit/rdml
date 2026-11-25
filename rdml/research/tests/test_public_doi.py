# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""A registered or findable DOI resolves to the landing page: its resource must stay public."""

import datetime

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import model_to_dict

from rdml.doimanager.models import DataCiteResource
from rdml.organization.models import Organization, OrganizationalUnit
from rdml.research.models import ResearchResource, Resource

State = DataCiteResource.State


def _resource(is_public=False, doi_state=None, **fields):
    resource = Resource.objects.create(language="en", is_public=is_public, **fields)
    if doi_state is not None:
        DataCiteResource.objects.create(resource=resource, doi="10.12345/abc", state=doi_state)
        resource.refresh_from_db()
    return resource


def _errors(resource):
    with pytest.raises(ValidationError) as excinfo:
        resource.clean()
    return excinfo.value.message_dict


@pytest.mark.django_db
@pytest.mark.parametrize("doi_state", [State.REGISTERED, State.FINDABLE])
def test_a_resolvable_doi_keeps_the_resource_public(doi_state):
    resource = _resource(is_public=False, doi_state=doi_state)

    errors = _errors(resource)

    assert list(errors) == ["is_public"]
    assert f"The DOI 10.12345/abc is {doi_state}" in errors["is_public"][0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("is_public", "doi_state"),
    [
        (False, None),  # no DOI
        (False, ""),  # DOI state unknown
        (False, State.DRAFT),
        (True, State.FINDABLE),
    ],
)
def test_other_combinations_are_allowed(is_public, doi_state):
    _resource(is_public=is_public, doi_state=doi_state).clean()


@pytest.mark.django_db
def test_date_errors_are_reported_alongside():
    resource = _resource(
        is_public=False,
        doi_state=State.FINDABLE,
        date_start=datetime.date(2021, 1, 1),
        date_completed=datetime.date(2020, 1, 1),
    )

    assert set(_errors(resource)) == {"is_public", "date_start", "date_completed"}


@pytest.mark.django_db
def test_the_admin_form_shows_the_error(rf, admin_user):
    resource = _resource(
        is_public=True,
        doi_state=State.FINDABLE,
        title_en="T",
        slug="t",
        publisher=Organization.objects.create(name="Publisher", slug="publisher"),
        organizational_unit=OrganizationalUnit.objects.create(name="Unit", slug="unit"),
    )
    resource = ResearchResource.objects.get(pk=resource.pk)
    request = rf.post("/")
    request.user = admin_user
    Form = admin.site._registry[ResearchResource].get_form(request, resource)
    data = {key: value for key, value in model_to_dict(resource).items() if key in Form.base_fields}
    data["is_public"] = False

    form = Form(data=data, instance=resource)

    assert not form.is_valid()
    assert list(form.errors) == ["is_public"]
    assert "must stay public" in form.errors["is_public"][0]
