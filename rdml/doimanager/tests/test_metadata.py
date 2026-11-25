# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime
import json

import pytest
from django.urls import reverse
from django.utils import timezone

from rdml.doimanager.datacite.rest_client import DataCiteRESTClient
from rdml.doimanager.metadata import (
    DATACITE_SOURCE_FIELDS,
    Issue,
    MetadataError,
    build_datacite_attributes,
    check_metadata,
    expected_publication_year,
    get_rdml_metadata,
    preflight,
    resolve_publication_year,
)
from rdml.doimanager.models import DataCiteResource
from rdml.organization.models import Organization, Person
from rdml.research.models import ContributorPerson, CreatorPerson

MPI_CSL_ROR = "https://ror.org/04a8rd767"
MPI_CSL = "Max Planck Institute for the Study of Crime, Security and Law"
TODAY = datetime.date(2026, 11, 24)


def _build(resource):
    return build_datacite_attributes(resource, publication_year=2026)


@pytest.mark.django_db
def test_publisher_carries_the_ror_id(registrable_resource):
    assert _build(registrable_resource)["publisher"] == {
        "name": MPI_CSL,
        "publisherIdentifier": MPI_CSL_ROR,
        "publisherIdentifierScheme": "ROR",
        "schemeUri": "https://ror.org/",
    }


@pytest.mark.django_db
def test_creator_affiliation_carries_the_ror_id(registrable_resource):
    (creator,) = _build(registrable_resource)["creators"]

    assert creator["affiliation"] == [
        {
            "name": MPI_CSL,
            "affiliationIdentifier": MPI_CSL_ROR,
            "affiliationIdentifierScheme": "ROR",
            "schemeUri": "https://ror.org/",
        }
    ]
    assert creator["nameIdentifiers"][0]["nameIdentifier"] == "https://orcid.org/0000-0002-1825-0097"


@pytest.mark.django_db
def test_creators_are_typed_persons_with_all_identifiers(registrable_resource):
    (creator,) = _build(registrable_resource)["creators"]

    assert creator["nameType"] == "Personal"
    assert [identifier["nameIdentifierScheme"] for identifier in creator["nameIdentifiers"]] == [
        "ORCID",
        "PuRe CoNE ID",
        "GND",
    ]
    assert creator["nameIdentifiers"][2] == {
        "schemeUri": "https://d-nb.info/gnd/",
        "nameIdentifier": "https://d-nb.info/gnd/13015461X",
        "nameIdentifierScheme": "GND",
    }


@pytest.mark.django_db
def test_german_title_is_the_translated_title(registrable_resource):
    assert _build(registrable_resource)["titles"] == [
        {"lang": "en", "title": "Crime in Context"},
        {"lang": "de", "title": "Kriminalität im Kontext", "titleType": "TranslatedTitle"},
    ]


@pytest.mark.django_db
def test_contributors_carry_their_type_and_affiliation(registrable_resource, mpi_csl):
    assert _build(registrable_resource)["contributors"] == []

    person = Person.objects.create(first_name="Cy", last_name="Curator", name_slug="curator-cy", organization=mpi_csl)
    ContributorPerson.objects.create(
        person=person, resource=registrable_resource, datacite_contributor_type="DataCurator"
    )

    (contributor,) = _build(registrable_resource)["contributors"]

    assert contributor["name"] == "Curator, Cy"
    assert contributor["nameType"] == "Personal"
    assert contributor["contributorType"] == "DataCurator"
    assert contributor["affiliation"][0]["affiliationIdentifier"] == MPI_CSL_ROR


@pytest.mark.django_db
def test_affiliation_falls_back_to_the_persons_organization(registrable_resource):
    """CreatorPerson.person_organization is optional; then the person's organization counts."""
    leiden = Organization.objects.create(name="Leiden University", slug="leiden", ror_id="https://ror.org/027bh9e22")
    person = Person.objects.create(first_name="Bo", last_name="Second", name_slug="second-bo", organization=leiden)
    CreatorPerson.objects.create(person=person, resource=registrable_resource)

    creators = {creator["name"]: creator for creator in _build(registrable_resource)["creators"]}

    assert creators["Second, Bo"]["affiliation"][0]["affiliationIdentifier"] == "https://ror.org/027bh9e22"


@pytest.mark.django_db
def test_organizations_without_ror_id_are_sent_by_name_only(registrable_resource, mpi_csl):
    mpi_csl.ror_id = ""
    mpi_csl.save()

    attributes = _build(registrable_resource)
    errors, warnings = preflight(attributes)

    assert attributes["publisher"] == {"name": MPI_CSL}
    assert attributes["creators"][0]["affiliation"] == [{"name": MPI_CSL}]
    assert errors == []
    assert f"Publisher '{MPI_CSL}' has no ROR ID." in warnings
    assert "Creator 'Example, Ada' has no affiliation with a ROR ID." in warnings


