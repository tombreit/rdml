# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.http import HttpResponseForbidden
from django.urls import reverse

from rdml.core import middleware
from rdml.core.helpers import get_client_ip


@pytest.mark.django_db
def test_admin_denied_for_disallowed_ip(client, deny_all_ips):
    response = client.get("/admin/")
    assert response.status_code == HttpResponseForbidden.status_code


@pytest.mark.django_db
def test_denied_admin_response_does_not_reflect_html(client, deny_all_ips):
    """Regression test: the 403 template must not render the exception as HTML."""
    response = client.get("/admin/", headers={"x-forwarded-for": "<script>alert(1)</script>"})

    assert response.status_code == HttpResponseForbidden.status_code
    assert b"<script>alert(1)</script>" not in response.content


@pytest.mark.django_db
def test_login_denied_for_disallowed_ip(client, deny_all_ips):
    response = client.get(reverse("accounts:login"))
    assert response.status_code == HttpResponseForbidden.status_code


@pytest.mark.django_db
def test_login_allowed_for_allowed_ip(client, allow_localhost):
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("count", "forwarded_for", "expected"),
    [
        (0, "10.1.2.3", "198.51.100.7"),  # no proxy: the header is ignored
        (0, None, "198.51.100.7"),
        (1, "203.0.113.9", "203.0.113.9"),  # one web server: the entry it appended
        (1, "10.1.2.3, 203.0.113.9", "203.0.113.9"),  # the client's own value is never read
        (2, "203.0.113.9, 10.88.0.1", "203.0.113.9"),  # web server, then Caddy
        (2, "10.1.2.3,203.0.113.9 , 10.88.0.1", "203.0.113.9"),
        (3, "203.0.113.9, 192.0.2.10, 10.88.0.1", "203.0.113.9"),  # public proxy in front
        (2, "10.88.0.1", None),  # fewer entries than proxies: a proxy was bypassed
        (1, None, None),
        (1, " , ", None),
    ],
)
def test_client_ip_is_the_entry_of_the_outermost_proxy(rf, settings, count, forwarded_for, expected):
    settings.RDML_PROXY_COUNT = count
    headers = {"x-forwarded-for": forwarded_for} if forwarded_for is not None else {}
    request = rf.get("/", headers=headers, REMOTE_ADDR="198.51.100.7")

    assert get_client_ip(request) == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("forwarded_for", "status"),
    [
        ("10.1.2.3", 200),  # the web server appended the allowed client
        ("10.1.2.3, 203.0.113.9", 403),  # a client outside put an allowed address in front
        (None, 403),  # the header is missing: a proxy was bypassed
    ],
)
def test_a_forged_x_forwarded_for_does_not_pass(client, settings, monkeypatch, forwarded_for, status):
    settings.RDML_PROXY_COUNT = 1
    monkeypatch.setattr(middleware, "ips_allowed", {"10.1.2.3"})
    monkeypatch.setattr(middleware, "ips_allowed_all", False)
    headers = {"x-forwarded-for": forwarded_for} if forwarded_for is not None else {}

    response = client.get(reverse("accounts:login"), headers=headers)

    assert response.status_code == status
