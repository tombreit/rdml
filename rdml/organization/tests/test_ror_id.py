# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import pytest
from django.core.exceptions import ValidationError

from rdml.organization.models import normalize_ror_id, validate_ror_id


@pytest.mark.parametrize("value", ["https://ror.org/04a8rd767", "https://ror.org/027bh9e22"])
def test_valid_ror_ids(value):
    validate_ror_id(value)


@pytest.mark.parametrize(
    "value",
    [
        "04a8rd767",  # bare ID
        "http://ror.org/04a8rd767",
        "https://ror.org/04A8RD767",
        "https://ror.org/04a8rd767/",
        "https://ror.org/14a8rd767",  # must start with 0
        "https://ror.org/04a8rl767",  # "l" is not Crockford base32
        "https://ror.org/04a8rd76",
    ],
)
def test_invalid_ror_ids(value):
    with pytest.raises(ValidationError):
        validate_ror_id(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("04a8rd767", "https://ror.org/04a8rd767"),
        (" ror.org/04a8rd767 ", "https://ror.org/04a8rd767"),
        ("http://www.ror.org/04A8RD767/", "https://ror.org/04a8rd767"),
        ("https://ror.org/04a8rd767", "https://ror.org/04a8rd767"),
        ("not a ror id", "not a ror id"),
    ],
)
def test_normalize_ror_id(value, expected):
    assert normalize_ror_id(value) == expected
