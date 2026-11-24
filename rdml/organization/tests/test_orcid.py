# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.core.exceptions import ValidationError

from rdml.organization.models import orcid_checksum, validate_orcid


@pytest.mark.parametrize(
    "value",
    [
        "https://orcid.org/0000-0002-1825-0097",
        "https://orcid.org/0000-0002-1694-233X",  # checksum character X
    ],
)
def test_valid_orcid_ids(value):
    validate_orcid(value)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("https://orcid.org/0000-0002-1825-0098", "checksum"),
        ("https://orcid.org/0000-0002-1694-233x", "format"),  # canonical form has an uppercase X
        ("http://orcid.org/0000-0002-1825-0097", "format"),
        ("https://orcid.org/0000000218250097", "format"),
        ("https://orcid.org/0000-0002-1825-009", "format"),
        ("orcid.org/0000-0002-1825-0097", "format"),
        ("https://orcidXorg/0000-0002-1825-0097", "format"),
    ],
)
def test_invalid_orcid_ids(value, message):
    with pytest.raises(ValidationError, match=message):
        validate_orcid(value)


def test_orcid_checksum():
    assert orcid_checksum("000000021825009") == "7"
    assert orcid_checksum("000000021694233") == "X"
