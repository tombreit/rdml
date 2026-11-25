# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Builds the DataCite metadata (REST API JSON attributes) for a research resource.

Follows the DataCite Metadata Schema 4.7:
https://datacite-metadata-schema.readthedocs.io/en/4.7/

DataCite metadata is public (CC0), even for registered/hidden DOIs. Never add
internal fields such as data protection or sensitive-variable notes.
"""

from dataclasses import dataclass

from django.contrib.sites.models import Site
from django.urls import reverse
from django.utils import timezone

ROR = {"scheme": "ROR", "schemeUri": "https://ror.org/"}

# DOI states in which a DOI and its metadata are public and citable.
PUBLIC_STATES = ("registered", "findable")

# The model fields build_datacite_attributes() reads, the publication year
# (expected_publication_year()) included; "<relation>.<field>" for the rows of
# creators and contributors. The workspace marks these fields "DOI"; a drift
# test (tests/test_metadata.py) keeps this list in step with the builder.
DATACITE_SOURCE_FIELDS = (
    "title_en",
    "title_de",
    "abstract_en",
    "abstract_de",
    "publisher",
    "language",
    "datacite_resource_type_general",
    "datacite_resource_type",
    "archiving_access_embargo_until",
    "creators.person",
    "creators.person_organization",
    "contributors.person",
    "contributors.person_organization",
    "contributors.datacite_contributor_type",
)


class MetadataError(ValueError):
    """The resource lacks metadata DataCite requires."""


def landing_page_url(resource):
    current_site = Site.objects.get_current()
    return f"https://{current_site.domain}{reverse('doiresolver:landing-page', args=[resource.pk])}"


def get_publisher(organization):
    """Publisher (property 4) with its ROR ID as publisherIdentifier."""
    publisher = {"name": organization.name}
    if organization.ror_id:
        publisher.update(
            {
                "publisherIdentifier": organization.ror_id,
                "publisherIdentifierScheme": ROR["scheme"],
                "schemeUri": ROR["schemeUri"],
            }
        )
    return publisher


def get_affiliation(organization):
    """Affiliation (property 2.5) with its ROR ID as affiliationIdentifier."""
    affiliation = {"name": organization.name}
    if organization.ror_id:
        affiliation.update(
            {
                "affiliationIdentifier": organization.ror_id,
                "affiliationIdentifierScheme": ROR["scheme"],
                "schemeUri": ROR["schemeUri"],
            }
        )
    return affiliation


def get_name_identifiers(person):
    name_identifiers = []
    if person.orcid_id:
        name_identifiers.append(
            {
                "schemeUri": "https://orcid.org",
                "nameIdentifier": person.orcid_id,
                "nameIdentifierScheme": "ORCID",
            }
        )
    if person.cone_id:
        name_identifiers.append(
            {
                "schemeUri": "https://pure.mpdl.mpg.de",
                "nameIdentifier": f"https://pure.mpg.de/cone/persons/resource/{person.cone_id}",
                "nameIdentifierScheme": "PuRe CoNE ID",
            }
        )
    if person.gnd_id:
        name_identifiers.append(
            {
                "schemeUri": "https://d-nb.info/gnd/",
                "nameIdentifier": f"https://d-nb.info/gnd/{person.gnd_id}",
                "nameIdentifierScheme": "GND",
            }
        )
    return name_identifiers


def get_person(person, organization=None):
    """A creator or contributor entry for a person, affiliated with ``organization``."""
    data = {
        "name": person.get_full_name,
        "nameType": "Personal",
        "givenName": person.first_name,
        "familyName": person.last_name,
    }
    name_identifiers = get_name_identifiers(person)
    if name_identifiers:
        data["nameIdentifiers"] = name_identifiers
    if organization:
        data["affiliation"] = [get_affiliation(organization)]
    return data


def get_creators(resource):
    """Creators (property 2), in citation order.

    The affiliation is the organization the person contributed for
    (``CreatorPerson.person_organization``), else their current organization.
    """
    creators = resource.creatorperson_set.select_related("person__organization", "person_organization")
    return [
        get_person(creator.person, creator.person_organization or creator.person.organization) for creator in creators
    ]


def get_contributors(resource):
    """Contributors (property 7) with their DataCite contributorType."""
    contributors = resource.contributorperson_set.select_related("person__organization", "person_organization")
    return [
        {
            **get_person(contributor.person, contributor.person_organization or contributor.person.organization),
            "contributorType": contributor.datacite_contributor_type,
        }
        for contributor in contributors
    ]


def expected_publication_year(resource, today=None):
    """The year a not yet public DOI will be made public (DataCite property 5).

    The end of an embargo if it lies in the future, else the current year.
    """
    today = today or timezone.localdate()
    embargo_until = resource.archiving_access_embargo_until
    if embargo_until and embargo_until > today:
        return embargo_until.year
    return today.year


def resolve_publication_year(datacite_resource, remote_attributes=None, today=None):
    """The publicationYear to send for a DOI.

    Once a DOI is registered or findable, its year is frozen: the stored
    year wins, else the one DataCite has. DOIs registered before RDML stored
    the year (it then sent the project start year) keep their published
    citation that way. Drafts and new DOIs get :py:func:`expected_publication_year`.

    Freezing sets ``datacite_resource.publication_year``; the caller saves it.

    :param remote_attributes: The DOI's attributes from DataCite, if any.
    """
    remote_attributes = remote_attributes or {}
    if remote_attributes.get("state") in PUBLIC_STATES:
        if datacite_resource.publication_year is None:
            remote_year = remote_attributes.get("publicationYear")
            datacite_resource.publication_year = (
                int(remote_year) if remote_year else expected_publication_year(datacite_resource.resource, today)
            )
        return datacite_resource.publication_year
    return expected_publication_year(datacite_resource.resource, today)


def build_datacite_attributes(resource, *, publication_year):
    """The DataCite JSON attributes for ``resource``, without DOI, prefix and event.

    Run :py:func:`preflight` on the result before sending it.
    """
    attributes = {
        "url": landing_page_url(resource),
        "language": resource.language,
        "publicationYear": publication_year,
        "creators": get_creators(resource),
        # Always sent, also empty: DataCite replaces lists as a whole, so
        # contributors removed in RDML disappear at DataCite as well.
        "contributors": get_contributors(resource),
        "types": {
            "resourceType": resource.datacite_resource_type,
            "resourceTypeGeneral": resource.datacite_resource_type_general,
        },
        "titles": [],
        "descriptions": [],
    }

    if resource.publisher:
        attributes["publisher"] = get_publisher(resource.publisher)

    if resource.title_en:
        attributes["titles"].append({"lang": "en", "title": resource.title_en})
    if resource.title_de:
        # title_en is the main title, the German one its translation.
        attributes["titles"].append({"lang": "de", "title": resource.title_de, "titleType": "TranslatedTitle"})

    if resource.abstract_en:
        attributes["descriptions"].append(
            {"lang": "en", "description": resource.abstract_en, "descriptionType": "Abstract"}
        )
    if resource.abstract_de:
        attributes["descriptions"].append(
            {"lang": "de", "description": resource.abstract_de, "descriptionType": "Abstract"}
        )

    return attributes


@dataclass(frozen=True)
class Issue:
    """A problem :py:func:`check_metadata` found in the DataCite attributes.

    :param level: ``"error"``: DataCite would reject the record or RDML
        requires the value; ``message`` names the missing attribute.
        ``"warning"``: a missing identifier.
    :param attribute: The attribute concerned, e.g. ``"creators"`` or
        ``"types.resourceType"``.
    """

    level: str
    attribute: str
    message: str


def check_metadata(attributes):
    """Check ``attributes`` before sending them to DataCite.

    :return: A list of :py:class:`Issue`, errors first.
    """
    issues = []

    def missing(attribute, name):
        issues.append(Issue("error", attribute, name))

    if not attributes.get("creators"):
        missing("creators", "Creators")
    if not any(title.get("lang") == "en" for title in attributes.get("titles", [])):
        missing("titles", "Title (English)")
    if not attributes.get("publisher"):
        missing("publisher", "Publisher")
    if not attributes.get("publicationYear"):
        missing("publicationYear", "Publication year")
    if not attributes.get("language"):
        missing("language", "Language")
    types = attributes.get("types", {})
    if not types.get("resourceTypeGeneral"):
        missing("types.resourceTypeGeneral", "Datacite ResourceTypeGeneral")
    if not types.get("resourceType"):
        missing("types.resourceType", "Datacite ResourceType")

    publisher = attributes.get("publisher")
    if publisher and "publisherIdentifier" not in publisher:
        issues.append(Issue("warning", "publisher", f"Publisher '{publisher['name']}' has no ROR ID."))
    for creator in attributes.get("creators", []):
        affiliations = creator.get("affiliation", [])
        if not affiliations:
            issues.append(Issue("warning", "creators", f"Creator '{creator['name']}' has no affiliation."))
        elif not any("affiliationIdentifier" in affiliation for affiliation in affiliations):
            issues.append(
                Issue("warning", "creators", f"Creator '{creator['name']}' has no affiliation with a ROR ID.")
            )

    return issues


def preflight(attributes):
    """Check ``attributes`` before sending them to DataCite.

    :return: ``(errors, warnings)`` as messages, see :py:func:`check_metadata`.
    """
    issues = check_metadata(attributes)
    missing = [issue.message for issue in issues if issue.level == "error"]
    errors = [f"Missing required metadata attributes: {', '.join(missing)}."] if missing else []
    warnings = [issue.message for issue in issues if issue.level == "warning"]
    return errors, warnings


def get_rdml_metadata(resource, *, publication_year):
    """Build and check the DataCite attributes; raise :py:exc:`MetadataError` if incomplete."""
    attributes = build_datacite_attributes(resource, publication_year=publication_year)
    errors, _warnings = preflight(attributes)
    if errors:
        raise MetadataError(" ".join(errors))
    return attributes
