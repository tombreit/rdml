# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from auditlog.models import AuditlogHistoryField
from auditlog.registry import auditlog

from .base_models import CreatorPerson, FileInfo, Resource


class ResearchResource(Resource):
    history = AuditlogHistoryField()

    class Meta:
        proxy = True


auditlog.register(
    ResearchResource,
    m2m_fields=[
        "child_resources",
        "curators",
        "creators",
        "contributors",
        "keywords",
        "cv_subject_areas",
        "research_funding_agency",
        "cv_time_dimension",
        "cv_sampling_procedure",
        "cv_mode_of_collection",
        "cv_geographic_areas",
    ],
)

# Rows edited together with a resource (admin inlines, workspace sections).
# get_additional_data() stores the resource's UUID, so its history finds them.
auditlog.register(CreatorPerson)
auditlog.register(FileInfo)
