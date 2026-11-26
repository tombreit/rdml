# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django import forms
from django.core.exceptions import ValidationError


class LookupWidgetMixin:
    """A select the browser fills by searching a JSON endpoint (see lookups.py).

    Like the admin's ``AutocompleteMixin``: only the selected options are
    rendered, because the choices may be thousands. ``lookup_url`` is set
    per form, see ``EditForm(lookup_urls=...)``.
    """

    lookup_url = ""

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs["data-lookup-url"] = self.lookup_url
        return attrs

    def optgroups(self, name, value, attrs=None):
        field = self.choices.field
        pk = field.queryset.model._meta.pk
        selected = set()
        for item in value:
            if item in field.empty_values:
                continue
            try:
                selected.add(pk.to_python(item))
            except ValidationError:
                continue  # Tampered input: the field's validation reports it.

        options = []
        if not self.is_required and not self.allow_multiple_selected:
            options.append(self.create_option(name, "", "", False, 0))
        for obj in field.queryset.filter(pk__in=selected):
            options.append(
                self.create_option(name, field.prepare_value(obj), field.label_from_instance(obj), True, len(options))
            )
        return [(None, options, 0)]


class LookupSelectMultiple(LookupWidgetMixin, forms.SelectMultiple):
    pass


class EmailLookupSelectMultiple(LookupSelectMultiple):
    """A :py:class:`LookupSelectMultiple` that also takes typed email addresses.

    The browser offers to add what the user types once it looks like an email
    address (``data-create="email"``, lookups.js); the field decides what an
    address means. Submitted addresses stay selected when the form is shown
    again with errors.
    """

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs["data-create"] = "email"
        return attrs

    def optgroups(self, name, value, attrs=None):
        groups = super().optgroups(name, value, attrs)
        options = groups[0][1]
        for item in value:
            if isinstance(item, str) and "@" in item:
                options.append(self.create_option(name, item, item, True, len(options)))
        return groups
