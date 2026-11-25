# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.urls import reverse

from rdml.workspace.resources import PUBLIC_FIELDS


@pytest.mark.usefixtures("plain_static_storage")
def test_public_fields_are_the_fields_on_the_anonymous_pages(client, sentinel_resource):
    """Drift test: the workspace marks PUBLIC_FIELDS "Public", so the list must be true.

    Every field of a public resource and its rows holds a sentinel; exactly
    the listed fields may appear on the anonymous landing page or list.
    """
    resource, needles = sentinel_resource
    html = client.get(reverse("doiresolver:landing-page", args=[resource.pk])).content.decode()
    html += client.get(reverse("doiresolver:doi-list")).content.decode()

    assert {path for path, needle in needles.items() if needle in html} == set(PUBLIC_FIELDS)