@pytest.mark.django_db
def test_no_identifier_or_state_attributes(registrable_resource):
    """DOI, prefix and state events are the REST client's business."""
    attributes = _build(registrable_resource)

    assert {"doi", "prefix", "event"}.isdisjoint(attributes)
    assert attributes["url"] == "https://example.com" + reverse(
        "doiresolver:landing-page", args=[registrable_resource.pk]
    )
    assert attributes["publicationYear"] == 2026


@pytest.mark.django_db
def test_internal_fields_are_never_sent(registrable_resource):
    """DataCite metadata is public, even for registered (hidden) DOIs."""
    for field in ("data_protection_concept", "sensitive_information", "ethical_approval", "archiving_access_remarks"):
        setattr(registrable_resource, field, f"INTERNAL {field}")
    registrable_resource.save()

    assert "INTERNAL" not in json.dumps(_build(registrable_resource))


@pytest.mark.django_db
def test_incomplete_resource_is_rejected(registrable_resource):
    registrable_resource.creatorperson_set.all().delete()
    registrable_resource.publisher = None
    registrable_resource.save()

    with pytest.raises(MetadataError, match="Creators, Publisher"):
        get_rdml_metadata(registrable_resource, publication_year=2026)


def test_preflight_names_every_missing_attribute():
    errors, warnings = preflight({})

    (error,) = errors
    assert error == (
        "Missing required metadata attributes: Creators, Title (English), Publisher, Publication year, "
        "Language, Datacite ResourceTypeGeneral, Datacite ResourceType."
    )
    assert warnings == []


@pytest.mark.django_db
def test_check_metadata_names_the_attribute_of_each_issue(registrable_resource, mpi_csl):
    mpi_csl.ror_id = ""
    mpi_csl.save()
    attributes = _build(registrable_resource)
    attributes["types"]["resourceType"] = ""

    assert check_metadata(attributes) == [
        Issue("error", "types.resourceType", "Datacite ResourceType"),
        Issue("warning", "publisher", f"Publisher '{MPI_CSL}' has no ROR ID."),
        Issue("warning", "creators", "Creator 'Example, Ada' has no affiliation with a ROR ID."),
    ]


@pytest.mark.django_db
def test_datacite_source_fields_are_the_fields_the_builder_reads(sentinel_resource):
    """Drift test: the workspace marks DATACITE_SOURCE_FIELDS "DOI", so the list must be true.

    Every field of the resource and its rows holds a sentinel; exactly the
    listed fields may reach the payload.
    """
    resource, needles = sentinel_resource
    payload = json.dumps(build_datacite_attributes(resource, publication_year=expected_publication_year(resource)))

    assert {path for path, needle in needles.items() if needle in payload} == set(DATACITE_SOURCE_FIELDS)


# publicationYear


@pytest.fixture
def datacite_resource(registrable_resource):
    return DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")


@pytest.mark.django_db
@pytest.mark.parametrize("state", ["registered", "findable"])
def test_public_doi_keeps_the_year_datacite_has(datacite_resource, state):
    """Existing DOIs keep their published citation (they were sent the project start year)."""
    year = resolve_publication_year(datacite_resource, {"state": state, "publicationYear": 2020}, today=TODAY)

    assert year == 2020
    assert datacite_resource.publication_year == 2020


@pytest.mark.django_db
def test_stored_year_wins_once_public(datacite_resource):
    datacite_resource.publication_year = 2024

    assert resolve_publication_year(datacite_resource, {"state": "findable", "publicationYear": 2020}) == 2024


@pytest.mark.django_db
@pytest.mark.parametrize("remote_attributes", [None, {"state": "draft", "publicationYear": 2020}])
def test_new_and_draft_dois_get_the_current_year(datacite_resource, remote_attributes):
    assert resolve_publication_year(datacite_resource, remote_attributes, today=TODAY) == 2026
    assert datacite_resource.publication_year is None


@pytest.mark.django_db
def test_embargoed_resources_get_the_embargo_end_year(datacite_resource):
    datacite_resource.resource.archiving_access_embargo_until = datetime.date(2028, 3, 1)

    assert resolve_publication_year(datacite_resource, None, today=TODAY) == 2028


@pytest.mark.django_db
def test_registering_a_draft_freezes_its_year(client, datacite_resource, fake_datacite, django_user_model, monkeypatch):
    from django.contrib.auth.models import Permission

    user = django_user_model.objects.create_user(email="curator@example.org", password="secret")
    user.user_permissions.add(Permission.objects.get(codename="register_or_update_dois"))
    client.force_login(user)
    datacite_resource.resource.is_public = True  # required to register a DOI
    datacite_resource.resource.save()
    fake_datacite.queue(200, {"data": {"attributes": {"state": "draft", "publicationYear": 2020}}})
    sent = []
    monkeypatch.setattr(
        DataCiteRESTClient,
        "change_doi_state",
        lambda self, doi, state, metadata, **kwargs: sent.append(metadata) or {},
    )

    response = client.post(
        reverse("doimanager:datacite_transition", args=[datacite_resource.resource.id, "registered"])
    )

    assert response.status_code == 302
    this_year = timezone.localdate().year
    assert sent[0]["publicationYear"] == this_year
    datacite_resource.refresh_from_db()
    assert datacite_resource.publication_year == this_year
