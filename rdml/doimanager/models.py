# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime
import logging
import urllib.parse
from typing import NamedTuple

from auditlog.models import AuditlogHistoryField
from auditlog.registry import auditlog
from django.conf import settings
from django.db import models
from django.db.models import CASCADE, ProtectedError, Q
from django.utils import timezone

from ..core.models import TimeStampedBaseModel, UUIDBaseModel
from .datacite import vocabularies
from .utils import citation_snippet_html

logger = logging.getLogger(__name__)


# Model choices whose labels are the DataCite terms, e.g. "BookChapter".
DataCiteResourceTypeGeneral = models.TextChoices(
    "DataCiteResourceTypeGeneral",
    [(value, (value, value)) for value in vocabularies.RESOURCE_TYPES_GENERAL],
)

DataCiteContributorType = models.TextChoices(
    "ContributorType",
    [(value, (value, value)) for value in vocabularies.CONTRIBUTOR_TYPES],
)


def keep_resource_with_doi(collector, field, sub_objs, using):
    """``on_delete`` of :py:attr:`DataCiteResource.resource`.

    A DOI that left *draft* resolves to the resource's landing page and cannot
    be deleted at DataCite: its resource stays (``ProtectedError``; the admin's
    delete page lists the DOI as protected). So does a DOI of unknown state.
    Without a DOI, or with a draft, the record goes with its resource; a draft
    stays at DataCite, where it can be deleted.
    """
    protected = [obj for obj in sub_objs if obj.doi and obj.state != DataCiteResource.State.DRAFT]
    if protected:
        raise ProtectedError(
            "The resource has a registered or findable DOI, which must keep resolving to its landing page.",
            set(protected),
        )
    CASCADE(collector, field, sub_objs, using)


class DataCiteResource(TimeStampedBaseModel, UUIDBaseModel):
    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        REGISTERED = "registered", "Registered"
        FINDABLE = "findable", "Findable"

    DOI_TRANSITIONS = {
        "unset": ["draft"],
        "draft": ["registered", "findable"],
        "registered": ["findable"],
        # "findable": ["registered"],  # We will not support this transition
        "findable": [],
    }

    resource = models.OneToOneField(
        "research.Resource",
        blank=False,
        null=True,
        on_delete=keep_resource_with_doi,
    )
    doi = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        unique=True,
        verbose_name="DOI",
    )

    state = models.CharField(
        max_length=16,
        choices=State.choices,
        blank=True,
        verbose_name="DOI state",
        help_text="Last known DOI state at DataCite (empty: unknown). Shown on the landing page; "
        "updated whenever RDML talks to DataCite about this DOI, and every night.",
    )
    publication_year = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        help_text="DataCite publicationYear, fixed once the DOI is registered or findable. "
        "Taken from DataCite for DOIs registered before RDML stored it.",
    )
    last_pushed_at = models.DateTimeField(
        blank=True,
        null=True,
        help_text="When RDML last sent this DOI's metadata to DataCite in a batch run.",
    )
    last_push_run = models.ForeignKey(
        "doimanager.DataCiteBatchRun",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The batch run that last sent this DOI's metadata to DataCite.",
    )

    # DataCite fields
    citation_snippet = models.TextField(
        blank=True,
    )
    datacite_history = models.JSONField(
        blank=True,
        default=list,
        help_text="Collects API responses from DataCite.",
    )

    @property
    def get_datacite_doi_url(self):
        if self.doi:
            from .models import DataCiteConfiguration

            datacite_configuration = DataCiteConfiguration.objects.get(is_active=True)
            backend_url = datacite_configuration.get_datacite_env().backend_url
            return f"{backend_url}{urllib.parse.quote_plus(self.doi)}"

    @property
    def get_doi_resolver_url(self):
        if self.doi:
            return f"https://doi.org/{urllib.parse.quote_plus(self.doi)}"

    @property
    def citation_snippet_html(self):
        """The stored citation with its markup (italics etc.) kept and everything else escaped."""
        return citation_snippet_html(self.citation_snippet)

    def record_state(self, state):
        """Store the DOI state DataCite reported; saves only if it changed.

        :return: True if the state changed.
        """
        if state not in self.State.values or state == self.state:
            return False
        self.state = state
        self.save(update_fields=["state", "updated"])
        return True

    def __str__(self):
        return f"DOI: {self.doi or 'n/a'} → {self.resource or 'n/a'}"

    class Meta:
        ordering = ["-updated", "-created"]
        constraints = [
            models.CheckConstraint(
                condition=Q(resource__isnull=False, doi=None) | Q(resource__isnull=False, doi__isnull=False),
                name="%(app_label)s_%(class)s_resource_and_doi_cannot_be_null",
            )
        ]
        permissions = [
            ("register_or_update_dois", "Can register and update DOI records"),
        ]


