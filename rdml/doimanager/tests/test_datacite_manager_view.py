# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.contrib.auth.models import Permission
from django.contrib.messages import get_messages
from django.http import HttpResponseForbidden
from django.urls import reverse

from rdml.doimanager.datacite.rest_client import DataCiteRESTClient
from rdml.doimanager.models import DataCiteConfiguration, DataCiteResource
from rdml.research.models import Resource


@pytest.fixture
def resource(db):
    return Resource.objects.create(language="de")


@pytest.fixture
def datacite_configuration(db):
    return DataCiteConfiguration.objects.create(
        is_active=True, datacite_instance=DataCiteConfiguration.DataCiteInstance.TEST
    )


@pytest.fixture
def user_without_permission(db, django_user_model):
    user = django_user_model.objects.create_user(email="noperm@example.org", password="secret")
    return user


@pytest.fixture
def user_with_permission(db, django_user_model):
    user = django_user_model.objects.create_user(email="curator@example.org", password="secret")
    perm = Permission.objects.get(codename="register_or_update_dois", content_type__app_label="doimanager")
    user.user_permissions.add(perm)
    return user


@pytest.fixture
def datacite_resource(resource):
    return DataCiteResource.objects.create(resource=resource)


@pytest.mark.django_db
def test_datacite_manager_without_permission(client, resource, datacite_configuration, user_without_permission):
    client.force_login(user_without_permission)
    url = reverse("doimanager:datacite_manager", args=[resource.id])

    response = client.get(url)
    assert response.status_code == HttpResponseForbidden.status_code  # 403


@pytest.mark.django_db
def test_datacite_manager_with_permission_basic_access(client, resource, datacite_configuration, user_with_permission):
    """Test that a user with permission can access the view"""
    client.force_login(user_with_permission)
    url = reverse("doimanager:datacite_manager", args=[resource.id])
    response = client.get(url)
    assert response.status_code == 200


def _transition_url(resource, transition_to):
    return reverse("doimanager:datacite_transition", args=[resource.id, transition_to])


def _messages(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


@pytest.fixture
def draft_calls(monkeypatch):
    """Replace the draft DOI creation, record its calls."""
    calls = []

    def draft_doi(self, metadata=None, **kwargs):
        calls.append(metadata)
        return "10.12345/67890"

    monkeypatch.setattr(DataCiteRESTClient, "draft_doi", draft_doi)
    return calls


@pytest.mark.django_db
def test_draft_transition_creates_a_doi(client, registrable_resource, user_with_permission, fake_datacite, draft_calls):
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "draft"))

    assert response.status_code == 302
    assert response.url == reverse("doimanager:datacite_manager", args=[registrable_resource.id])
    assert len(draft_calls) == 1
    datacite_resource = DataCiteResource.objects.get(resource=registrable_resource)
    assert datacite_resource.doi == "10.12345/67890"
    assert datacite_resource.state == DataCiteResource.State.DRAFT
    assert _messages(response) == ["DOI 10.12345/67890 is now draft."]


@pytest.mark.django_db
def test_transitions_require_post(client, registrable_resource, user_with_permission, fake_datacite, draft_calls):
    """Publishing cannot be undone; a link (GET) must never trigger it."""
    client.force_login(user_with_permission)

    response = client.get(_transition_url(registrable_resource, "draft"))

    assert response.status_code == 405
    assert draft_calls == []


@pytest.mark.django_db
def test_draft_is_refused_when_a_doi_is_stored(
    client, registrable_resource, user_with_permission, fake_datacite, draft_calls
):
    """A DOI unknown to the active instance (e.g. a PROD DOI on TEST) must not be replaced."""
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.57801/prod-doi")
    fake_datacite.queue(404, {"errors": [{"status": "404", "title": "Not found"}]})
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "draft"))

    assert response.status_code == 302
    assert "does not know it" in _messages(response)[0]
    assert draft_calls == []
    assert DataCiteResource.objects.get(resource=registrable_resource).doi == "10.57801/prod-doi"


@pytest.mark.django_db
def test_unknown_state_runs_no_transition(
    client, registrable_resource, user_with_permission, fake_datacite, draft_calls
):
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(503, text="Service Unavailable")
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "draft"))

    assert "could not be moved" in _messages(response)[0]
    assert draft_calls == []


@pytest.mark.django_db
def test_unsupported_transition_is_refused(client, registrable_resource, user_with_permission, fake_datacite):
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "findable"))

    assert "not supported" in _messages(response)[0]
    assert fake_datacite.calls == []


@pytest.mark.django_db
def test_manager_page_offers_nothing_on_an_unknown_state(
    client, registrable_resource, user_with_permission, fake_datacite
):
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(503, text="Service Unavailable")
    client.force_login(user_with_permission)

    response = client.get(reverse("doimanager:datacite_manager", args=[registrable_resource.id]))

    assert response.status_code == 200
    assert response.context["datacite_doi_state"] is None
    assert "Could not fetch the DOI state" in response.context["errors"][0]
    assert b"/transition/" not in response.content
    assert reverse("doimanager:datacite_push", args=[registrable_resource.id]).encode() not in response.content


