# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging
import urllib.parse
from typing import NamedTuple

from auditlog.models import AuditlogHistoryField
from auditlog.registry import auditlog
from django.db import models
from django.db.models import Q

from ..core.models import TimeStampedBaseModel, UUIDBaseModel
from .datacite.rest_client import DataCiteRESTClient

logger = logging.getLogger(__name__)


DataCiteResourceTypeGeneral = models.TextChoices(
    "DataCiteResourceTypeGeneral",
    """
    Audiovisual
    Award
    Book
    BookChapter
    Collection
    ComputationalNotebook
    ConferencePaper
    ConferenceProceeding
    DataPaper
    Dataset
    Dissertation
    Event
    Image
    Instrument
    InteractiveResource
    Journal
    JournalArticle
    Model
    Other
    OutputManagementPlan
    PeerReview
    PhysicalObject
    Preprint
    Project
    Report
    Service
    Software
    Sound
    Standard
    StudyRegistration
    Text
    Workflow
    """,
)

# AUDIOVISUAL = 'AUDIOVISUAL', _("Audiovisual")
# BOOK = "BOOK", _("Book")
# BOOKCHAPTER = "BOOKCHAPTER", _("BookChapter")
# COLLECTION = "COLLECTION", _("Collection")
# COMPUTATIONALNOTEBOOK = "COMPUTATIONALNOTEBOOK", _("ComputationalNotebook")
# CONFERENCEPAPER = "CONFERENCEPAPER", _("ConferencePaper")
# CONFERENCEPROCEEDING = "CONFERENCEPROCEEDING", _("ConferenceProceeding")
# DATAPAPER = "DATAPAPER", _("DataPaper")
# DATASET = "DATASET", _("Dataset")
# DISSERTATION = "DISSERTATION", _("Dissertation")
# EVENT = "EVENT", _("Event")
# IMAGE = "IMAGE", _("Image")
# INTERACTIVERESOURCE = "INTERACTIVERESOURCE", _("InteractiveResource")
# JOURNAL = "JOURNAL", _("Journal")
# JOURNALARTICLE = "JOURNALARTICLE", _("JournalArticle")
# MODEL = "MODEL", _("Model")
# OUTPUTMANAGEMENTPLAN = "OUTPUTMANAGEMENTPLAN", _("OutputManagementPlan")
# PEERREVIEW = "PEERREVIEW", _("PeerReview")
# PHYSICALOBJECT = "PHYSICALOBJECT", _("PhysicalObject")
# PREPRINT = "PREPRINT", _("Preprint")
# REPORT = "REPORT", _("Report")
# SERVICE = "SERVICE", _("Service")
# SOFTWARE = "SOFTWARE", _("Software")
# SOUND = "SOUND", _("Sound")
# STANDARD = "STANDARD", _("Standard")
# TEXT = "TEXT", _("Text")
# WORKFLOW = "WORKFLOW", _("Workflow")
# OTHER = "OTHER", _("Other")


DataCiteContributorType = models.TextChoices(
    "ContributorType",
    """
    ContactPerson
    DataCollector
    DataCurator
    DataManager
    Distributor
    Editor
    HostingInstitution
    Producer
    ProjectLeader
    ProjectManager
    ProjectMember
    RegistrationAgency
    RegistrationAuthority
    RelatedPerson
    Researcher
    ResearchGroup
    RightsHolder
    Sponsor
    Supervisor
    WorkPackageLeader
    Other
    """,
)


class DataCiteResource(TimeStampedBaseModel, UUIDBaseModel):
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
        on_delete=models.SET_NULL,
    )
    doi = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        unique=True,
        verbose_name="DOI",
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
        # print(f"get_doi_admin_url for {self.doi}")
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
    def get_datacite_metadata(self):
        if self.doi:
            return DataCiteRESTClient().get_metadata(self.doi, datacite_resource=self)

    @property
    def get_datacite_doi_state(self):
        """Live DOI state from DataCite, or None if DataCite can't be asked.

        Used on public pages, so a DataCite outage or missing configuration
        must not break the page.
        """
        if self.doi:
            try:
                datacite_doi_state, _found = DataCiteRESTClient().get_datacite_doi_state(
                    doi=self.doi, datacite_resource=self
                )
            except Exception:
                logger.warning("Could not fetch the DataCite state of %s", self.doi, exc_info=True)
                return None
            return datacite_doi_state

    def draft_doi_with_logging(self, metadata=None, doi=None):
        """Call draft_doi and ensure API communication is logged to this instance."""
        return DataCiteRESTClient().draft_doi(metadata=metadata, doi=doi, datacite_resource=self)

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
