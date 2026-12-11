# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Sections of an edit page.

A page defines its sections once (:py:class:`Section`,
:py:class:`InlineSection`); per request :py:func:`bind_sections` combines
them with the form, the inline formsets, read-only values and notices, like
Wagtail's panels and ``get_bound_panel()``.
"""

from dataclasses import dataclass, field, replace

from django.utils.translation import gettext as _

WARNING = "warning"
OPEN = "open"


@dataclass(frozen=True)
class Notice:
    """Something a page points out about the data.

    :param level: :py:data:`WARNING` (keeps a goal out of reach, e.g. a DOI)
        or :py:data:`OPEN` (an open item: worth adding).
    :param target: A field name, or a section id. Notices with an empty or
        unknown target are shown above the sections.
    """

    level: str
    message: str
    target: str = ""


@dataclass(frozen=True)
class Marker:
    """A label next to a field's label; its meaning is the page's business.

    :param key: CSS hook (``ui-marker--<key>``).
    :param description: The tooltip, and for screen readers.
    :param icon: A Font Awesome icon name, e.g. ``"globe"``.
    :param image: Instead of ``icon``: a static file, e.g. ``"img/doi-logo.svg"``.
    """

    key: str
    label: str
    description: str
    icon: str = ""
    image: str = ""


@dataclass(frozen=True)
class ReadOnlyField:
    """A value shown in a section's field list, never a form field."""

    label: str
    value: object
    help_text: str = ""
    markers: tuple = ()
    errors: tuple = ()
    is_readonly = True


@dataclass(frozen=True)
class Section:
    """A collapsible part of an edit page.

    :param id: Anchor and ``?open=`` value.
    :param fields: Names of form fields or of read-only values; a tuple of
        names is a row of fields side by side.
    :param intro: Shown at the top: what belongs here, who sees it.
    """

    id: str
    title: str
    fields: tuple = ()
    intro: str = ""


@dataclass(frozen=True)
class InlineSection:
    """A section holding an inline formset (stacked rows).

    Each row collapses; its header shows the value of ``row_title``.

    :param id: Also the formset's prefix and its key in ``formsets``.
    :param fields: The layout of each row, as in :py:class:`Section`.
    :param row_title: The (required) field whose value titles a row.
    :param new_row_title: The title of a row without that value yet.
    """

    id: str
    title: str
    fields: tuple = ()
    intro: str = ""
    row_title: str = ""
    new_row_title: str = ""
    add_label: str = ""


@dataclass
class BoundRow:
    """One form of an inline formset with its layout.

    Stored rows start collapsed; new rows and rows with errors open.
    """

    form: object
    title: str
    rows: list
    error_count: int = 0
    is_open: bool = False


@dataclass
class BoundSection:
    id: str
    title: str
    intro: str
    rows: list = field(default_factory=list)
    notices: list = field(default_factory=list)
    error_count: int = 0
    recommended_total: int = 0
    recommended_filled: int = 0
    is_open: bool = False
    # Inline sections only.
    formset: object = None
    forms: list = field(default_factory=list)
    empty_form: BoundRow = None
    add_label: str = ""
    new_row_title: str = ""
    row_title_field: str = ""

    @property
    def is_inline(self):
        return self.formset is not None

    @property
    def warning_count(self):
        return sum(1 for notice in self.notices if notice.level == WARNING)

    @property
    def notice_count(self):
        return sum(1 for notice in self.notices if notice.level == OPEN)

    @property
    def state(self):
        """``error``, ``open`` (warnings or open items) or ``complete``."""
        if self.error_count:
            return "error"
        if self.notices:
            return "open"
        return "complete"


@dataclass
class BoundSections:
    sections: list
    page_notices: list
    page_errors: list

    def __iter__(self):
        return iter(self.sections)

    @property
    def error_count(self):
        return sum(section.error_count for section in self.sections)

    @property
    def recommended_total(self):
        return sum(section.recommended_total for section in self.sections)

    @property
    def recommended_filled(self):
        return sum(section.recommended_filled for section in self.sections)


def _layout(fields):
    return [entry if isinstance(entry, tuple) else (entry,) for entry in fields]


def _names(fields):
    return [name for row in _layout(fields) for name in row]


def _is_empty(value):
    return value in (None, "") or (isinstance(value, (list, tuple)) and not value)


