# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The research resource in the workspace: sections, texts, notices, markers."""

from collections import defaultdict

from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.text import format_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from rdml.doimanager.metadata import (
    DATACITE_SOURCE_FIELDS,
    build_datacite_attributes,
    check_metadata,
    expected_publication_year,
)
from rdml.ui.sections import OPEN, WARNING, InlineSection, Marker, Notice, ReadOnlyField, Section


def logged_in_only(intro):
    """The intro of a section whose fields all stay off the public page."""
    sentence = _("Visible to colleagues who are logged in to Research Data Management, not on the public page.")
    return mark_safe(format_lazy("{}<p>{}</p>", intro, sentence))


RESOURCE_SECTIONS = (
    Section(
        "basics",
        _("Basics"),
        fields=(
            "title_en",
            "title_de",
            ("date_start", "date_completed"),
            "publisher",
            "organizational_unit",
            "language",
            "website",
        ),
        intro=mark_safe(
            _(
                "<p>What the study is called, when it ran and who publishes it. The English title, the years, "
                "the organization and the website appear on the public landing page once the resource is "
                "published; fields sent to DataCite with a DOI are marked <em>DOI</em>.</p>"
            )
        ),
        recommended=("date_start",),
    ),
    InlineSection(
        "creators",
        _("Creators"),
        fields=(
            "person",
            ("person_organization", "contribution_position"),
            ("contribution_start_date", "contribution_end_date"),
        ),
        intro=mark_safe(
            _(
                "<p>The people who created the data. A citation lists them by position, then by name. "
                "A DOI needs at least one creator. "
                "The public landing page lists each creator with name, <strong>email address</strong> and "
                "identifiers (ORCID, GND) from the person record.</p>"
                "<p>Person missing, or their details wrong? Ask the Research Data Management administrators.</p>"
            )
        ),
        row_title="person",
        new_row_title=_("New creator"),
        add_label=_("Add creator"),
    ),
    Section(
        "description",
        _("Description"),
        fields=("abstract_en", "abstract_de", "cv_subject_areas", "keywords"),
        intro=mark_safe(
            _(
                "<p>What the study is about. The English abstract and the keywords appear on the public "
                "landing page; both abstracts are sent to DataCite with a DOI. The subject areas are "
                "visible to logged-in colleagues only.</p>"
            )
        ),
        recommended=("abstract_en", "cv_subject_areas", "keywords"),
    ),
    Section(
        "methods",
        _("Methods"),
        fields=(
            "cv_time_dimension",
            "time_dimension_specified",
            ("data_collection_start_at", "data_collection_end_at"),
            "population_universe",
            "cv_sampling_procedure",
            "sampling_procedure_specified",
            "sample_size",
            "sample_size_specified",
            "cv_mode_of_collection",
            "mode_of_collection_specified",
        ),
        intro=logged_in_only(
            _(
                "<p>How the data was collected: design, population, sample and mode of collection. "
                "Choose from the controlled vocabularies and add details in your own words.</p>"
            )
        ),
    ),
    Section(
        "geography",
        _("Geographic coverage"),
        fields=("cv_geographic_areas", "geographic_area_specified"),
        intro=logged_in_only(_("<p>The countries and regions the data covers.</p>")),
        recommended=("cv_geographic_areas",),
    ),
    InlineSection(
        "files",
        _("Data files"),
        fields=(
            "filename",
            ("filetype", "filesize"),
            "description",
            "special_file_format",
            ("internal_version_date", "language"),
            ("number_of_variables", "number_of_cases"),
            "weighting_concept",
            ("weighting_variable", "id_variable"),
            "sensitive_variables",
            "anonymization_procedures",
        ),
        intro=logged_in_only(
            _(
                "<p>The files holding the research data, one entry per file as stored in the archive. "
                "Not for questionnaires, reports or other documentation: list those under "
                "<em>Archiving and access › Study documentation</em>.</p>"
            )
        ),
        row_title="filename",
        new_row_title=_("New data file"),
        add_label=_("Add data file"),
    ),
    Section(
        "legal",
        _("Legal and ethics"),
        fields=(
            "data_protection_concept",
            "sensitive_information",
            "ethical_approval",
            ("research_funding_agency", "research_funding_grant_id"),
            "preregistration",
        ),
        intro=logged_in_only(
            _("<p>The legal basis of the data and how it is protected, the ethics approval and the funding.</p>")
        ),
        recommended=("data_protection_concept",),
    ),
    Section(
        "access",
        _("Archiving and access"),
        fields=(
            "archiving_access_availability",
            "archiving_access_embargo_until",
            "archiving_access_license",
            "archiving_access_remarks",
            "archiving_access_publications",
            "study_documentation",
        ),
        intro=mark_safe(
            _(
                "<p>Who may use the data, from when and under which license, and what documents and "
                "publications belong to the study. The end of an embargo becomes the publication year of a "
                "DOI registered before.</p>"
            )
        ),
        recommended=("archiving_access_availability", "archiving_access_license"),
    ),
    Section(
        "publication",
        _("Publication and DOI"),
        fields=(
            "is_public",
            "landing_page",
            "slug",
            "doi",
            ("datacite_resource_type_general", "datacite_resource_type"),
            "doi_readiness",
        ),
        intro=mark_safe(
            _(
                "<p>Whether the resource has a public landing page and a DOI. To publish the resource or "
                "register a DOI, ask the Research Data Management administrators: they check the record first.</p>"
            )
        ),
    ),
    Section(
        "curators",
        _("Curators"),
        fields=("curators",),
        intro=logged_in_only(
            _(
                "<p>The people who edit this record in <em>My resources</em>. The Research Data Management "
                "administrators add and remove curators.</p>"
            )
        ),
    ),
)

