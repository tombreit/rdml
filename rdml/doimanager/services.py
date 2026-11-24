# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Re-sending DOI metadata to DataCite, one DOI or all of them in a batch run.

A batch run never changes a DOI's state (draft, registered, findable); it only
replaces the metadata with what RDML holds now. Every run is recorded in

1. the run itself (status, counters, per-DOI log; downloadable in the admin),
2. django-auditlog (the run, and each DataCiteResource it updated),
3. the Django admin log of each research resource it updated (History page),
4. the datacite_history of each DOI (request and response, with the run ID),
5. the Python logger ``rdml.doimanager.services``.
"""

import logging
from dataclasses import asdict, dataclass, field

from auditlog.context import set_actor
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.sites.models import Site
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from .datacite.errors import DataCiteError, DataCiteForbiddenError, DataCiteUnauthorizedError, HttpError
from .datacite.rest_client import DataCiteRESTClient
from .metadata import build_datacite_attributes, preflight, resolve_publication_year
from .models import DataCiteBatchRun, DataCiteConfiguration, DataCiteResource
from .utils import get_citation_snippet

logger = logging.getLogger(__name__)

UPDATED = "updated"
WOULD_UPDATE = "would update"
UNCHANGED = "unchanged"
SKIPPED = "skipped"
FAILED = "failed"

# Site domains that must never end up in the landing page URL of a
# production DOI: a batch run would redirect every DOI there.
DEVELOPMENT_DOMAINS = {"example.com", "localhost", "127.0.0.1", "0.0.0.0", "testserver"}


class BatchAborted(Exception):
    """Continuing makes no sense, e.g. DataCite rejects the credentials."""


@dataclass
class ItemResult:
    doi: str
    resource: str
    status: str
    changed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    message: str = ""

    def as_log_line(self):
        timestamp = timezone.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        line = f"{timestamp}  {self.status.upper():<12} {self.doi}  {self.resource}"
        if self.changed:
            line += f"\n    changed: {', '.join(self.changed)}"
        if self.message:
            line += f"\n    {self.message}"
        for warning in self.warnings:
            line += f"\n    warning: {warning}"
        return line


def _normalize(value):
    """Comparable form of a DataCite value: empty values and keys dropped, numbers as text."""
    if isinstance(value, dict):
        normalized = {key: _normalize(item) for key, item in value.items()}
        return {key: item for key, item in normalized.items() if item is not None} or None
    if isinstance(value, list):
        return [_normalize(item) for item in value] or None
    if value in ("", None):
        return None
    if isinstance(value, int | float):
        return str(value)
    return value


def changed_keys(attributes, remote_attributes):
    """The attribute keys whose value differs between RDML and DataCite.

    Errs on the side of "changed": a value that only looks different (e.g.
    DataCite normalised a URI) just causes one more update.
    """
    changed = []
    for key, value in attributes.items():
        ours = _normalize(value)
        theirs = _normalize(remote_attributes.get(key))
        if key == "types" and theirs:
            # DataCite adds derived types (ris, bibtex, citeproc, schemaOrg).
            theirs = {type_key: item for type_key, item in theirs.items() if type_key in (ours or {})}
        if ours != theirs:
            changed.append(key)
    return changed


def _log_admin_change(actor, resource, message):
    """Record the change on the research resource's admin History page."""
    if actor is None or resource is None:
        return
    from ..research.models import ResearchResource

    # The admin shows the proxy model, and its History page filters by the
    # proxy's content type.
    LogEntry.objects.log_actions(
        user_id=actor.pk,
        queryset=ResearchResource.objects.filter(pk=resource.pk),
        action_flag=CHANGE,
        change_message=message,
    )


