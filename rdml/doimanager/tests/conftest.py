# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime
import json

import pytest

from rdml.doimanager.datacite.request import DataCiteRequest
from rdml.doimanager.models import DataCiteConfiguration
from rdml.organization.models import Organization, OrganizationalUnit, Person
from rdml.research.models import CreatorPerson, Resource

MPI_CSL_ROR = "https://ror.org/04a8rd767"


class FakeResponse:
    def __init__(self, status_code, payload=None, text=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text is not None else json.dumps(payload)

    def json(self):
        if self._payload is None:
            raise ValueError("No JSON body")
        return self._payload


class FakeDataCite:
    """Stands in for the HTTP transport; records calls, replays queued responses."""

    def __init__(self):
        self.calls = []
        self.responses = []

    def queue(self, status_code, payload=None, text=None):
        self.responses.append(FakeResponse(status_code, payload, text))

    def request(self, url, method="GET", body=None, params=None, headers=None):
        self.calls.append(
            {
                "url": url,
                "method": method,
                "body": json.loads(body) if body else None,
                "params": params,
            }
        )
        return self.responses.pop(0)


@pytest.fixture
def make_response():
    return FakeResponse


@pytest.fixture
def datacite_configuration(db):
    return DataCiteConfiguration.objects.create(
        is_active=True,
        datacite_instance=DataCiteConfiguration.DataCiteInstance.TEST,
        doi_prefix="10.12345",
        repo_id="ABCD.EFGHIJ",
        backend_password="secret",
    )


@pytest.fixture
def fake_datacite(monkeypatch, datacite_configuration):
    fake = FakeDataCite()
    monkeypatch.setattr(DataCiteRequest, "request", lambda self, url, **kwargs: fake.request(url, **kwargs))
    return fake


@pytest.fixture
def mpi_csl(db):
    return Organization.objects.create(
        name="Max Planck Institute for the Study of Crime, Security and Law",
        abbr="MPI-CSL",
        slug="mpi-csl",
        ror_id=MPI_CSL_ROR,
    )


@pytest.fixture
def registrable_resource(db, mpi_csl):
    """A resource with every field the DataCite payload requires."""
    resource = Resource.objects.create(
        title_en="Crime in Context",
        title_de="Kriminalität im Kontext",
        abstract_en="An abstract.",
        slug="crime-in-context",
        language="en",
        date_start=datetime.date(2020, 1, 1),
        publisher=mpi_csl,
        organizational_unit=OrganizationalUnit.objects.create(name="Department of Criminology", slug="criminology"),
        datacite_resource_type="Survey data",
    )
    person = Person.objects.create(
        first_name="Ada",
        last_name="Example",
        name_slug="example-ada",
        organization=mpi_csl,
        orcid_id="https://orcid.org/0000-0002-1825-0097",
        cone_id="persons123456",
        gnd_id="13015461X",
    )
    CreatorPerson.objects.create(person=person, resource=resource, person_organization=mpi_csl)
    return resource
