# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Forms of edit pages: Bootstrap classes, the field template, error handling.

The admin and the global ``FORM_RENDERER`` are not affected: only forms based
on :py:class:`EditForm` (or built by :py:func:`edit_inlineformset_factory`)
use :py:data:`EDIT_RENDERER`.
"""

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.forms.renderers import DjangoTemplates
from django.forms.widgets import ChoiceWidget

from .widgets import LookupWidgetMixin


def widget_class(widget):
    """The Bootstrap class of ``widget``."""
    if isinstance(widget, forms.CheckboxInput):
        return "form-check-input"
    if isinstance(widget, forms.Select):
        return "form-select"
    if isinstance(widget, ChoiceWidget):
        return ""  # Radio buttons and checkbox lists.
    return "form-control"


class EditBoundField(forms.BoundField):
    """A bound field with Bootstrap classes.

    ``bind_sections()`` sets ``markers`` and ``recommended``; the field
    template (``ui/field.html``) shows them.
    """

    markers = ()
    recommended = False

    def build_widget_attrs(self, attrs, widget=None):
        widget = widget or self.field.widget
        attrs = super().build_widget_attrs(attrs, widget)
        if widget.is_hidden:
            return attrs
        classes = [widget.attrs.get("class", ""), widget_class(widget), "is-invalid" if self.errors else ""]
        attrs["class"] = " ".join(css for css in classes if css)
        if isinstance(self.field, forms.ModelChoiceField) and not isinstance(widget, LookupWidgetMixin):
            attrs["data-enhance"] = True  # Searchable in the browser, all options rendered.
        return attrs


class EditRenderer(DjangoTemplates):
    field_template_name = "ui/field.html"
    bound_field_class = EditBoundField


# One instance for all forms: each renderer instance builds its own template engine.
EDIT_RENDERER = EditRenderer()


class EditForm(forms.ModelForm):
    """Base of the model forms of edit pages.

    :param lookup_urls: Field name -> URL for fields with a lookup widget.

    ``Model.clean()`` may raise errors for fields that are not in the form
    (state a user cannot edit on this page). ``ModelForm`` would raise
    ``ValueError`` for them. Here they become non-field errors and are kept
    by field name in ``excluded_field_errors``, so a page can show them next
    to the read-only value.
    """

    default_renderer = EDIT_RENDERER
    label_suffix = ""

    def __init__(self, *args, lookup_urls=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.excluded_field_errors = {}
        for name, url in (lookup_urls or {}).items():
            widget = self.fields[name].widget
            if isinstance(widget, LookupWidgetMixin):
                widget.lookup_url = url

    def _update_errors(self, errors):
        if hasattr(errors, "error_dict"):
            error_dict = dict(errors.error_dict)
            outside = {name: error_dict.pop(name) for name in list(error_dict) if not self._is_known(name)}
            if outside:
                for name, field_errors in outside.items():
                    self.excluded_field_errors[name] = [message for error in field_errors for message in error.messages]
                moved = [error for field_errors in outside.values() for error in field_errors]
                error_dict[NON_FIELD_ERRORS] = [*error_dict.get(NON_FIELD_ERRORS, []), *moved]
                errors = ValidationError(error_dict)
        super()._update_errors(errors)

    def _is_known(self, name):
        return name == NON_FIELD_ERRORS or name in self.fields


def edit_inlineformset_factory(parent_model, model, **kwargs):
    """``inlineformset_factory`` with the defaults of edit pages.

    :py:class:`EditForm` and its renderer, no extra forms (the browser adds
    rows from ``empty_form``), at most 100 rows.
    """
    defaults = {"form": EditForm, "extra": 0, "max_num": 100, "validate_max": True, "renderer": EDIT_RENDERER}
    return forms.inlineformset_factory(parent_model, model, **{**defaults, **kwargs})