def push_resource(datacite_resource, *, client, actor=None, run=None, dry_run=False):
    """Send the current metadata of one DOI to DataCite without changing its state.

    :return: An :py:class:`ItemResult`. DataCite errors other than rejected
        credentials raise; the caller decides whether to continue.
    """
    doi = datacite_resource.doi
    resource = datacite_resource.resource
    result = ItemResult(doi=doi, resource=str(resource), status=SKIPPED)

    if resource is None:
        result.message = "No research resource is linked to this DOI."
        return result
    if not doi.startswith(f"{client.prefix}/"):
        result.message = (
            f"The prefix differs from the active DataCite configuration ({client.prefix}); "
            "the DOI belongs to another DataCite instance or repository."
        )
        return result

    try:
        remote_attributes = client.get_doi_record(doi, datacite_resource=datacite_resource)
    except (DataCiteUnauthorizedError, DataCiteForbiddenError) as e:
        raise BatchAborted(f"DataCite rejected the credentials: {e}") from e
    if remote_attributes is None:
        result.status = FAILED
        result.message = "The active DataCite instance does not know this DOI."
        return result
    # Observed, not sent: stored in dry runs, too.
    datacite_resource.record_state(remote_attributes.get("state"))

    stored_year = datacite_resource.publication_year
    publication_year = resolve_publication_year(datacite_resource, remote_attributes)
    attributes = build_datacite_attributes(resource, publication_year=publication_year)
    errors, result.warnings = preflight(attributes)
    if errors:
        result.status = FAILED
        result.message = " ".join(errors)
        return result

    result.changed = changed_keys(attributes, remote_attributes)
    update_fields = []
    if datacite_resource.publication_year != stored_year:
        update_fields.append("publication_year")

    if not result.changed:
        result.status = UNCHANGED
    elif dry_run:
        result.status = WOULD_UPDATE
    else:
        context = {"actor": str(actor) if actor else None}
        if run is not None:
            context["batch_run"] = str(run.pk)
        try:
            client.update_metadata(doi, attributes, datacite_resource=datacite_resource, context=context)
        except (DataCiteUnauthorizedError, DataCiteForbiddenError) as e:
            raise BatchAborted(f"DataCite rejected the credentials: {e}") from e
        result.status = UPDATED

        datacite_resource.last_pushed_at = timezone.now()
        datacite_resource.last_push_run = run
        update_fields += ["last_pushed_at", "last_push_run"]

        if remote_attributes.get("state") == "findable" and _is_production():
            # The citation changes with publisher or creators. Keep the stored
            # one if the citation service cannot be reached (empty result).
            citation_snippet = get_citation_snippet(doi)
            if citation_snippet:
                datacite_resource.citation_snippet = citation_snippet
                update_fields.append("citation_snippet")

        run_note = f" (batch run {run.pk})" if run is not None else ""
        _log_admin_change(
            actor, resource, f"DataCite metadata of {doi} re-sent{run_note}; changed: {', '.join(result.changed)}."
        )

    # In a dry run nothing else is stored, not even a newly frozen publicationYear.
    if update_fields and not dry_run:
        datacite_resource.save(update_fields=[*update_fields, "updated"])
    return result


def _is_production():
    configuration = DataCiteConfiguration.objects.filter(is_active=True).first()
    return (
        configuration is not None
        and configuration.datacite_instance == DataCiteConfiguration.DataCiteInstance.PRODUCTION
    )


def dois_with_metadata():
    """All DOIs RDML knows, in a stable order; drafts included, states are never changed."""
    return DataCiteResource.objects.exclude(doi__isnull=True).exclude(doi="").select_related("resource").order_by("doi")


def check_can_start():
    """Why a batch run cannot start now.

    :return: ``(errors, warnings)``; start only without errors.
    """
    errors = []
    warnings = []
    configuration = DataCiteConfiguration.objects.filter(is_active=True).first()
    if configuration is None:
        errors.append("There is no active DataCite configuration.")
    if DataCiteBatchRun.objects.active().exists():
        errors.append("Another batch run is queued or running.")

    domain = Site.objects.get_current().domain
    hostname = domain.split(":")[0].lower()
    if hostname in DEVELOPMENT_DOMAINS or hostname.endswith(".local"):
        message = (
            f"The site domain is '{domain}': every DOI would point to landing pages on it. "
            "Set the domain under Sites first."
        )
        if configuration and configuration.datacite_instance == DataCiteConfiguration.DataCiteInstance.PRODUCTION:
            errors.append(message)
        else:
            warnings.append(message)
    return errors, warnings


def create_run(*, actor, dry_run):
    """Create a queued run with a snapshot of the current configuration; call :py:func:`check_can_start` first."""
    configuration = DataCiteConfiguration.objects.get(is_active=True)
    # Attributed to the actor in the audit log also outside a request (CLI).
    with set_actor(actor):
        return DataCiteBatchRun.objects.create(
            started_by=actor,
            dry_run=dry_run,
            datacite_instance=configuration.datacite_instance,
            doi_prefix=configuration.doi_prefix,
            site_domain=Site.objects.get_current().domain,
        )


def _append(run, line):
    run.log = f"{run.log}{line}\n"


def _record(run, result):
    _append(run, result.as_log_line())
    run.results.append(asdict(result))
    counter = {UPDATED: "sent", WOULD_UPDATE: "sent", UNCHANGED: "unchanged", SKIPPED: "skipped"}.get(
        result.status, "failed"
    )
    setattr(run, counter, getattr(run, counter) + 1)
    run.save(update_fields=["log", "results", counter, "updated"])


