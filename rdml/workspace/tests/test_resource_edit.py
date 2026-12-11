# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime
import uuid
from types import SimpleNamespace

import pytest
from auditlog.models import LogEntry
from django.contrib.auth.models import Permission
from django.urls import URLPattern, resolve, reverse

from rdml.classification.models import CVClassificationKeyword, CVGeographicArea
from rdml.core import decorators
from rdml.doimanager.models import DataCiteResource
from rdml.organization.models import Organization
from rdml.research.models import CreatorPerson, FileInfo, RelatedResource, ResearchResource
from rdml.ui.sections import Section
from rdml.workspace import urls as workspace_urls
from rdml.workspace.forms import CreatorFormSet, FileFormSet, ResourceAdminEditForm, ResourceEditForm
from rdml.workspace.resources import RESOURCE_SECTIONS

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage", "no_linkcheck")]


def edit_url(resource, query=""):
    return reverse("workspace:resource_edit", args=[resource.pk]) + query


def history_url(resource):
    return reverse("workspace:resource_history", args=[resource.pk])


def post_data(resource, form_class=ResourceEditForm, **changes):
    """The POST data of the unchanged edit page, plus ``changes``."""
    data = {}
    form = form_class(instance=resource)
    for name in form.fields:
        value = form[name].value()
        data[name] = [str(v) for v in value] if isinstance(value, list) else ("" if value is None else str(value))
    for prefix, formset_class in {"creators": CreatorFormSet, "files": FileFormSet}.items():
        formset = formset_class(instance=resource, prefix=prefix)
        data.update(
            {
                f"{prefix}-TOTAL_FORMS": str(formset.total_form_count()),
                f"{prefix}-INITIAL_FORMS": str(formset.initial_form_count()),
            }
        )
        for row_form in formset.forms:
            for name in row_form.fields:
                value = row_form[name].value()
                if value not in (None, False):
                    data[row_form.add_prefix(name)] = str(value)
    data.update(changes)
    return data


@pytest.fixture
def admin(django_user_model):
    """A user with the admin's change permission, curator of nothing."""
    user = django_user_model.objects.create_user(email="admin@example.org", password="secret")
    user.is_staff = True
    user.save()
    user.user_permissions.add(Permission.objects.get(codename="change_researchresource"))
    return user


@pytest.fixture
def superuser(django_user_model):
    user = django_user_model.objects.create_user(email="root@example.org", password="secret")
    user.is_staff = user.is_superuser = True
    user.save()
    return user


@pytest.fixture
def curator_client(client, curator):
    client.force_login(curator)
    return client


# Access


@pytest.mark.parametrize("url", [edit_url, history_url])
def test_anonymous_users_are_sent_to_the_login(client, resource, url):
    response = client.get(url(resource))

    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


@pytest.mark.parametrize("url", [edit_url, history_url])
def test_other_users_get_a_404(client, other_user, resource, url):
    client.force_login(other_user)

    assert client.get(url(resource)).status_code == 404


@pytest.mark.parametrize("url", [edit_url, history_url])
def test_curators_open_their_resource(curator_client, resource, url):
    response = curator_client.get(url(resource))

    assert response.status_code == 200
    assert b"You are not one of its curators" not in response.content


@pytest.mark.parametrize("user_fixture", ["admin", "superuser"])
def test_admins_open_every_resource_with_a_note(client, resource, request, user_fixture):
    client.force_login(request.getfixturevalue(user_fixture))
    response = client.get(edit_url(resource))

    assert response.status_code == 200
    assert b"You can edit this resource as an administrator" in response.content
    assert client.get(history_url(resource)).status_code == 200


def test_blocked_ips_get_a_403(curator_client, resource, deny_all_ips):
    assert curator_client.get(edit_url(resource)).status_code == 403


def test_unknown_resources_are_a_404(curator_client):
    assert curator_client.get(reverse("workspace:resource_edit", args=[uuid.uuid4()])).status_code == 404


def test_every_resource_view_checks_access_through_editable_resource():
    for pattern in workspace_urls.urlpatterns:
        assert isinstance(pattern, URLPattern)
        if "<uuid:pk>" in str(pattern.pattern):
            assert getattr(pattern.callback, "checks_resource_access", False), pattern.name
        elif pattern.name.startswith("notification"):
            # The user's own notifications only (own_notifications).
            assert getattr(pattern.callback, "checks_notification_access", False), pattern.name
        elif pattern.name != "home":
            assert getattr(pattern.callback, "checks_permission", False), pattern.name


def test_workspace_urls_live_under_workspace_and_leave_the_landing_page(resource):
    for pattern in workspace_urls.urlpatterns:
        kwargs = {name: "x" if name == "name" else resource.pk for name in pattern.pattern.converters}
        url = reverse(f"workspace:{pattern.name}", kwargs=kwargs)
        assert url.startswith("/workspace/")
    assert resolve(f"/resource/{resource.pk}/").view_name == "doiresolver:landing-page"


