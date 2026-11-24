# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import contextlib
import io

import pytest
from auditlog.models import LogEntry as AuditLogEntry
from django.contrib.admin.models import CHANGE
from django.contrib.admin.models import LogEntry as AdminLogEntry
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.sites.models import Site
from django.core.management import call_command
from django.urls import reverse
from huey.contrib.djhuey import HUEY

from rdml.core import middleware
from rdml.doimanager import services, tasks
from rdml.doimanager.datacite.rest_client import DataCiteRESTClient
from rdml.doimanager.metadata import build_datacite_attributes
from rdml.doimanager.models import DataCiteBatchRun, DataCiteConfiguration, DataCiteResource
from rdml.research.models import ResearchResource


@pytest.fixture(autouse=True)
def allow_localhost(monkeypatch):
    monkeypatch.setattr(middleware, "ips_allowed", {"127.0.0.1"})
    monkeypatch.setattr(middleware, "ips_allowed_all", False)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture(autouse=True)
def huey_immediate():
    """Run tasks synchronously, as if the consumer picked them up at once."""
    previous = HUEY.immediate
    HUEY.immediate = True
    yield
    HUEY.immediate = previous


def _staff(django_user_model, email):
    user = django_user_model.objects.create_user(email=email, password="secret")
    user.is_staff = True
    user.save()
    return user


@pytest.fixture
def operator(db, django_user_model):
    user = _staff(django_user_model, "operator@example.org")
    user.user_permissions.add(Permission.objects.get(codename="run_datacite_batch"))
    return user


@pytest.fixture
def datacite_resource(registrable_resource):
    return DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc")


def _remote(datacite_resource, state="findable", publication_year=2020, **changes):
    """DataCite's record of a DOI: what RDML would send now, plus ``changes``."""
    attributes = build_datacite_attributes(datacite_resource.resource, publication_year=publication_year)
    attributes.update(state=state, doi=datacite_resource.doi, **changes)
    # DataCite adds derived types and empty defaults; they are no change.
    attributes["types"] = {**attributes["types"], "ris": "DATA", "schemaOrg": "Dataset"}
    attributes["sizes"] = []
    return {"data": {"attributes": attributes}}


# Change detection


def test_identical_metadata_is_unchanged():
    ours = {"titles": [{"lang": "en", "title": "T"}], "publicationYear": 2020, "contributors": []}
    theirs = {"titles": [{"lang": "en", "title": "T", "titleType": None}], "publicationYear": "2020"}

    assert services.changed_keys(ours, theirs) == []


def test_extra_data_at_datacite_is_a_change():
    """DataCite replaces lists as a whole: an affiliation only DataCite has would be removed."""
    ours = {"creators": [{"name": "A"}]}
    theirs = {"creators": [{"name": "A", "affiliation": [{"name": "Somewhere"}]}]}

    assert services.changed_keys(ours, theirs) == ["creators"]


# One DOI


@pytest.mark.django_db
def test_foreign_prefix_is_skipped(fake_datacite, registrable_resource):
    datacite_resource = DataCiteResource.objects.create(resource=registrable_resource, doi="10.57801/prod")

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient())

    assert result.status == services.SKIPPED
    assert "another DataCite instance" in result.message
    assert fake_datacite.calls == []


@pytest.mark.django_db
def test_doi_unknown_to_datacite_fails(fake_datacite, datacite_resource):
    fake_datacite.queue(404, {"errors": [{"status": "404", "title": "Not found"}]})

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient())

    assert result.status == services.FAILED


@pytest.mark.django_db
def test_unchanged_doi_is_not_sent_but_its_year_is_frozen(fake_datacite, datacite_resource):
    fake_datacite.queue(200, _remote(datacite_resource, publication_year=2020))

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient())

    assert result.status == services.UNCHANGED
    assert [call["method"] for call in fake_datacite.calls] == ["GET"]
    datacite_resource.refresh_from_db()
    assert datacite_resource.publication_year == 2020


