# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2


from .base_models import (
    ContributionPosition,
    ContributorPerson,
    CreatorPerson,
    FileInfo,
    RelatedResource,
    Resource,
)
from .proxy_models import (
    # Project,
    ResearchResource,
)

__all__ = [
    "ContributionPosition",
    "ContributorPerson",
    "CreatorPerson",
    "FileInfo",
    "RelatedResource",
    "ResearchResource",
    "Resource",
]