# CSP


def test_edit_and_history_pages_enforce_the_csp(curator_client, resource, settings):
    settings.DEBUG = False
    for url in (edit_url(resource), history_url(resource)):
        response = curator_client.get(url)
        assert "'nonce-" in response.headers["Content-Security-Policy"]
        assert "Content-Security-Policy-Report-Only" not in response.headers
        assert "no-cache" in response.headers["Cache-Control"]


def test_no_csp_header_in_debug(curator_client, resource, monkeypatch):
    # Only what enforce_csp reads: a DEBUG request would need the debug toolbar's URLs.
    monkeypatch.setattr(decorators, "settings", SimpleNamespace(DEBUG=True))

    assert "Content-Security-Policy" not in curator_client.get(edit_url(resource)).headers


# Saving


def test_save_round_trip_with_rows_and_audit_log(curator_client, curator, resource, person):
    keyword = CVClassificationKeyword.objects.create(name_en="Crime", slug="crime")
    file = FileInfo.objects.create(resource=resource, filename="data.dta")
    data = post_data(
        resource,
        abstract_en="What the study is about.",
        keywords=[str(keyword.pk)],
        open="description",
        **{
            "creators-TOTAL_FORMS": "1",
            "creators-0-person": str(person.pk),
            "files-0-DELETE": "on",
        },
    )

    response = curator_client.post(edit_url(resource), data)

    assert response.status_code == 302, response.context and response.context["form"].errors
    assert response.url == edit_url(resource, "?open=description")
    resource.refresh_from_db()
    assert resource.abstract_en == "What the study is about."
    assert list(resource.keywords.all()) == [keyword]
    assert [creator.person for creator in resource.creatorperson_set.all()] == [person]
    assert not FileInfo.objects.filter(pk=file.pk).exists()

    entries = LogEntry.objects.filter(actor=curator)
    assert entries.filter(object_pk=str(resource.pk)).exists()
    assert entries.filter(content_type__model="creatorperson", additional_data__resource=str(resource.pk)).exists()
    assert entries.filter(content_type__model="fileinfo", action=LogEntry.Action.DELETE).exists()
    history = curator_client.get(history_url(resource)).content.decode()
    assert "Removed file information data.dta" in history
    assert "Cleo Curator" in history


def test_read_only_fields_and_unknown_formsets_are_ignored(curator_client, resource, other_user):
    data = post_data(
        resource,
        is_public="on",
        slug="taken-over",
        curators=[str(other_user.pk)],
        **{
            "relatedresource_set-TOTAL_FORMS": "1",
            "relatedresource_set-INITIAL_FORMS": "0",
            "relatedresource_set-0-child_resource": str(resource.pk),
        },
    )

    assert curator_client.post(edit_url(resource), data).status_code == 302
    resource.refresh_from_db()
    assert (resource.is_public, resource.slug) == (False, "resource")
    assert other_user not in resource.curators.all()
    assert not RelatedResource.objects.exists()


def test_rows_of_other_resources_are_never_changed(curator_client, resource, person, publisher):
    other = ResearchResource.objects.create(title_en="Other", slug="other", publisher=publisher)
    foreign = CreatorPerson.objects.create(resource=other, person=person, datacite_contributor_type="ContactPerson")
    data = post_data(
        resource,
        **{
            "creators-TOTAL_FORMS": "1",
            "creators-0-id": str(foreign.pk),
            "creators-0-person": str(person.pk),
            "creators-0-contribution_start_date": "2020-01-01",
        },
    )

    curator_client.post(edit_url(resource), data)

    foreign.refresh_from_db()
    assert (foreign.resource, foreign.contribution_start_date) == (other, None)


def test_tampered_lookup_ids_are_a_field_error(curator_client, resource):
    CVGeographicArea.objects.create(country_code="DE", country_name="Germany")
    response = curator_client.post(edit_url(resource), post_data(resource, cv_geographic_areas=["not-a-uuid"]))

    assert response.status_code == 200
    assert "cv_geographic_areas" in response.context["form"].errors


def test_a_findable_doi_keeps_the_resource_public(curator_client, resource):
    """Pitfall 1: the error concerns is_public, which is not a form field."""
    DataCiteResource.objects.filter(resource=resource).update(doi="10.12345/abc", state="findable")

    response = curator_client.post(edit_url(resource), post_data(resource))

    assert response.status_code == 200
    assert "so the resource must stay public" in response.content.decode()
    publication = next(section for section in response.context["sections"] if section.id == "publication")
    assert publication.error_count == 1
    assert publication.is_open