@pytest.mark.django_db
def test_dry_run_sends_nothing_and_stores_only_the_state(fake_datacite, datacite_resource, operator):
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient(), actor=operator, dry_run=True)

    assert result.status == services.WOULD_UPDATE
    assert result.changed == ["publisher"]
    assert [call["method"] for call in fake_datacite.calls] == ["GET"]
    datacite_resource.refresh_from_db()
    assert datacite_resource.state == DataCiteResource.State.FINDABLE  # observed, not sent
    assert datacite_resource.publication_year is None
    assert datacite_resource.last_pushed_at is None
    assert not AdminLogEntry.objects.exists()


@pytest.mark.django_db
def test_changed_doi_is_sent_and_recorded_everywhere(fake_datacite, datacite_resource, operator):
    run = DataCiteBatchRun.objects.create(started_by=operator, dry_run=False)
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))
    fake_datacite.queue(200, {"data": {"attributes": {}}})

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient(), actor=operator, run=run)

    assert result.status == services.UPDATED
    put = fake_datacite.calls[1]
    assert put["method"] == "PUT"
    assert "event" not in put["body"]["data"]["attributes"]
    assert put["body"]["data"]["attributes"]["publisher"]["publisherIdentifier"] == "https://ror.org/04a8rd767"
    assert put["body"]["data"]["attributes"]["publicationYear"] == 2020  # frozen, not today's year

    datacite_resource.refresh_from_db()
    assert datacite_resource.last_push_run == run
    assert datacite_resource.last_pushed_at is not None
    # datacite_history
    assert datacite_resource.datacite_history[-1]["batch_run"] == str(run.pk)
    # Admin history of the research resource (proxy content type)
    admin_entry = AdminLogEntry.objects.get()
    assert admin_entry.content_type == ContentType.objects.get_for_model(ResearchResource, for_concrete_model=False)
    assert admin_entry.action_flag == CHANGE
    assert admin_entry.user == operator
    assert str(run.pk) in admin_entry.change_message


@pytest.fixture
def production(datacite_configuration):
    datacite_configuration.datacite_instance = DataCiteConfiguration.DataCiteInstance.PRODUCTION
    datacite_configuration.save()


@pytest.mark.django_db
@pytest.mark.parametrize(("fetched", "expected"), [("New citation.", "New citation."), ("", "Old citation.")])
def test_citation_is_refreshed_unless_the_service_fails(
    monkeypatch, fake_datacite, production, datacite_resource, fetched, expected
):
    datacite_resource.citation_snippet = "Old citation."
    datacite_resource.save()
    monkeypatch.setattr(services, "get_citation_snippet", lambda doi: fetched)
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))
    fake_datacite.queue(200, {"data": {"attributes": {}}})

    result = services.push_resource(datacite_resource, client=DataCiteRESTClient())

    assert result.status == services.UPDATED
    datacite_resource.refresh_from_db()
    assert datacite_resource.citation_snippet == expected


@pytest.mark.django_db
def test_rejected_credentials_abort(fake_datacite, datacite_resource):
    fake_datacite.queue(401, {"errors": [{"status": "401", "title": "Bad credentials"}]})

    with pytest.raises(services.BatchAborted):
        services.push_resource(datacite_resource, client=DataCiteRESTClient())


# Whole runs


@pytest.mark.django_db
def test_run_continues_after_failures_and_records_everything(fake_datacite, datacite_resource, operator, mpi_csl):
    from rdml.research.models import Resource

    other = Resource.objects.create(title_en="Other", slug="other", language="en", publisher=mpi_csl)
    DataCiteResource.objects.create(resource=other, doi="10.57801/prod")  # foreign prefix: skipped
    broken = Resource.objects.create(title_en="Broken", slug="broken", language="en", publisher=mpi_csl)
    DataCiteResource.objects.create(resource=broken, doi="10.12345/zzz")  # DataCite error: failed
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))  # 10.12345/abc
    fake_datacite.queue(200, {"data": {"attributes": {}}})
    fake_datacite.queue(503, text="Service Unavailable")  # 10.12345/zzz

    run = services.create_run(actor=operator, dry_run=False)
    run = services.run_batch(run.pk)

    assert run.status == DataCiteBatchRun.Status.COMPLETED_WITH_ERRORS
    assert (run.total, run.sent, run.unchanged, run.skipped, run.failed) == (3, 1, 0, 1, 1)
    assert [result["status"] for result in run.results] == ["updated", "failed", "skipped"]

    log = services.render_log(run)
    assert "live run" in log
    assert "UPDATED      10.12345/abc" in log
    assert "changed: publisher" in log
    assert "DataCiteServerError" in log

    # django-auditlog: the run, and the DOI record it updated, with the actor
    run_entries = AuditLogEntry.objects.get_for_object(run)
    assert {entry.actor for entry in run_entries} == {operator}
    assert "finished_at" in run_entries.first().changes_dict
    record_entry = AuditLogEntry.objects.get_for_object(datacite_resource).first()
    assert record_entry.actor == operator
    assert "last_pushed_at" in record_entry.changes_dict


