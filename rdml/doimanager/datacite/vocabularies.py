# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""DataCite Metadata Schema controlled vocabularies.

The single source for every DataCite controlled list RDML uses. The values
mirror the XSDs vendored in ``schema/kernel-<SCHEMA_VERSION>/include/``;
``tests/test_vocabularies.py`` fails as soon as both drift apart.

Moving to a new schema version:

1. Download the new ``include/datacite-*-v4.xsd`` files from
   https://schema.datacite.org/meta/kernel-<version>/ into a new
   ``schema/kernel-<version>/include/`` directory, delete the old one.
2. Update ``SCHEMA_VERSION`` and the lists below until the tests pass.
3. Run ``./manage.py makemigrations`` for the changed model choices.

Docs: https://datacite-metadata-schema.readthedocs.io/en/4.7/
"""

SCHEMA_VERSION = "4.7"

# resourceTypeGeneral (property 10.a)
RESOURCE_TYPES_GENERAL = (
    "Audiovisual",
    "Award",
    "Book",
    "BookChapter",
    "Collection",
    "ComputationalNotebook",
    "ConferencePaper",
    "ConferenceProceeding",
    "DataPaper",
    "Dataset",
    "Dissertation",
    "Event",
    "Image",
    "Instrument",
    "InteractiveResource",
    "Journal",
    "JournalArticle",
    "Model",
    "OutputManagementPlan",
    "PeerReview",
    "PhysicalObject",
    "Poster",
    "Preprint",
    "Presentation",
    "Project",
    "Report",
    "Service",
    "Software",
    "Sound",
    "Standard",
    "StudyRegistration",
    "Text",
    "Workflow",
    "Other",
)

# contributorType (property 7.a)
CONTRIBUTOR_TYPES = (
    "ContactPerson",
    "DataCollector",
    "DataCurator",
    "DataManager",
    "Distributor",
    "Editor",
    "HostingInstitution",
    "Producer",
    "ProjectLeader",
    "ProjectManager",
    "ProjectMember",
    "RegistrationAgency",
    "RegistrationAuthority",
    "RelatedPerson",
    "Researcher",
    "ResearchGroup",
    "RightsHolder",
    "Sponsor",
    "Supervisor",
    "Translator",
    "WorkPackageLeader",
    "Other",
)

# relationType (properties 12.b, 20.b)
RELATION_TYPES = (
    "IsCitedBy",
    "Cites",
    "IsSupplementTo",
    "IsSupplementedBy",
    "IsContinuedBy",
    "Continues",
    "IsNewVersionOf",
    "IsPreviousVersionOf",
    "IsPartOf",
    "HasPart",
    "IsPublishedIn",
    "IsReferencedBy",
    "References",
    "IsDocumentedBy",
    "Documents",
    "IsCompiledBy",
    "Compiles",
    "IsVariantFormOf",
    "IsOriginalFormOf",
    "IsIdenticalTo",
    "HasMetadata",
    "IsMetadataFor",
    "Reviews",
    "IsReviewedBy",
    "IsDerivedFrom",
    "IsSourceOf",
    "Describes",
    "IsDescribedBy",
    "HasVersion",
    "IsVersionOf",
    "Requires",
    "IsRequiredBy",
    "Obsoletes",
    "IsObsoletedBy",
    "Collects",
    "IsCollectedBy",
    "HasTranslation",
    "IsTranslationOf",
    "Other",
)

# nameType (properties 2.1.a, 7.2.a)
NAME_TYPES = ("Organizational", "Personal")

# titleType (property 3.a)
TITLE_TYPES = ("AlternativeTitle", "Subtitle", "TranslatedTitle", "Other")

# descriptionType (property 17.a)
DESCRIPTION_TYPES = ("Abstract", "Methods", "SeriesInformation", "TableOfContents", "TechnicalInfo", "Other")

# Which vendored XSD file holds which list; used by the drift test.
XSD_FILES = {
    "RESOURCE_TYPES_GENERAL": "datacite-resourceType-v4.xsd",
    "CONTRIBUTOR_TYPES": "datacite-contributorType-v4.xsd",
    "RELATION_TYPES": "datacite-relationType-v4.xsd",
    "NAME_TYPES": "datacite-nameType-v4.xsd",
    "TITLE_TYPES": "datacite-titleType-v4.xsd",
    "DESCRIPTION_TYPES": "datacite-descriptionType-v4.xsd",
}


def as_choices(values):
    """Django ``choices`` whose labels are the DataCite terms themselves."""
    return [(value, value) for value in values]
