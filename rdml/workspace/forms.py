# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django import forms
from django.utils.translation import gettext_lazy as _

from rdml.research.forms import LinkCheckMixin
from rdml.research.models import CreatorPerson, FileInfo, ResearchResource
from rdml.ui.forms import EditForm, edit_inlineformset_factory
from rdml.ui.widgets import LookupSelectMultiple


def date_input():
    """A date as YYYY-MM-DD. A text input: <input type="date"> shows the browser's locale format."""
    return forms.DateInput(
        format="%Y-%m-%d",
        attrs={
            "placeholder": "YYYY-MM-DD",
            "pattern": r"\d{4}-\d{2}-\d{2}",
            "title": "YYYY-MM-DD",
            "inputmode": "numeric",
            "maxlength": "10",
            "autocomplete": "off",
        },
    )


class ResourceEditForm(LinkCheckMixin, EditForm):
    """The fields a curator edits. An explicit list: never add is_public, slug,
    curators, creators, contributors or child_resources (security checklist)."""

    link_check_changed_only = True

    class Meta:
        model = ResearchResource
        fields = [
            # basics
            "title_en",
            "title_de",
            "date_start",
            "date_completed",
            "publisher",
            "organizational_unit",
            "language",
            "website",
            # description
            "abstract_en",
            "abstract_de",
            "cv_subject_areas",
            "keywords",
            # methods
            "cv_time_dimension",
            "time_dimension_specified",
            "data_collection_start_at",
            "data_collection_end_at",
            "population_universe",
            "cv_sampling_procedure",
            "sampling_procedure_specified",
            "sample_size",
            "sample_size_specified",
            "cv_mode_of_collection",
            "mode_of_collection_specified",
            # geography
            "cv_geographic_areas",
            "geographic_area_specified",
            # legal
            "data_protection_concept",
            "sensitive_information",
            "ethical_approval",
            "research_funding_agency",
            "research_funding_grant_id",
            "preregistration",
            # access
            "archiving_access_availability",
            "archiving_access_embargo_until",
            "archiving_access_license",
            "archiving_access_remarks",
            "archiving_access_publications",
            "study_documentation",
            # publication
            "datacite_resource_type_general",
            "datacite_resource_type",
        ]
        widgets = {
            "date_start": date_input(),
            "date_completed": date_input(),
            "data_collection_start_at": date_input(),
            "data_collection_end_at": date_input(),
            "archiving_access_embargo_until": date_input(),
            "cv_geographic_areas": LookupSelectMultiple,
        }
        labels = {
            "title_en": _("Title (English)"),
            "title_de": _("Title (German)"),
            "date_start": _("Project start"),
            "date_completed": _("Project end"),
            "website": _("Project website"),
            "abstract_en": _("Abstract (English)"),
            "abstract_de": _("Abstract (German)"),
            "cv_subject_areas": _("Subject areas"),
            "cv_time_dimension": _("Time dimension"),
            "time_dimension_specified": _("Time dimension, details"),
            "data_collection_start_at": _("Data collection start"),
            "data_collection_end_at": _("Data collection end"),
            "population_universe": _("Population"),
            "cv_sampling_procedure": _("Sampling procedure"),
            "sampling_procedure_specified": _("Sampling procedure, details"),
            "sample_size_specified": _("Sample size, details"),
            "cv_mode_of_collection": _("Mode of collection"),
            "mode_of_collection_specified": _("Mode of collection, details"),
            "cv_geographic_areas": _("Countries and regions"),
            "geographic_area_specified": _("Geographic coverage, details"),
            "data_protection_concept": _("Data protection concept"),
            "research_funding_agency": _("Funding agencies"),
            "research_funding_grant_id": _("Grant ID"),
            "archiving_access_embargo_until": _("Embargo until"),
            "datacite_resource_type_general": _("Resource type (general)"),
            "datacite_resource_type": _("Resource type"),
        }
        help_texts = {
            "title_en": _("The full title of the study. No two resources share a title."),
            "title_de": _("Optional. Sent to DataCite as the translated title."),
            "date_start": _("The public page shows the year only."),
            "date_completed": _("Leave empty while the project runs. The public page shows the year only."),
            "organizational_unit": _("The department or research group."),
            "publisher": _("The organization that publishes the data, usually the institute."),
            "language": _("The main language of the data and its documentation."),
            "website": _("Checked when you save: the address must be reachable."),
            "abstract_en": _("A short description: research question, design, data."),
            "cv_subject_areas": _("Choose from the list; type to search."),
            "keywords": _(
                "Choose from the existing keywords. A keyword missing? Ask the Research Data Management administrators."
            ),
            "data_collection_start_at": _(
                "Only month and year count: enter the first day of the month, e.g. 2024-03-01."
            ),
            "data_collection_end_at": _(
                "Only month and year count: enter the first day of the month, e.g. 2024-03-01."
            ),
            "sample_size": _("The number of units in the sample."),
            "cv_geographic_areas": _("Type a country or region name to search (ISO 3166)."),
            "geographic_area_specified": _("Areas the list does not cover, or more detail."),
            "preregistration": _("A link to the preregistration, if there is one. Checked when you save."),
            "archiving_access_embargo_until": _("The data stays closed until this day."),
            "datacite_resource_type_general": _("DataCite's general type, usually Dataset."),
            "datacite_resource_type": _("A precise term that pairs with the general type, e.g. “Survey data”."),
        }


class CreatorForm(EditForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # ContributionPosition.__str__ adds the sort weight, an admin detail.
        self.fields["contribution_position"].label_from_instance = lambda position: position.name


# Without datacite_contributor_type: DataCite creators have no type, so the
# field is neither public nor sent to DataCite. It stays in the admin.
CreatorFormSet = edit_inlineformset_factory(
    ResearchResource,
    CreatorPerson,
    form=CreatorForm,
    fields=[
        "person",
        "person_organization",
        "contribution_position",
        "contribution_start_date",
        "contribution_end_date",
    ],
    widgets={"contribution_start_date": date_input(), "contribution_end_date": date_input()},
    labels={
        "person_organization": _("Affiliation"),
        "contribution_position": _("Position"),
        "contribution_start_date": _("Involved from"),
        "contribution_end_date": _("Involved until"),
    },
    help_texts={
        "person_organization": _("The organization the person worked for in this study. Empty: their current one."),
        "contribution_position": _("Their position in the study, e.g. principal investigator."),
    },
)

FileFormSet = edit_inlineformset_factory(
    ResearchResource,
    FileInfo,
    fields=[
        "filename",
        "filetype",
        "filesize",
        "description",
        "special_file_format",
        "internal_version_date",
        "language",
        "number_of_variables",
        "number_of_cases",
        "weighting_concept",
        "weighting_variable",
        "id_variable",
        "sensitive_variables",
        "anonymization_procedures",
    ],
    widgets={"internal_version_date": date_input()},
    labels={"filesize": _("File size (MB)"), "filetype": _("File type")},
)
