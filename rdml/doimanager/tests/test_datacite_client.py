# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest

from rdml.doimanager.datacite import errors
from rdml.doimanager.datacite.request import DataCiteRequest
from rdml.doimanager.datacite.rest_client import DataCiteRESTClient
from rdml.doimanager.models import DataCiteResource


def test_422_is_a_validation_error_with_a_readable_message(make_response):
    response = make_response(
        422,
        {"errors": [{"source": "creators", "title": "Is invalid"}, {"title": "Something else"}]},
    )

    error = errors.DataCiteError.from_response(response)

    assert isinstance(error, errors.DataCiteUnprocessableError)
    assert isinstance(error, errors.DataCiteRequestError)
    assert error.status_code == 422
    assert str(error) == "HTTP 422: creators: Is invalid; Something else"


@pytest.mark.parametrize(
    ("status_code", "error_class"),
    [
        (401, errors.DataCiteUnauthorizedError),
        (409, errors.DataCiteRequestError),
        (429, errors.DataCiteRateLimitError),
        (503, errors.DataCiteServerError),
    ],
)
def test_error_classes(status_code, error_class):
    error = errors.DataCiteError.factory(status_code, "message")

    assert type(error) is error_class
    assert error.status_code == status_code


def test_non_json_error_body_is_kept(make_response):
    error = errors.DataCiteError.from_response(make_response(500, text="<html>Bad Gateway</html>"))

    assert str(error) == "HTTP 500: <html>Bad Gateway</html>"


def test_post_is_never_retried():
    """A retried POST could register the same resource twice."""
    retry = DataCiteRequest(password="x").session.get_adapter("https://").max_retries

    assert "POST" not in retry.allowed_methods
    assert {"GET", "PUT"} <= retry.allowed_methods
    assert 429 in retry.status_forcelist
    assert retry.respect_retry_after_header


def test_get_metadata_requests_publisher_and_affiliation_details(fake_datacite):
    fake_datacite.queue(200, {"data": {"attributes": {"doi": "10.12345/abc"}}})

    DataCiteRESTClient().get_metadata("10.12345/abc")

    assert fake_datacite.calls[0]["params"] == {"affiliation": "true", "publisher": "true"}


@pytest.mark.parametrize(
    ("status_code", "payload", "expected"),
    [
        (200, {"data": {"attributes": {"state": "findable"}}}, ("findable", True)),
        (404, {"errors": [{"status": "404", "title": "Not found"}]}, ("unset", False)),
    ],
)
def test_doi_state(fake_datacite, status_code, payload, expected):
    fake_datacite.queue(status_code, payload)

    assert DataCiteRESTClient().get_datacite_doi_state("10.12345/abc") == expected


def test_doi_state_raises_on_server_errors(fake_datacite):
    """An outage must not be mistaken for an unregistered DOI."""
    fake_datacite.queue(503, text="Service Unavailable")

    with pytest.raises(errors.DataCiteServerError):
        DataCiteRESTClient().get_datacite_doi_state("10.12345/abc")


def test_update_metadata_keeps_the_state(fake_datacite, registrable_resource):
    datacite_resource = DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(200, {"data": {"attributes": {"titles": []}}})

    DataCiteRESTClient().update_metadata(
        "10.12345/abc",
        {"titles": [], "prefix": "10.12345", "event": "publish", "doi": "10.99999/other"},
        datacite_resource=datacite_resource,
        context={"batch_run": "run-1"},
    )

    call = fake_datacite.calls[0]
    assert call["method"] == "PUT"
    assert call["url"] == "dois/10.12345/abc"
    assert call["body"] == {"data": {"type": "dois", "attributes": {"titles": []}}}

    datacite_resource.refresh_from_db()
    (entry,) = datacite_resource.datacite_history
    assert entry["batch_run"] == "run-1"
    assert entry["response_status"] == 200
    assert entry["timestamp"].endswith("Z")


def test_failed_request_is_logged_once(fake_datacite, registrable_resource):
    datacite_resource = DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(422, {"errors": [{"source": "url", "title": "Is invalid"}]})

    with pytest.raises(errors.DataCiteUnprocessableError):
        DataCiteRESTClient().update_metadata("10.12345/abc", {"url": "x"}, datacite_resource=datacite_resource)

    datacite_resource.refresh_from_db()
    assert len(datacite_resource.datacite_history) == 1


def test_update_metadata_rejects_a_foreign_prefix(fake_datacite):
    with pytest.raises(ValueError, match="prefix"):
        DataCiteRESTClient().update_metadata("10.57801/abc", {"titles": []})
    assert fake_datacite.calls == []


def test_state_property_survives_an_outage(fake_datacite, registrable_resource):
    """The public landing page shows this state; DataCite being down must not break it."""
    datacite_resource = DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(503, text="Service Unavailable")

    assert datacite_resource.get_datacite_doi_state is None