def test_errors_open_their_section(curator_client, resource):
    response = curator_client.post(
        edit_url(resource, "?open=legal"),
        post_data(resource, date_start="2020-01-01", date_completed="2019-01-01", open="legal"),
    )

    assert response.status_code == 200
    html = response.content.decode()
    assert 'id="basics" data-section data-state="error" open' in html
    assert "The start date cannot be later than the end date." in html
    assert "Not saved." in html
    assert 'name="open" value="basics,legal"' in html


# Page parts


def test_sidebar_links_the_public_page_and_the_history(curator_client, resource):
    html = curator_client.get(edit_url(resource)).content.decode()

    landing_page = reverse("doiresolver:landing-page", args=[resource.pk])
    assert f'href="{landing_page}"' not in html  # not public yet
    assert f'href="{history_url(resource)}"' in html
    assert 'href="/docs/onboarding.html"' in html
    assert '<progress class="ui-progress__bar" value="0" max="8"' in html

    resource.is_public = True
    resource.save()
    html = curator_client.get(edit_url(resource)).content.decode()
    assert f'<i class="fa-solid fa-globe" aria-hidden="true"></i> <a href="{landing_page}">Public</a>' in html


def test_dates_are_entered_and_shown_as_iso(curator_client, resource):
    resource.date_start = datetime.date(2020, 1, 2)
    resource.save()
    html = curator_client.get(edit_url(resource)).content.decode()

    assert 'name="date_start" value="2020-01-02" placeholder="YYYY-MM-DD"' in html
    assert 'src="/static/img/doi-logo.svg"' in html  # the DOI marker

    curator_client.post(edit_url(resource), post_data(resource, date_start="2021-03-04"))
    history = curator_client.get(history_url(resource)).content.decode()
    assert "<td>2020-01-02</td><td>2021-03-04</td>" in history


def test_only_an_invalid_post_marks_the_form_unsaved(curator_client, resource):
    assert "data-unsaved" not in curator_client.get(edit_url(resource)).content.decode()

    response = curator_client.post(edit_url(resource), post_data(resource, title_en=""))

    assert "data-edit-form data-unsaved" in response.content.decode()


# Open sections


def test_open_parameter_is_whitelisted(curator_client, resource):
    html = curator_client.get(edit_url(resource, "?open=methods,legal,bogus")).content.decode()

    assert 'id="methods" data-section data-state="complete" open' in html
    assert 'id="legal" data-section data-state="open" open' in html
    assert 'id="basics" data-section data-state="open">' in html
    assert 'name="open" value="methods,legal"' in html
    assert "bogus" not in html


def test_without_open_parameter_basics_is_open(curator_client, resource):
    html = curator_client.get(edit_url(resource)).content.decode()

    assert 'id="basics" data-section data-state="open" open' in html


def test_saving_keeps_open_sections_and_the_anchor(curator_client, resource):
    response = curator_client.post(edit_url(resource), post_data(resource, open="methods,bogus", anchor="methods"))

    assert response.url == edit_url(resource, "?open=methods#methods")


def test_anchor_is_whitelisted(curator_client, resource):
    response = curator_client.post(edit_url(resource), post_data(resource, anchor='x"><script>'))

    assert response.url == edit_url(resource)


# Notices


def notices_of(response, section_id):
    section = next(section for section in response.context["sections"] if section.id == section_id)
    return [notice.message for notice in section.notices]


def test_notices_for_missing_metadata(curator_client, resource, person):
    Organization.objects.filter(pk=person.organization_id).update(ror_id="")
    resource.datacite_resource_type = ""
    resource.save()

    response = curator_client.get(edit_url(resource))

    assert "Abstract (English) is not set yet." in notices_of(response, "description")
    assert "A DOI needs at least one creator." in notices_of(response, "creators")
    assert "A DOI needs the resource type, e.g. “Survey data”." in notices_of(response, "publication")
    assert (
        "Publisher 'Publisher' has no ROR ID. Ask the Research Data Management administrators to add it."
        in notices_of(response, "basics")
    )

    CreatorPerson.objects.create(resource=resource, person=person)
    response = curator_client.get(edit_url(resource))
    assert "Creator 'Example, Ada' has no affiliation with a ROR ID." in notices_of(response, "creators")


# Sections and markers


# Resource fields the workspace never edits, with the reason.
NOT_IN_THE_WORKSPACE = {
    "is_public": "admins publish (read-only in the publication section)",
    "slug": "admins set it (ResourceAdminEditForm; read-only for curators)",
    "curators": "admins assign curators (ResourceAdminEditForm; read-only for curators)",
    "creators": "edited as rows: the creators section",
    "contributors": "not part of the workspace yet",
    "child_resources": "related resources stay admin-only for now",
}