def _item(form, name, readonly_values, markers, marker_key):
    if name in form.fields:
        bound_field = form[name]
        bound_field.markers = markers.get(marker_key, ())
        return bound_field
    excluded_errors = getattr(form, "excluded_field_errors", {})
    return replace(
        readonly_values[name],
        markers=markers.get(marker_key, ()),
        errors=tuple(excluded_errors.get(name, ())),
    )


def _rows(form, fields, readonly_values, markers, prefix=""):
    return [[_item(form, name, readonly_values, markers, f"{prefix}{name}") for name in row] for row in _layout(fields)]


def _bind_row(row_form, section, markers, new_row_title, existing):
    title = str(getattr(row_form.instance, section.row_title, "") or "") if existing and section.row_title else ""
    deleted = bool(getattr(row_form, "cleaned_data", {}).get("DELETE"))
    error_count = 0 if deleted else len(row_form.errors)
    return BoundRow(
        form=row_form,
        title=title or new_row_title,
        rows=_rows(row_form, section.fields, {}, markers, f"{section.id}."),
        error_count=error_count,
        is_open=not existing or error_count > 0,
    )


def bind_sections(
    sections, *, form, formsets=None, readonly_values=None, notices=(), open_ids=(), markers=None, recommended=()
):
    """Bind ``sections`` for one request.

    :param formsets: Inline section id -> bound or unbound formset.
    :param readonly_values: Name -> :py:class:`ReadOnlyField`, for names in
        ``Section.fields`` that are not form fields.
    :param notices: :py:class:`Notice` objects; each goes to the section of
        its target.
    :param open_ids: Section ids to render open. Sections with errors open
        as well.
    :param markers: Field name, or ``"<inline section id>.<field name>"``
        -> :py:class:`Marker` objects.
    :param recommended: Names of form fields that produce an open item while
        empty; they are flagged and counted (``recommended_filled``,
        ``recommended_total``).
    :return: :py:class:`BoundSections`
    """
    formsets = formsets or {}
    readonly_values = readonly_values or {}
    markers = markers or {}

    targets = {}  # notice target -> section id
    for section in sections:
        targets[section.id] = section.id
        if isinstance(section, Section):
            targets.update(dict.fromkeys(_names(section.fields), section.id))

    bound_sections = []
    shown_excluded = set()
    for section in sections:
        bound = BoundSection(
            id=section.id,
            title=section.title,
            intro=section.intro,
            notices=[notice for notice in notices if targets.get(notice.target) == section.id],
        )
        if isinstance(section, InlineSection):
            formset = formsets[section.id]
            bound.formset = formset
            bound.new_row_title = section.new_row_title or _("New entry")
            bound.row_title_field = section.row_title
            bound.forms = [
                _bind_row(row_form, section, markers, bound.new_row_title, index < formset.initial_form_count())
                for index, row_form in enumerate(formset.forms)
            ]
            bound.empty_form = _bind_row(formset.empty_form, section, markers, bound.new_row_title, existing=False)
            bound.add_label = section.add_label or _("Add another")
            bound.error_count = formset.total_error_count()
        else:
            bound.rows = _rows(form, section.fields, readonly_values, markers)
            items = [item for row in bound.rows for item in row]
            bound.error_count = sum(1 for item in items if item.errors)
            shown_excluded.update(name for name in _names(section.fields) if name not in form.fields)
            for name in (name for name in _names(section.fields) if name in recommended and name in form.fields):
                bound_field = form[name]
                bound_field.recommended = True
                bound.recommended_total += 1
                if _is_empty(bound_field.value()):
                    message = _("%(label)s is not set yet.") % {"label": bound_field.label}
                    bound.notices.append(Notice(OPEN, message, name))
                else:
                    bound.recommended_filled += 1
        bound.notices.sort(key=lambda notice: notice.level != WARNING)
        bound.is_open = section.id in open_ids or bound.error_count > 0
        bound_sections.append(bound)

    # Errors of read-only values are shown next to them, not again on top.
    shown_messages = {
        message
        for name, messages in getattr(form, "excluded_field_errors", {}).items()
        if name in shown_excluded
        for message in messages
    }
    return BoundSections(
        sections=bound_sections,
        page_notices=[notice for notice in notices if notice.target not in targets],
        page_errors=[error for error in form.non_field_errors() if error not in shown_messages],
    )


def parse_open_ids(value, sections):
    """The section ids in ``value`` (comma separated), in page order; others are dropped."""
    requested = set((value or "").split(","))
    return [section.id for section in sections if section.id in requested]
