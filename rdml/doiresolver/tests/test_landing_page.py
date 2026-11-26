# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("plain_static_storage")]


def test_tab_title_is_the_resource_title(client, resource):
    resource.is_public = True
    resource.save()

    html = client.get(reverse("doiresolver:landing-page", args=[resource.pk])).content.decode()

    assert "<title>Resource – " in html
