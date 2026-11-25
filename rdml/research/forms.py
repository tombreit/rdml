# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2


from django import forms
from django.core.exceptions import ValidationError

from rdml.core.helpers import linkchecker


class LinkCheckMixin:
    """Rejects URLs that appear unreachable (``linkchecker``).

    ``link_check_changed_only``: check only the URLs the user changed, so a save
    never fails on an untouched link that went dead in the meantime.
    """

    link_check_changed_only = False

    def clean(self):
        cleaned_data = super().clean()
        for name, field in self.fields.items():
            if not isinstance(field, forms.URLField):
                continue
            if self.link_check_changed_only and name not in self.changed_data:
                continue
            url_value = cleaned_data.get(name)
            if url_value and not linkchecker(url_value):
                self.add_error(name, ValidationError(f"The URL `{url_value}` appears to be unreachable."))
        return cleaned_data


class ResearchResourceAdminForm(LinkCheckMixin, forms.ModelForm):
    pass
