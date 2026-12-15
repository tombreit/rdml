# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.urls import reverse

from rdml.organization.models import Branding

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]

LOGIN = "/accounts/login/"
LOGOUT = "/accounts/logout/"


@pytest.fixture(autouse=True)
def without_ldap(settings):
    """Passwords are checked against the database only: no directory in tests."""
    settings.AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]


def test_urls():
    assert reverse("accounts:login") == LOGIN
    assert reverse("accounts:logout") == LOGOUT


def test_login_page_uses_its_own_template_and_enforces_the_csp(client):
    response = client.get(LOGIN)

    assert "accounts/login.html" in [template.name for template in response.templates]
    assert "'nonce-" in response.headers["Content-Security-Policy"]


def test_login_page_names_the_site_not_the_project_and_has_no_login_link(client):
    html = client.get(LOGIN).content.decode()

    assert "Research Data Management at testserver." in html
    assert "RDML" not in html
    assert f'href="{LOGIN}"' not in html


def test_login_is_restricted_to_the_allowed_ips(client, deny_all_ips):
    assert client.get(LOGIN).status_code == 403


def test_the_email_address_is_not_case_sensitive(client, curator):
    response = client.post(LOGIN, {"username": "Curator@Example.ORG", "password": "secret"})

    assert response.status_code == 302
    assert int(client.session["_auth_user_id"]) == curator.pk


def test_of_two_addresses_that_differ_only_in_case_the_exact_one_logs_in(client, curator, django_user_model):
    other = django_user_model.objects.create_user(email="CURATOR@example.org", password="other-secret")

    client.post(LOGIN, {"username": "CURATOR@example.org", "password": "other-secret"})

    assert int(client.session["_auth_user_id"]) == other.pk


def test_login_leads_to_my_resources(client, curator):
    response = client.post(LOGIN, {"username": curator.email, "password": "secret"})

    assert response.status_code == 302
    assert response.url == "/workspace/"


def test_login_follows_a_safe_next_and_ignores_an_unsafe_one(client, curator):
    credentials = {"username": curator.email, "password": "secret"}

    safe = client.post(LOGIN, {**credentials, "next": "/workspace/resource/x/"})
    client.logout()
    unsafe = client.post(LOGIN, {**credentials, "next": "https://evil.example/"})

    assert safe.url == "/workspace/resource/x/"
    assert unsafe.url == "/workspace/"


def test_wrong_password_shows_an_error(client, curator):
    response = client.post(LOGIN, {"username": curator.email, "password": "wrong"})

    assert response.status_code == 200
    assert "Please enter a correct" in response.content.decode()


def test_logged_in_users_skip_the_login_page(client, curator):
    client.force_login(curator)

    assert client.get(LOGIN).url == "/workspace/"


def templates(response):
    return [template.name for template in response.templates]


def test_logout_asks_first_and_enforces_the_csp(client, curator):
    client.force_login(curator)
    response = client.get(LOGOUT, headers={"referer": "http://testserver/workspace/resource/x/?open=methods"})
    html = response.content.decode()

    assert "accounts/logout.html" in templates(response)
    assert "_auth_user_id" in client.session
    assert f'<form method="post" action="{LOGOUT}"' in html
    assert 'href="http://testserver/workspace/resource/x/?open=methods">No, take me back' in html
    assert "'nonce-" in response.headers["Content-Security-Policy"]


@pytest.mark.parametrize("referer", [None, "https://evil.example/"])
def test_take_me_back_leads_to_my_resources_without_a_page_of_this_site(client, curator, referer):
    client.force_login(curator)
    response = client.get(LOGOUT, headers={"referer": referer} if referer else {})

    assert response.context["back_url"] == "/workspace/"


def test_logout_shows_logged_out(client, curator):
    client.force_login(curator)
    response = client.post(LOGOUT)

    assert response.status_code == 200
    assert "accounts/logged_out.html" in templates(response)
    assert "_auth_user_id" not in client.session
    assert f'href="{LOGIN}">Log in again' in response.content.decode()


def test_logout_page_tells_visitors_they_are_logged_out(client):
    response = client.get(LOGOUT)

    assert response.status_code == 200
    assert "accounts/logged_out.html" in templates(response)


def test_login_page_links_the_data_steward_for_access(client):
    Branding.objects.create(data_steward_email="datasteward@acme.example")

    html = client.get(LOGIN).content.decode()

    assert '<a href="mailto:datasteward@acme.example">Research Data Management administrators</a>' in html


def test_login_page_names_the_administrators_without_a_data_steward(client):
    Branding.objects.create()

    html = client.get(LOGIN).content.decode()

    assert "No access yet? Ask the Research Data Management administrators to add you" in html


# The backend has no login form of its own (rdml.admin.RDAdminSite.login).

ADMIN_LOGIN = "/admin/login/"
BACKEND_ONLY = "The backend is for administrators. Your research resources are here."


@pytest.fixture
def staff(django_user_model):
    user = django_user_model.objects.create_user(email="admin@example.org", password="secret")
    user.is_staff = True
    user.save()
    return user


def old_admin_link(resource):
    """As in old bookmarks and in the backend's own links."""
    return f"/admin/research/researchresource/{resource.pk}/change/?_changelist_filters=curators__id__exact%3D30"


@pytest.mark.parametrize("method", ["get", "post"])
def test_the_backend_login_sends_to_the_site_login(client, method):
    response = getattr(client, method)(f"{ADMIN_LOGIN}?next=/admin/x/")

    assert response.status_code == 302
    assert response.url == f"{LOGIN}?next=/admin/x/"


def test_the_backend_login_drops_an_unsafe_next(client):
    assert client.get(f"{ADMIN_LOGIN}?next=https://evil.example/").url == f"{LOGIN}?next=/admin/"


def test_an_old_backend_link_leads_to_the_site_login_and_back(client, resource):
    link = old_admin_link(resource)
    response = client.get(link, follow=True)

    assert "accounts/login.html" in templates(response)
    assert response.context["next"] == link


def test_curators_logging_in_from_an_old_backend_link_land_on_my_resources(client, curator, resource):
    credentials = {"username": curator.email, "password": "secret"}
    response = client.post(LOGIN, {**credentials, "next": old_admin_link(resource)}, follow=True)

    assert response.redirect_chain[-1] == ("/workspace/", 302)
    assert "workspace/home.html" in templates(response)
    assert BACKEND_ONLY in response.content.decode()


def test_logged_in_curators_at_the_backend_login_land_on_my_resources(client, curator):
    client.force_login(curator)

    assert client.get(f"{ADMIN_LOGIN}?next=/admin/").url == "/workspace/"


def test_logged_in_staff_at_the_backend_login_go_on_to_next(client, staff):
    client.force_login(staff)

    assert client.get(f"{ADMIN_LOGIN}?next=/admin/accounts/").url == "/admin/accounts/"
    assert client.get(ADMIN_LOGIN).url == "/admin/"


def test_the_backend_logout_is_the_site_logout(client, staff):
    client.force_login(staff)
    response = client.post("/admin/logout/")

    assert response.status_code == 200
    assert "accounts/logged_out.html" in templates(response)
    assert "_auth_user_id" not in client.session
