# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import uuid

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.functional import lazy
from django.utils.text import format_lazy
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from rdml.accounts.directory import DirectoryUnavailable, find_in_directory, uses_directory
from rdml.notifications.models import AccountEmail
from rdml.notifications.services import queue_account_email
from rdml.research.forms import LinkCheckMixin
from rdml.research.models import CreatorPerson, FileInfo, ResearchResource
from rdml.ui.forms import EditForm, edit_inlineformset_factory
from rdml.ui.widgets import EmailLookupSelectMultiple, LookupSelectMultiple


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


def user_label(user):
    """A user as the curators field shows them: "Ada Example (ada@example.org)"."""
    name = user.get_full_name()
    return f"{name} ({user.email})" if name else user.email


class CuratorsField(forms.ModelMultipleChoiceField):
    """Curators: users picked in the lookup, or email addresses.

    An address of an active user stands for that user. Any other address
    becomes an unsaved user, or a deactivated user activated again: as a
    curator only, without staff or superuser status, groups or permissions
    from an earlier role. A new user has no password:

    - With LDAP (``AUTH_LDAP=True``) the address must be in the institute
      directory. The names come from there; the person logs in with the
      directory's password.
    - Without LDAP, any address will do. The person sets a password with the
      link in an account email of its own (rdml.accounts.passwords).

    :py:class:`CuratorsFormMixin` saves them with the form, so nothing is
    created while the form is invalid.
    """

    widget = EmailLookupSelectMultiple

    def __init__(self, **kwargs):
        super().__init__(queryset=get_user_model().objects.filter(is_active=True), **kwargs)

    def label_from_instance(self, obj):
        return user_label(obj)

    def clean(self, value):
        value = self.prepare_value(value) or []
        if not isinstance(value, (list, tuple)):
            raise ValidationError(self.error_messages["invalid_list"], code="invalid_list")
        emails = {str(item).strip().lower() for item in value if "@" in str(item)}
        pks = [item for item in value if "@" not in str(item)]
        users = list(self._check_values(pks)) if pks else []
        errors = []
        for email in sorted(emails):
            try:
                users.append(self.user_for_email(email))
            except ValidationError as error:
                errors.append(error)
        if errors:
            raise ValidationError(errors)
        if self.required and not users:
            raise ValidationError(self.error_messages["required"], code="required")
        self.run_validators(value)
        return users

    def user_for_email(self, email):
        validate_email(email)
        user = get_user_model().objects.filter(email__iexact=email).first()
        if user is not None and user.is_active:
            return user
        found = self.find_in_directory(email) if uses_directory() else None
        if user is None:
            user = get_user_model()(email=email)
            user.set_unusable_password()
        else:
            # Back as a curator, not as a former administrator. Without LDAP
            # nothing else would take these rights away; with LDAP the next
            # login sets them again from the directory.
            user.is_staff = user.is_superuser = False
            user.clear_rights = True
        if found is not None:
            user.first_name = found.get("first_name", "")
            user.last_name = found.get("last_name", "")
        user.is_active = True
        user.to_save = True
        return user

    def find_in_directory(self, email):
        try:
            found = find_in_directory(email)
        except DirectoryUnavailable:
            raise ValidationError(
                _("The institute directory cannot be reached. Try again later."), code="directory_unavailable"
            ) from None
        if found is None:
            raise ValidationError(
                _("%(email)s is not in the institute directory."), code="not_in_directory", params={"email": email}
            )
        return found


class CuratorsFormMixin:
    """Saves the users :py:class:`CuratorsField` added or activated again, then the curators.

    Without LDAP, an account without a password gets an account email with the
    link to set one: queued now, sent once the transaction is committed.
    """

    def _save_m2m(self):
        users = get_user_model().objects
        curators = []
        for user in self.cleaned_data["curators"]:
            if getattr(user, "to_save", False):
                # Added by someone else since the form was checked: take theirs.
                if user.pk is None and (existing := users.filter(email__iexact=user.email).first()):
                    user = existing
                else:
                    user.save()
                    if getattr(user, "clear_rights", False):
                        user.groups.clear()
                        user.user_permissions.clear()
                    if not uses_directory() and not user.has_usable_password():
                        queue_account_email(user, AccountEmail.Kind.NEW_ACCOUNT)
            curators.append(user)
        self.cleaned_data["curators"] = curators
        super()._save_m2m()


def curators_help_text():
    if uses_directory():
        return gettext(
            "The people who edit this record in <em>My resources</em>. Type a name to search, or the institute "
            "email address of someone who has not logged in yet: they are looked up in the institute directory "
            "when you save, and can log in afterwards."
        )
    return gettext(
        "The people who edit this record in <em>My resources</em>. Type a name to search, or the email address "
        "of someone who has no account yet: they get an account when you save, and an email with a link to set "
        "their password."
    )


# Read when the form is shown: whether RDML uses LDAP is a setting.
CURATORS_HELP_TEXT = lazy(curators_help_text, str)()
SLUG_HELP_TEXT = _(
    "Part of the landing page address: /resource/&lt;identifier&gt;/. "
    "Lowercase letters, digits and hyphens, e.g. civic-panel."
)


class ResourceAdminEditForm(CuratorsFormMixin, ResourceEditForm):
    """The curator's fields, plus what administrators set: the identifier and the curators.

    Only for users with ``research.change_researchresource`` (see the view).
    """

    curators = CuratorsField(label=_("Curators"), required=False, help_text=CURATORS_HELP_TEXT)

    class Meta(ResourceEditForm.Meta):
        fields = [*ResourceEditForm.Meta.fields, "slug", "curators"]
        labels = {**ResourceEditForm.Meta.labels, "slug": _("Short identifier")}
        help_texts = {**ResourceEditForm.Meta.help_texts, "slug": SLUG_HELP_TEXT}


class ResourceCreateForm(CuratorsFormMixin, EditForm):
    """A new research resource: what it needs before curators can complete it."""

    curators = CuratorsField(label=_("Curators"), required=False, help_text=CURATORS_HELP_TEXT)

    class Meta:
        model = ResearchResource
        fields = ["title_en", "slug", "publisher", "organizational_unit", "curators"]
        labels = {
            "title_en": ResourceEditForm.Meta.labels["title_en"],
            "slug": _("Short identifier"),
        }
        help_texts = {
            "title_en": ResourceEditForm.Meta.help_texts["title_en"],
            "slug": format_lazy("{} {}", SLUG_HELP_TEXT, _("Empty: a random identifier.")),
            "publisher": ResourceEditForm.Meta.help_texts["publisher"],
            "organizational_unit": ResourceEditForm.Meta.help_texts["organizational_unit"],
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        slug = self.fields["slug"]
        # Not the model's default (a UUID) in the input: empty means random.
        slug.required, slug.initial, slug.show_hidden_initial = False, None, False

    def clean_slug(self):
        return self.cleaned_data["slug"] or str(uuid.uuid4())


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