class DataCiteConfiguration(TimeStampedBaseModel, UUIDBaseModel):
    history = AuditlogHistoryField()

    is_active = models.BooleanField(
        default=True,
        help_text="Only one DataCiteConfiguration can be active at a time.",
    )
    note = models.TextField(blank=True)

    # https://support.datacite.org/docs/testing-guide
    class DataCiteInstance(models.TextChoices):
        TEST = "TEST"
        PRODUCTION = "PROD"

    datacite_instance = models.CharField(
        max_length=10,
        blank=False,
        choices=DataCiteInstance.choices,
        default=DataCiteInstance.TEST,
        help_text="DataCite instance to use. This sets the DataCite Fabrica and API base URLs.",
    )

    doi_prefix = models.CharField(max_length=100, blank=False, default="10.12345", verbose_name="DOI Prefix")
    repo_id = models.CharField(
        max_length=100,
        blank=False,
        default="ABCD.EFGHIJ",
        verbose_name="Repository ID",
        help_text="The Repository ID is a unique identifier for each repository in DataCite. It must contain only upper case letters and numbers, and must start with the Member ID.",
    )
    backend_password = models.CharField(max_length=255, blank=False, default="datacite-secret")

    def get_datacite_env(self):
        # Defaults to datacite_instance == TEST
        # A bit verbose...

        class DataCiteEnvironment(NamedTuple):
            backend_url: str
            api_url: str
            doi_base_url: str

        backend_url = "https://doi.test.datacite.org/dois"
        api_url = "https://api.test.datacite.org/"
        doi_base_url = "https://handle.stage.datacite.org/"

        if self.datacite_instance == self.DataCiteInstance.PRODUCTION:
            backend_url = "https://doi.datacite.org/dois"
            api_url = "https://api.datacite.org/"
            doi_base_url = "https://doi.org/"

        return DataCiteEnvironment(backend_url, api_url, doi_base_url)

    def save(self, *args, **kwargs):
        """
        Ensure only one instance is active.
        """
        if self.is_active:
            DataCiteConfiguration.objects.exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{'✓' if self.is_active else '❌'} {self.get_datacite_instance_display()} instance: {self.doi_prefix}"

    class Meta:
        verbose_name = "DataCite Configuration"
        verbose_name_plural = "DataCite Configurations"


# `backend_password` is excluded so the DataCite credential is never written to
# the audit log in cleartext. Changes to the object are still recorded.
auditlog.register(DataCiteConfiguration, exclude_fields=["backend_password"])


class DataCiteBatchRunQuerySet(models.QuerySet):
    # A run that has not reported progress for this long is considered dead
    # (e.g. the consumer was restarted) and no longer blocks new runs.
    STALE_AFTER = datetime.timedelta(hours=2)

    def active(self):
        return self.filter(
            status__in=DataCiteBatchRun.ACTIVE_STATUSES,
            updated__gte=timezone.now() - self.STALE_AFTER,
        )


class DataCiteBatchRun(TimeStampedBaseModel, UUIDBaseModel):
    """Re-sends the current metadata of every DOI to DataCite, see services.run_batch()."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        COMPLETED_WITH_ERRORS = "completed_with_errors", "Completed with errors"
        FAILED = "failed", "Failed"

    ACTIVE_STATUSES = (Status.QUEUED, Status.RUNNING)

    objects = DataCiteBatchRunQuerySet.as_manager()

    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.QUEUED)
    dry_run = models.BooleanField(
        default=True,
        help_text="Only compare: report which DOIs would change, send nothing to DataCite.",
    )

    # Snapshot of the configuration the run was started with.
    datacite_instance = models.CharField(max_length=10, blank=True)
    doi_prefix = models.CharField(max_length=100, blank=True, verbose_name="DOI prefix")
    site_domain = models.CharField(max_length=255, blank=True)

    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)

    total = models.PositiveIntegerField(default=0)
    sent = models.PositiveIntegerField(default=0, help_text="Sent to DataCite (dry run: would be sent).")
    unchanged = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)

    log = models.TextField(blank=True)
    results = models.JSONField(blank=True, default=list, help_text="One entry per DOI.")
    task_id = models.CharField(max_length=64, blank=True)

    @property
    def processed(self):
        return self.sent + self.unchanged + self.skipped + self.failed

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES

    def __str__(self):
        mode = "dry run" if self.dry_run else "live run"
        return f"DataCite batch {mode} {timezone.localtime(self.created):%Y-%m-%d %H:%M} ({self.get_status_display()})"

    class Meta:
        ordering = ["-created"]
        verbose_name = "DataCite batch run"
        verbose_name_plural = "DataCite batch runs"
        permissions = [
            ("run_datacite_batch", "Can run DataCite batch metadata updates"),
        ]


# Audit trail for DOI records. The API history is excluded: it is a log of
# its own and would bloat every entry.
auditlog.register(DataCiteResource, exclude_fields=["datacite_history"])
# Who started which batch run and how it ended. Counters, log and results
# change with every DOI and are kept on the run itself (log download).
auditlog.register(
    DataCiteBatchRun,
    include_fields=[
        "started_by",
        "status",
        "dry_run",
        "datacite_instance",
        "doi_prefix",
        "site_domain",
        "started_at",
        "finished_at",
    ],
)