@pytest.mark.django_db
def test_rejected_credentials_fail_the_run(fake_datacite, datacite_resource, operator):
    fake_datacite.queue(401, {"errors": [{"status": "401", "title": "Bad credentials"}]})

    run = services.run_batch(services.create_run(actor=operator, dry_run=False).pk)

    assert run.status == DataCiteBatchRun.Status.FAILED
    assert "rejected the credentials" in run.log


# Guards


@pytest.mark.django_db
def test_consumer_start_fails_interrupted_runs(operator):
    statuses = DataCiteBatchRun.Status
    interrupted = DataCiteBatchRun.objects.create(started_by=operator, status=statuses.RUNNING)
    queued = DataCiteBatchRun.objects.create(started_by=operator, status=statuses.QUEUED)
    finished = DataCiteBatchRun.objects.create(started_by=operator, status=statuses.SUCCEEDED)

    tasks.fail_interrupted_runs()

    interrupted.refresh_from_db()
    assert interrupted.status == statuses.FAILED
    assert interrupted.finished_at is not None
    assert "Interrupted: the task consumer was stopped." in interrupted.log
    assert not DataCiteBatchRun.objects.filter(pk=interrupted.pk).active().exists()
    # Queued runs are still in the task queue and run next.
    assert DataCiteBatchRun.objects.get(pk=queued.pk).status == statuses.QUEUED
    assert DataCiteBatchRun.objects.get(pk=finished.pk).status == statuses.SUCCEEDED


@pytest.mark.django_db
def test_task_id_is_stored_before_the_task_runs(monkeypatch, operator, datacite_configuration):
    run = services.create_run(actor=operator, dry_run=True)
    seen = []
    monkeypatch.setattr(
        services, "run_batch", lambda run_id: seen.append(DataCiteBatchRun.objects.get(pk=run_id).task_id)
    )

    tasks.enqueue_batch(run)

    run.refresh_from_db()
    assert run.task_id
    assert seen == [run.task_id]


@pytest.mark.django_db
def test_run_keeps_what_others_store_meanwhile(monkeypatch, fake_datacite, operator):
    run = services.create_run(actor=operator, dry_run=True)
    real_set_actor = services.set_actor

    @contextlib.contextmanager
    def set_actor_while_task_id_is_stored(actor):
        # Another process stores the task ID after run_batch() loaded the run.
        DataCiteBatchRun.objects.filter(pk=run.pk).update(task_id="task-123")
        with real_set_actor(actor):
            yield

    monkeypatch.setattr(services, "set_actor", set_actor_while_task_id_is_stored)

    services.run_batch(run.pk)

    run.refresh_from_db()
    assert run.status == DataCiteBatchRun.Status.SUCCEEDED
    assert run.task_id == "task-123"


@pytest.mark.django_db
def test_only_one_run_at_a_time(datacite_configuration, operator):
    DataCiteBatchRun.objects.create(started_by=operator, status=DataCiteBatchRun.Status.RUNNING)

    errors, _warnings = services.check_can_start()

    assert "Another batch run is queued or running." in errors


@pytest.mark.django_db
def test_production_refuses_a_development_site_domain(datacite_configuration):
    datacite_configuration.datacite_instance = DataCiteConfiguration.DataCiteInstance.PRODUCTION
    datacite_configuration.save()

    errors, _warnings = services.check_can_start()

    assert any("example.com" in error for error in errors)


