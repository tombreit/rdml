# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Links into the workspace from the header, the landing page and the dashboard."""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]


def landing_page(resource):
    return reverse("doiresolver:landing-page", args=[resource.pk])


@pytest.fixture
def public_resource(resource):
    resource.is_public = True
    resource.save()
    return resource


def test_header_leads_to_my_resources_and_names_the_user(client, curator):
    client.force_login(curator)
    html = client.get("/workspace/").content.decode()

    assert 'href="/workspace/"' in html
    assert "Dashboard" not in html
    assert "Cleo Curator" in html
    assert "curator@example.org" in html
    assert f'action="{reverse("accounts:logout")}"' in html


def test_backend_link_only_for_staff(client, curator):
    client.force_login(curator)
    assert "Backend" in client.get("/workspace/").content.decode()

    curator.is_staff = False
    curator.save()
    assert "Backend" not in client.get("/workspace/").content.decode()


def test_header_for_admins_also_leads_to_the_dashboard(client, other_user):
    other_user.user_permissions.add(Permission.objects.get(codename="change_researchresource"))
    client.force_login(other_user)
    html = client.get("/workspace/").content.decode()

    assert reverse("dashboard:dashboard") in html
    assert "other@example.org" in html  # no full name: the email names the user


def test_header_for_visitors_links_the_login(client):
    html = client.get(reverse("doiresolver:doi-list")).content.decode()

    assert f'href="{reverse("accounts:login")}"' in html
    assert "My resources" not in html


def test_landing_page_edit_link_only_for_those_who_may_edit(client, curator, other_user, public_resource):
    edit = reverse("workspace:resource_edit", args=[public_resource.pk])

    client.force_login(curator)
    curator_html = client.get(landing_page(public_resource)).content.decode()
    client.force_login(other_user)
    other_html = client.get(landing_page(public_resource)).content.decode()

    assert edit in curator_html
    assert edit not in other_html
    assert f'action="{reverse("accounts:logout")}"' in other_html


def test_dashboard_links_my_resources(client, other_user):
    other_user.user_permissions.add(Permission.objects.get(codename="change_researchresource"))
    client.force_login(other_user)

    assert 'href="/workspace/"' in client.get(reverse("dashboard:dashboard")).content.decode()