# The page of a new resource (administrators): what a resource needs before
# its curators complete it on the edit page.
NEW_RESOURCE_SECTIONS = (
    Section(
        "new",
        _("New research resource"),
        fields=("title_en", "slug", "publisher", "organizational_unit", "curators"),
        intro=mark_safe(
            _(
                "<p>The title, the identifier, who publishes it and the curators. Everything else follows "
                "on the next page, or the curators fill it in. The resource stays private until you publish it.</p>"
            )
        ),
    ),
)

# Remote lookups (widget LookupSelectMultiple): field name -> search fields. The
# queryset is the form field's, so lookups never offer what the form rejects.
LOOKUPS = {
    "cv_geographic_areas": ("country_name", "country_code", "subdivision_name", "subdivision_code"),
}

# Fields on the anonymous landing page or list (/resource/<uuid>/, /resource/),
# checked against the templates by tests/test_field_visibility.py.
PUBLIC_FIELDS = (
    "title_en",
    "slug",
    "abstract_en",
    "date_start",
    "date_completed",
    "organizational_unit",
    "publisher",
    "website",
    "keywords",
    "datacite_resource_type_general",
    "datacite_resource_type",
    "creators.person",
    "creators.person_organization",
    "creators.contribution_position",
)

# The DOI preflight's required attributes: (where the notice goes, what to do).
DOI_REQUIREMENTS = {
    "creators": ("creators", _("A DOI needs at least one creator.")),
    "titles": ("title_en", _("A DOI needs the English title.")),
    "publisher": ("publisher", _("A DOI needs a publisher.")),
    "language": ("language", _("A DOI needs the language.")),
    "types.resourceTypeGeneral": ("datacite_resource_type_general", _("A DOI needs the general resource type.")),
    "types.resourceType": ("datacite_resource_type", _("A DOI needs the resource type, e.g. “Survey data”.")),
}


def recommended_fields():
    return [name for section in RESOURCE_SECTIONS if isinstance(section, Section) for name in section.recommended]