def test_every_resource_field_is_in_one_section_or_excluded_on_purpose():
    model_fields = {
        field.name
        for field in [*ResearchResource._meta.concrete_fields, *ResearchResource._meta.many_to_many]
        if field.editable and not field.primary_key
    }
    section_names = [
        name
        for section in RESOURCE_SECTIONS
        if isinstance(section, Section)
        for entry in section.fields
        for name in (entry if isinstance(entry, tuple) else (entry,))
    ]
    form_fields = set(ResourceEditForm.base_fields)

    assert len(section_names) == len(set(section_names)), "a field is in two sections"
    assert form_fields <= set(section_names)
    assert model_fields == form_fields | set(NOT_IN_THE_WORKSPACE)
    assert set(ResourceAdminEditForm.base_fields) == form_fields | {"slug", "curators"}
    assert {"slug", "curators"} <= set(section_names)


def markers_of(response, name):
    for section in response.context["sections"]:
        for row in section.rows:
            for item in row:
                if getattr(item, "name", None) == name:
                    return [marker.label for marker in item.markers]
    raise AssertionError(f"{name} not shown")


def test_markers_tell_public_and_doi_fields(curator_client, resource):
    response = curator_client.get(edit_url(resource))

    assert markers_of(response, "title_en") == ["Public once published", "DOI"]
    assert markers_of(response, "language") == ["DOI"]
    assert markers_of(response, "sample_size") == []
    assert "ui-marker--public" in response.content.decode()

    resource.is_public = True
    resource.save()
    assert markers_of(curator_client.get(edit_url(resource)), "title_en") == ["Public", "DOI"]


# Administrators: identifier and curators


def test_admins_change_the_identifier_and_the_curators(client, admin, resource, curator, other_user, directory):
    directory["nia.neu@example.org"] = {"first_name": "Nia", "last_name": "Neu"}
    client.force_login(admin)
    data = post_data(
        resource,
        form_class=ResourceAdminEditForm,
        slug="renamed",
        curators=[str(other_user.pk), "nia.neu@example.org"],
    )

    response = client.post(edit_url(resource), data)

    assert response.status_code == 302, response.context and response.context["form"].errors
    resource.refresh_from_db()
    assert resource.slug == "renamed"
    assert {user.email for user in resource.curators.all()} == {"other@example.org", "nia.neu@example.org"}
    assert LogEntry.objects.filter(object_pk=str(resource.pk), actor=admin, changes__has_key="curators").exists()


def test_new_curators_are_told_once(client, admin, resource, curator, other_user, send_notifications, mailoutbox):
    client.force_login(admin)
    data = post_data(resource, form_class=ResourceAdminEditForm, curators=[str(curator.pk), str(other_user.pk)])

    with send_notifications():
        client.post(edit_url(resource), data)
        client.post(edit_url(resource), data)  # saved again: nobody new

    assert [(message.to, message.extra_headers["X-RDML-Notification"]) for message in mailoutbox] == [
        (["other@example.org"], "curator_added")
    ]


def test_curators_saving_their_record_notify_nobody(curator_client, resource, send_notifications, mailoutbox):
    with send_notifications():
        curator_client.post(edit_url(resource), post_data(resource, title_en="Changed"))

    assert mailoutbox == []


@pytest.mark.parametrize(("change", "told"), [({"title_en": "Renamed"}, True), ({"website": "https://x.org"}, False)])
def test_changing_doi_fields_of_a_findable_doi_tells_the_data_steward(
    curator_client, resource, steward, send_notifications, mailoutbox, change, told
):
    ResearchResource.objects.filter(pk=resource.pk).update(is_public=True)  # a findable DOI needs it
    resource.refresh_from_db()
    DataCiteResource.objects.filter(resource=resource).update(doi="10.12345/abc", state="findable")

    with send_notifications():
        response = curator_client.post(edit_url(resource), post_data(resource, **change))

    assert response.status_code == 302, response.context and response.context["form"].errors

    sent = [(message.to, message.extra_headers["X-RDML-Notification"]) for message in mailoutbox]
    assert sent == ([(["steward@example.org"], "doi_metadata_outdated")] if told else [])
    if told:
        assert "  Changed:   Title (English)\n" in mailoutbox[0].body


def test_admins_get_the_curators_field_curators_see_the_names(client, admin, curator, resource):
    client.force_login(admin)
    admin_html = client.get(edit_url(resource)).content.decode()
    client.force_login(curator)
    response = client.get(edit_url(resource))

    assert 'name="curators"' in admin_html
    assert f'data-lookup-url="{reverse("workspace:curator_lookup")}"' in admin_html
    assert 'name="slug"' in admin_html
    html = response.content.decode()
    assert 'name="curators"' not in html
    assert 'name="slug"' not in html
    curators = next(section for section in response.context["sections"] if section.id == "curators")
    assert curators.rows[0][0].value == "Cleo Curator"