@pytest.mark.django_db
def test_test_instance_only_warns_about_the_site_domain(datacite_configuration):
    errors, warnings = services.check_can_start()

    assert errors == []
    assert any("example.com" in warning for warning in warnings)


# Admin


START_URL = "admin:doimanager_datacitebatchrun_start"


@pytest.mark.django_db
def test_start_page_requires_the_permission(client, django_user_model, datacite_configuration):
    staff = _staff(django_user_model, "staff@example.org")
    client.force_login(staff)

    assert client.get(reverse(START_URL)).status_code == 403
    assert client.post(reverse(START_URL), {"dry_run": "on"}).status_code == 403
    assert not DataCiteBatchRun.objects.exists()


@pytest.mark.django_db
def test_log_download_requires_the_permission(client, django_user_model, operator):
    run = DataCiteBatchRun.objects.create(started_by=operator, status=DataCiteBatchRun.Status.SUCCEEDED)
    client.force_login(_staff(django_user_model, "staff@example.org"))

    response = client.get(reverse("admin:doimanager_datacitebatchrun_log", args=[run.pk]))

    assert response.status_code == 403


@pytest.mark.django_db
def test_start_page_shows_what_the_run_will_use(client, operator, datacite_resource, datacite_configuration):
    client.force_login(operator)

    response = client.get(reverse(START_URL))

    assert response.status_code == 200
    assert response.context["matching_count"] == 1
    assert response.context["form"]["dry_run"].value() is True
    assert b"TEST" in response.content


@pytest.mark.django_db
def test_starting_a_dry_run_from_the_admin(client, operator, fake_datacite, datacite_resource):
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))
    client.force_login(operator)

    response = client.post(reverse(START_URL), {"dry_run": "on"})

    run = DataCiteBatchRun.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("admin:doimanager_datacitebatchrun_change", args=[run.pk])
    assert run.dry_run
    assert run.status == DataCiteBatchRun.Status.SUCCEEDED
    assert run.sent == 1
    assert [call["method"] for call in fake_datacite.calls] == ["GET"]

    detail = client.get(response.url)
    assert detail.status_code == 200
    assert b"Download log" in detail.content

    download = client.get(reverse("admin:doimanager_datacitebatchrun_log", args=[run.pk]))
    assert download["Content-Disposition"].startswith('attachment; filename="datacite-batch-')
    assert download["Content-Disposition"].endswith('-dry.log"')
    assert b"WOULD UPDATE" in download.content


@pytest.mark.django_db
def test_no_run_is_started_while_another_is_active(client, operator, datacite_configuration):
    DataCiteBatchRun.objects.create(started_by=operator, status=DataCiteBatchRun.Status.QUEUED)
    client.force_login(operator)

    response = client.post(reverse(START_URL), {"dry_run": "on"})

    assert response.status_code == 200
    assert DataCiteBatchRun.objects.count() == 1


@pytest.mark.django_db
def test_changelists_link_to_the_start_page(client, operator, datacite_configuration):
    operator.user_permissions.add(Permission.objects.get(codename="view_dataciteresource"))
    client.force_login(operator)

    for changelist in ("admin:doimanager_datacitebatchrun_changelist", "admin:doimanager_dataciteresource_changelist"):
        response = client.get(reverse(changelist))
        assert response.status_code == 200
        assert reverse(START_URL).encode() in response.content


# Command line


@pytest.mark.django_db
def test_command_defaults_to_a_dry_run(fake_datacite, datacite_resource, operator):
    Site.objects.update(domain="rd.example.org")
    fake_datacite.queue(200, _remote(datacite_resource, publisher={"name": "csl.mpg.de"}))
    stdout = io.StringIO()

    call_command("datacite_push_metadata", user=operator.email, stdout=stdout, stderr=io.StringIO())

    assert "dry run" in stdout.getvalue()
    assert "WOULD UPDATE" in stdout.getvalue()
    assert DataCiteBatchRun.objects.get().started_by == operator
    assert [call["method"] for call in fake_datacite.calls] == ["GET"]