def count_recommended(resource):
    """``(filled, total)`` of the recommended fields, from the stored values.

    Prefetch the many-to-many recommended fields when counting for a list.
    """
    names = recommended_fields()
    filled = 0
    for name in names:
        value = getattr(resource, name)
        if hasattr(value, "all"):
            value = list(value.all())
        filled += value not in (None, "", [])
    return filled, len(names)


def get_doi_issues(resource):
    attributes = build_datacite_attributes(resource, publication_year=expected_publication_year(resource))
    return check_metadata(attributes)


def get_resource_notices(issues):
    """Notices from the DOI preflight ``issues`` (see :py:func:`get_doi_issues`).

    Missing required metadata is a warning (no DOI without it); missing
    identifiers are open items, which the administrators fix.
    """
    notices = []
    for issue in issues:
        if issue.level == "error":
            target, message = DOI_REQUIREMENTS.get(issue.attribute, ("", issue.message))
            notices.append(Notice(WARNING, str(message), target))
        elif issue.attribute == "publisher":
            advice = gettext("Ask the Research Data Management administrators to add it.")
            notices.append(Notice(OPEN, f"{issue.message} {advice}", "publisher"))
        else:
            notices.append(Notice(OPEN, issue.message, issue.attribute))
    return notices


def doi_display(resource):
    datacite = getattr(resource, "dataciteresource", None)  # Not every resource has one.
    if not datacite or not datacite.doi:
        return gettext("No DOI yet")
    state = datacite.get_state_display() if datacite.state else gettext("state unknown")
    return format_html("{} ({})", datacite.doi, state)


def readonly_values(resource, issues):
    """The values a curator sees but cannot change, by name in ``RESOURCE_SECTIONS``."""
    landing_page = reverse("doiresolver:landing-page", args=[resource.pk])
    if resource.is_public:
        landing_page_value = format_html('<a href="{}">{}</a>', landing_page, gettext("View the public page"))
    else:
        landing_page_value = gettext("None yet: it exists once the resource is published.")

    errors = [issue for issue in issues if issue.level == "error"]
    if errors:
        readiness = format_html(
            "{}<ul>{}</ul>",
            gettext("Missing for a DOI:"),
            format_html_join(
                "", "<li>{}</li>", ((DOI_REQUIREMENTS.get(i.attribute, ("", i.message))[1],) for i in errors)
            ),
        )
    else:
        readiness = gettext("Nothing missing: the record has everything a DOI needs.")

    return {
        "is_public": ReadOnlyField(
            _("Visibility"),
            gettext("Public") if resource.is_public else gettext("Not public"),
            help_text=_("Published resources have a public landing page."),
        ),
        "landing_page": ReadOnlyField(_("Landing page"), landing_page_value),
        "slug": ReadOnlyField(
            _("Short identifier"),
            resource.slug,
            help_text=_("Part of the landing page address: /resource/<identifier>/."),
        ),
        "doi": ReadOnlyField(_("DOI"), doi_display(resource)),
        "doi_readiness": ReadOnlyField(_("DOI readiness"), readiness),
        "curators": ReadOnlyField(
            _("Curators"), ", ".join(user.get_full_name() or user.email for user in resource.curators.all())
        ),
    }


def field_markers(resource):
    """Field path -> markers: *Public* and *DOI*, see PUBLIC_FIELDS and DATACITE_SOURCE_FIELDS."""
    public = Marker(
        "public",
        gettext("Public") if resource.is_public else gettext("Public once published"),
        gettext("Shown on the public landing page"),
        icon="globe",
    )
    doi = Marker("doi", gettext("DOI"), gettext("Sent to DataCite with the DOI"), image="img/doi-logo.svg")
    markers = defaultdict(list)
    for name in PUBLIC_FIELDS:
        markers[name].append(public)
    for name in DATACITE_SOURCE_FIELDS:
        markers[name].append(doi)
    return dict(markers)
