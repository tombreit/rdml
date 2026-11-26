# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from rdml.doimanager.models import DataCiteResource
from rdml.research.models import ResearchResource

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]

HOME = "/workspace/"


def test_home_url():
    assert reverse("workspace:home") == HOME


def test_lists_only_the_users_resources(client, curator, resource, publisher):
    ResearchResource.objects.create(title_en="Not mine", slug="not-mine", publisher=publisher)
    client.force_login(curator)

    html = client.get(HOME).content.decode()

    assert "Resource" in html
    assert reverse("workspace:resource_edit", args=[resource.pk]) in html
    assert "Not mine" not in html
    assert "0 of 8" in html  # completeness: no recommended field filled


def test_admins_see_only_what_they_curate(client, other_user, resource):
    other_user.user_permissions.add(Permission.objects.get(codename="change_researchresource"))
    client.force_login(other_user)

    html = client.get(HOME).content.decode()

    assert "You are not a curator of any research resource yet." in html
    assert reverse("workspace:resource_edit", args=[resource.pk]) not in html


def test_admins_see_the_numbers_of_all_resources(client, other_user, resource, publisher):
    public = ResearchResource.objects.create(title_en="Public", slug="public", publisher=publisher, is_public=True)
    DataCiteResource.objects.create(resource=public, doi="10.12345/abc")  # `resource` has one without a DOI
    other_user.user_permissions.add(Permission.objects.get(codename="change_researchresource"))
    client.force_login(other_user)

    html = client.get(HOME).content.decode()
    backend = reverse("admin:research_researchresource_changelist")

    assert f'<a href="{backend}">2</a>' in html
    assert f'<a href="{backend}?has_doi=True">1</a>' in html
    assert f'<a href="{backend}?has_doi=False">1</a>' in html
    assert f'<a href="{reverse("doiresolver:doi-list")}">1</a>' in html
    assert f'<a href="{backend}?is_public__exact=0">1</a>' in html


def test_curators_see_no_numbers_of_all_resources(client, curator, resource):
    client.force_login(curator)

    html = client.get(HOME).content.decode()

    assert "Public pages" not in html
    assert "has_doi" not in html


def test_anonymous_users_are_sent_to_the_login(client):
    response = client.get(HOME)

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_blocked_ips_get_a_403(client, curator, deny_all_ips):
    client.force_login(curator)

    assert client.get(HOME).status_code == 403


def test_home_enforces_the_csp(client, curator):
    client.force_login(curator)

    assert "'nonce-" in client.get(HOME).headers["Content-Security-Policy"]
