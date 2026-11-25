# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest


@pytest.mark.django_db
def test_healthz_answers_before_host_check_and_https_redirect(client, settings):
    """depp polls /healthz/ over plain HTTP with the loopback address as Host."""
    settings.SECURE_SSL_REDIRECT = True
    settings.ALLOWED_HOSTS = ["rdml.example.org"]

    response = client.get("/healthz/", HTTP_HOST="127.0.0.1:8120")

    assert (response.status_code, response.content) == (200, b"ok\n")
    assert client.get("/resource/", HTTP_HOST="127.0.0.1:8120").status_code == 400


def test_healthz_is_503_without_database(client, monkeypatch):
    from django.db import OperationalError, connection

    def broken_cursor(*args, **kwargs):
        raise OperationalError("no such table: django_site")

    monkeypatch.setattr(connection, "cursor", broken_cursor)

    response = client.get("/healthz/")

    assert response.status_code == 503
