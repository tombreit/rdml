# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Guards our DataCite controlled lists against the vendored schema XSDs.

When DataCite publishes a new schema version, vendor its XSDs (see the
docstring of rdml.doimanager.datacite.vocabularies); these tests then list
exactly which values were added or removed.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from rdml.doimanager.datacite import vocabularies
from rdml.doimanager.models import DataCiteContributorType, DataCiteResourceTypeGeneral
from rdml.research.models import RelatedResource

SCHEMA_DIR = Path(vocabularies.__file__).parent / "schema"
XSD_ENUMERATION = "{http://www.w3.org/2001/XMLSchema}enumeration"


def _xsd_values(filename):
    path = SCHEMA_DIR / f"kernel-{vocabularies.SCHEMA_VERSION}" / "include" / filename
    return [element.get("value") for element in ET.parse(path).iter(XSD_ENUMERATION)]


def test_exactly_one_schema_version_is_vendored():
    assert [path.name for path in SCHEMA_DIR.iterdir()] == [f"kernel-{vocabularies.SCHEMA_VERSION}"]


@pytest.mark.parametrize(("name", "filename"), vocabularies.XSD_FILES.items())
def test_vocabulary_matches_schema(name, filename):
    ours = getattr(vocabularies, name)
    schema = _xsd_values(filename)

    assert len(ours) == len(set(ours)), f"{name} has duplicates"
    assert set(ours) - set(schema) == set(), f"{name}: not in DataCite {vocabularies.SCHEMA_VERSION}"
    assert set(schema) - set(ours) == set(), f"{name}: missing from our list"


def test_model_choices_follow_the_vocabulary():
    assert DataCiteResourceTypeGeneral.choices == vocabularies.as_choices(vocabularies.RESOURCE_TYPES_GENERAL)
    assert DataCiteContributorType.choices == vocabularies.as_choices(vocabularies.CONTRIBUTOR_TYPES)


def test_related_resource_relation_types_are_valid():
    """RelatedResource offers a subset of the DataCite relation types."""
    assert set(RelatedResource.RelationType.values) <= set(vocabularies.RELATION_TYPES)
