# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Recommended fields: what a complete record has (PLANS/notifications.md, §7, D4).

One list of checks, chosen by the administrators (*Notification settings*):
the edit page flags and counts them, *My resources* shows the completeness,
reminders list the unmet ones. Nothing blocks saving.

- **Simple checks**: a field of the edit form is filled in. One per field
  the curators edit, except required ones (always filled in).
- **Compound checks**: written by hand, about the creators.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from django.utils.translation import gettext_lazy as _

from rdml.ui.sections import InlineSection

# The default: the recommended fields before they became configurable.
DEFAULT_CHECKS = (
    "date_start",
    "abstract_en",
    "cv_subject_areas",
    "keywords",
    "cv_geographic_areas",
    "data_protection_concept",
    "archiving_access_availability",
    "archiving_access_license",
)


@dataclass(frozen=True)
class Check:
    """One recommended field or rule.

    :param section: The section id: where its notice goes, and what ``?open=`` opens.
    :param field: Simple checks: the form field.
    :param message: Compound checks: the notice while unmet.
    :param test: Compound checks: ``test(resource)`` is true when met.
    """

    key: str
    label: str
    section: str
    field: str = ""
    message: str = ""
    test: Callable = None

    @property
    def is_simple(self):
        return bool(self.field)

    def is_met(self, resource):
        """From the stored values. Prefetch (:py:func:`prefetches`) when checking a list."""
        if self.field:
            value = getattr(resource, self.field)
            if hasattr(value, "all"):
                value = list(value.all())
            return value not in (None, "", [])
        return self.test(resource)


def creator_rows(resource):
    return list(resource.creatorperson_set.all())


def has_creators(resource):
    return bool(creator_rows(resource))


def creators_complete(resource):
    return all(row.person_organization_id and row.contribution_position_id for row in creator_rows(resource))


COMPOUND_CHECKS = {
    "creators": (
        Check(
            "creators",
            _("At least one creator"),
            "creators",
            message=_("No creator yet."),
            test=has_creators,
        ),
        Check(
            "creators_details",
            _("Every creator has an affiliation and a position"),
            "creators",
            message=_("Not every creator has an affiliation and a position yet."),
            test=creators_complete,
        ),
    ),
}


def _field_names(section):
    return [name for entry in section.fields for name in (entry if isinstance(entry, tuple) else (entry,))]


@cache
def catalog():
    """Every check, in page order."""
    from .forms import ResourceEditForm
    from .resources import RESOURCE_SECTIONS

    checks = []
    for section in RESOURCE_SECTIONS:
        if isinstance(section, InlineSection):
            checks.extend(COMPOUND_CHECKS.get(section.id, ()))
            continue
        for name in _field_names(section):
            field = ResourceEditForm.base_fields.get(name)
            if field is not None and not field.required:
                checks.append(Check(name, field.label, section.id, field=name))
    return tuple(checks)


def catalog_choices():
    """For the settings: the checks grouped by section."""
    from .resources import RESOURCE_SECTIONS

    titles = {section.id: str(section.title) for section in RESOURCE_SECTIONS}
    groups = {}
    for check in catalog():
        groups.setdefault(titles[check.section], []).append((check.key, check.label))
    return list(groups.items())


def active_checks():
    """The checks the administrators chose, in page order."""
    from rdml.notifications.models import NotificationSettings

    keys = set(NotificationSettings.load().recommended_checks)
    return [check for check in catalog() if check.key in keys]


def unknown_keys(keys):
    """Stored keys without a check, e.g. of a field removed since."""
    known = {check.key for check in catalog()}
    return sorted(set(keys) - known)


def prefetches(checks):
    """``prefetch_related()`` arguments for checking ``checks`` on a list of resources."""
    from rdml.research.models import ResearchResource

    m2m = {field.name for field in ResearchResource._meta.many_to_many}
    names = [check.field for check in checks if check.field in m2m]
    if any(not check.is_simple for check in checks):
        names.append("creatorperson_set")
    return names


def completeness(resource, checks):
    """``(met, total)``."""
    return sum(check.is_met(resource) for check in checks), len(checks)


def unmet(resource, checks):
    return [check for check in checks if not check.is_met(resource)]