def run_batch(run_id):
    """Process a queued :py:class:`DataCiteBatchRun`; runs in the Huey consumer."""
    run = DataCiteBatchRun.objects.select_related("started_by").get(pk=run_id)
    actor = run.started_by
    mode = "DRY RUN, nothing is sent to DataCite" if run.dry_run else "LIVE RUN"

    with set_actor(actor):
        run.status = DataCiteBatchRun.Status.RUNNING
        run.started_at = timezone.now()
        _append(run, f"{run.started_at:%Y-%m-%dT%H:%M:%SZ}  START        {mode}")
        # Only the fields set here, never overwrite what others store (e.g. task_id).
        run.save(update_fields=["status", "started_at", "log", "updated"])

        try:
            client = DataCiteRESTClient()
            if (client.prefix, DataCiteConfiguration.objects.get(is_active=True).datacite_instance) != (
                run.doi_prefix,
                run.datacite_instance,
            ):
                raise BatchAborted("The active DataCite configuration changed since the run was queued.")

            datacite_resources = list(dois_with_metadata())
            run.total = len(datacite_resources)
            run.save(update_fields=["total", "updated"])

            for datacite_resource in datacite_resources:
                try:
                    result = push_resource(datacite_resource, client=client, actor=actor, run=run, dry_run=run.dry_run)
                except BatchAborted:
                    raise
                except Exception as e:
                    logger.warning("Batch run %s: %s failed", run.pk, datacite_resource.doi, exc_info=True)
                    result = ItemResult(
                        doi=datacite_resource.doi,
                        resource=str(datacite_resource.resource),
                        status=FAILED,
                        message=f"{type(e).__name__}: {e}",
                    )
                _record(run, result)

            run.status = (
                DataCiteBatchRun.Status.COMPLETED_WITH_ERRORS if run.failed else DataCiteBatchRun.Status.SUCCEEDED
            )
        except Exception as e:
            logger.exception("Batch run %s aborted", run.pk)
            run.status = DataCiteBatchRun.Status.FAILED
            _append(run, f"{timezone.now():%Y-%m-%dT%H:%M:%SZ}  ABORTED      {e}")
        finally:
            run.finished_at = timezone.now()
            _append(run, f"{run.finished_at:%Y-%m-%dT%H:%M:%SZ}  END          {run.get_status_display()}")
            run.save(update_fields=["status", "finished_at", "log", "updated"])
    return run


def sync_states():
    """Store the current DataCite state of every DOI of the active configuration.

    Runs nightly in the task consumer, so landing pages show the state without
    asking DataCite. A DOI unknown to DataCite keeps its stored state.

    :return: ``(checked, changed, failed)``
    """
    try:
        client = DataCiteRESTClient()
    except ImproperlyConfigured as e:
        logger.warning("DOI state sync skipped: %s", e)
        return 0, 0, 0

    checked = changed = failed = 0
    for datacite_resource in dois_with_metadata().filter(doi__startswith=f"{client.prefix}/"):
        try:
            remote_attributes = client.get_doi_record(datacite_resource.doi)
        except (DataCiteUnauthorizedError, DataCiteForbiddenError) as e:
            logger.warning("DOI state sync stopped, DataCite rejected the credentials: %s", e)
            failed += 1
            break
        except (DataCiteError, HttpError) as e:
            logger.warning("DOI state sync: could not fetch %s: %s", datacite_resource.doi, e)
            failed += 1
            continue
        checked += 1
        if remote_attributes and datacite_resource.record_state(remote_attributes.get("state")):
            changed += 1

    logger.info("DOI state sync: %s checked, %s changed, %s failed", checked, changed, failed)
    return checked, changed, failed


def fail_interrupted_runs():
    """Mark runs that a stopped task consumer left running as failed.

    Called when the consumer starts. It runs a single worker, so no batch can be
    running at that moment. Queued runs stay queued: their tasks are still in
    the queue and run next.

    :return: The number of runs marked as failed.
    """
    interrupted = DataCiteBatchRun.objects.filter(status=DataCiteBatchRun.Status.RUNNING)
    for run in interrupted:
        run.status = DataCiteBatchRun.Status.FAILED
        run.finished_at = timezone.now()
        _append(run, f"{run.finished_at:%Y-%m-%dT%H:%M:%SZ}  ABORTED      Interrupted: the task consumer was stopped.")
        _append(run, f"{run.finished_at:%Y-%m-%dT%H:%M:%SZ}  END          {run.get_status_display()}")
        run.save(update_fields=["status", "finished_at", "log", "updated"])
        logger.warning("Batch run %s was interrupted: the task consumer was stopped", run.pk)
    return len(interrupted)


def render_log(run):
    """The downloadable log file of a run: configuration, per-DOI lines, summary."""
    updated_label = "would update" if run.dry_run else "updated"
    header = [
        f"DataCite batch run {run.pk}",
        f"Mode:            {'dry run (nothing sent to DataCite)' if run.dry_run else 'live run'}",
        f"Status:          {run.get_status_display()}",
        f"Started by:      {run.started_by or '-'}",
        f"Queued:          {run.created:%Y-%m-%d %H:%M:%S %Z}",
        f"Started:         {run.started_at:%Y-%m-%d %H:%M:%S %Z}" if run.started_at else "Started:         -",
        f"Finished:        {run.finished_at:%Y-%m-%d %H:%M:%S %Z}" if run.finished_at else "Finished:        -",
        f"DataCite:        {run.datacite_instance} instance, prefix {run.doi_prefix}",
        f"Site domain:     {run.site_domain}",
        (
            f"Summary:         {run.total} DOIs: {run.sent} {updated_label}, {run.unchanged} unchanged, "
            f"{run.skipped} skipped, {run.failed} failed"
        ),
        "",
    ]
    return "\n".join(header) + "\n" + run.log
