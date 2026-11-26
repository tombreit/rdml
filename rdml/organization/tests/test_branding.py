# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from rdml.organization.models import Branding

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("plain_static_storage")]

DEFAULT_LOGO = 'src="/static/img/rdml-logo.svg"'


def test_default_logo_is_a_static_file():
    assert finders.find("img/rdml-logo.svg")


def test_without_logo_files_header_and_footer_show_the_default_logo(client):
    Branding.objects.create()

    html = client.get(reverse("doiresolver:doi-list")).content.decode()

    assert html.count(DEFAULT_LOGO) == 2
    assert 'class="logo-inverted"' in html


def test_uploaded_logo_files_replace_the_default_logo(client):
    Branding.objects.create(
        organization_logo="branding/acme-logo.svg", organization_figurative_mark="branding/acme-mark.svg"
    )

    html = client.get(reverse("doiresolver:doi-list")).content.decode()

    assert DEFAULT_LOGO not in html
    assert 'src="/media/branding/acme-logo.svg"' in html
    assert 'src="/media/branding/acme-mark.svg"' in html


def test_footer_links_the_data_steward(client):
    Branding.objects.create(data_steward_email="datasteward@acme.example")

    html = client.get(reverse("doiresolver:doi-list")).content.decode()

    assert 'href="mailto:datasteward@acme.example"' in html


def test_footer_without_data_steward_email_has_no_data_steward(client):
    Branding.objects.create()

    html = client.get(reverse("doiresolver:doi-list")).content.decode()

    assert "Data steward" not in html