@pytest.mark.django_db
def test_findable_doi_offers_a_metadata_update(client, registrable_resource, user_with_permission, fake_datacite):
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(200, {"data": {"attributes": {"state": "findable"}}})
    client.force_login(user_with_permission)

    response = client.get(reverse("doimanager:datacite_manager", args=[registrable_resource.id]))

    assert reverse("doimanager:datacite_push", args=[registrable_resource.id]).encode() in response.content
    # The page refreshes the stored state the landing page shows.
    assert DataCiteResource.objects.get(resource=registrable_resource).state == DataCiteResource.State.FINDABLE


@pytest.mark.django_db
def test_push_sends_the_metadata_and_keeps_the_state(client, registrable_resource, user_with_permission, fake_datacite):
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    fake_datacite.queue(200, {"data": {"attributes": {"state": "findable", "publicationYear": 2020}}})
    fake_datacite.queue(200, {"data": {"attributes": {}}})
    client.force_login(user_with_permission)

    response = client.post(reverse("doimanager:datacite_push", args=[registrable_resource.id]))

    assert response.status_code == 302
    put = fake_datacite.calls[1]
    assert put["method"] == "PUT"
    assert "event" not in put["body"]["data"]["attributes"]
    assert put["body"]["data"]["attributes"]["publicationYear"] == 2020
    assert _messages(response)[0].startswith("Metadata sent to DataCite; changed: ")


@pytest.mark.django_db
def test_push_needs_a_doi(client, registrable_resource, user_with_permission, fake_datacite):
    client.force_login(user_with_permission)

    response = client.post(reverse("doimanager:datacite_push", args=[registrable_resource.id]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_push_refuses_an_empty_doi(client, registrable_resource, user_with_permission, fake_datacite):
    DataCiteResource.objects.create(resource=registrable_resource, doi="")
    client.force_login(user_with_permission)

    response = client.post(reverse("doimanager:datacite_push", args=[registrable_resource.id]))

    assert response.status_code == 404
    assert fake_datacite.calls == []


# Without an active DataCite configuration: a message, no server error.


@pytest.mark.django_db
def test_manager_page_without_configuration(client, registrable_resource, user_with_permission):
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")
    client.force_login(user_with_permission)

    response = client.get(reverse("doimanager:datacite_manager", args=[registrable_resource.id]))

    assert response.status_code == 200
    assert b"No active DataCiteConfiguration found" in response.content


@pytest.mark.django_db
def test_transition_without_configuration(client, registrable_resource, user_with_permission):
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "draft"))

    assert response.status_code == 302
    assert "No active DataCiteConfiguration found" in _messages(response)[0]
    assert not DataCiteResource.objects.filter(resource=registrable_resource).exclude(doi=None).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("transition_to", ["registered", "findable"])
def test_resolvable_doi_needs_a_public_resource(
    client, registrable_resource, user_with_permission, fake_datacite, transition_to
):
    """A registered or findable DOI resolves to the landing page, which only exists for public resources."""
    DataCiteResource.objects.create(
        resource=registrable_resource, doi="10.12345/abc", state=DataCiteResource.State.DRAFT
    )
    fake_datacite.queue(200, {"data": {"attributes": {"state": "draft"}}})
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, transition_to))

    assert response.status_code == 302
    assert "is not public" in _messages(response)[0]
    assert [call["method"] for call in fake_datacite.calls] == ["GET"]
    assert DataCiteResource.objects.get(resource=registrable_resource).state == DataCiteResource.State.DRAFT


@pytest.mark.django_db
def test_public_resource_can_register_its_doi(client, registrable_resource, user_with_permission, fake_datacite):
    registrable_resource.is_public = True
    registrable_resource.save()
    DataCiteResource.objects.create(
        resource=registrable_resource, doi="10.12345/abc", state=DataCiteResource.State.DRAFT
    )
    fake_datacite.queue(200, {"data": {"attributes": {"state": "draft"}}})
    fake_datacite.queue(200, {"data": {"attributes": {"state": "registered"}}})
    client.force_login(user_with_permission)

    response = client.post(_transition_url(registrable_resource, "registered"))

    assert _messages(response) == ["DOI 10.12345/abc is now registered."]
    assert fake_datacite.calls[1]["body"]["data"]["attributes"]["event"] == "register"
    assert DataCiteResource.objects.get(resource=registrable_resource).state == DataCiteResource.State.REGISTERED


@pytest.mark.django_db
def test_a_registered_doi_is_told_to_the_curators_and_the_data_steward(
    client,
    registrable_resource,
    user_with_permission,
    fake_datacite,
    other_user,
    steward,
    settings,
    send_notifications,
    mailoutbox,
):
    settings.EMAIL_SUBJECT_PREFIX = ""
    registrable_resource.is_public = True
    registrable_resource.save()
    registrable_resource.curators.add(other_user, user_with_permission)
    DataCiteResource.objects.create(
        resource=registrable_resource, doi="10.12345/abc", state=DataCiteResource.State.DRAFT
    )
    fake_datacite.queue(200, {"data": {"attributes": {"state": "draft"}}})
    fake_datacite.queue(200, {"data": {"attributes": {"state": "registered"}}})
    client.force_login(user_with_permission)

    with send_notifications():
        client.post(_transition_url(registrable_resource, "registered"))

    # The administrator who registered it is a curator too: they know already.
    assert sorted(message.to[0] for message in mailoutbox) == ["other@example.org", "steward@example.org"]
    assert {message.subject for message in mailoutbox} == {"DOI registered: Crime in Context"}
    assert "https://doi.org/10.12345/abc\n" in mailoutbox[0].body
