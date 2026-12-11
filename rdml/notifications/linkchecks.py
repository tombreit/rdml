# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The daily URL check (PLANS/notifications.md, §8.4, D11).

Every filled-in URL field of a resource (the ones the save-time check
covers) is fetched once a day with :py:func:`rdml.core.helpers.linkchecker`.
After two failed checks in a row the URL counts as unreachable: the curators
and the data steward are told once per outage, and the edit page and *My
resources* show it until it works again. A changed URL starts over.
"""

from django.utils import timezone

from ..core.helpers import linkchecker
from .models import LinkCheck
from .recipients import curators, data_steward
from .services import notify

KIND = "url_unreachable"
FIELDS = LinkCheck.FIELDS


def field_label(field):
    from rdml.workspace.completeness import catalog

    return next((str(check.label) for check in catalog() if check.field == field), field)


def field_section(field):
    from rdml.workspace.completeness import catalog

    return next((check.section for check in catalog() if check.field == field), "")


def check_resource(resource, now):
    """Check the URL fields of ``resource``; returns the checks that just became unreachable."""
    rows = {row.field: row for row in resource.link_checks.all()}
    broken = []
    for field in FIELDS:
        url = getattr(resource, field)
        row = rows.get(field)
        if not url:
            if row is not None:
                row.delete()
            continue
        if row is None or row.url != url:
            row = row or LinkCheck(resource=resource, field=field)
            row.url, row.failures, row.failing_since, row.last_ok_at = url, 0, None, None
        row.last_checked_at = now
        if linkchecker(url):
            row.failures, row.failing_since, row.last_ok_at = 0, None, now
        else:
            row.failing_since = row.failing_since or now
            row.failures += 1
            if row.failures == LinkCheck.BROKEN_AFTER:
                broken.append(row)
        row.save()
    return broken


def notify_unreachable(resource, row):
    since = timezone.localdate(row.failing_since).isoformat()
    return notify(
        KIND,
        recipients=[*curators(resource), data_steward()],
        key=f"{resource.pk}:{row.field}:{since}",
        resource=resource,
        context={
            "title": resource.title_en,
            "slug": resource.slug,
            "field": row.field,
            "field_label": field_label(row.field),
            "url": row.url,
            "since": since,
            "open": [field_section(row.field)],
        },
    )


def check_urls(now=None):
    """The daily job: check every resource; returns the newly unreachable checks."""
    from rdml.research.models import ResearchResource

    now = now or timezone.now()
    broken = []
    for resource in ResearchResource.objects.prefetch_related("link_checks").order_by("title_en"):
        for row in check_resource(resource, now):
            notify_unreachable(resource, row)
            broken.append(row)
    return broken


def unreachable(resource):
    """``{field: LinkCheck}`` of the URLs of ``resource`` that count as unreachable now.

    Like :py:meth:`LinkCheckQuerySet.broken`: a URL changed or emptied since the
    last check is no longer unreachable (the next check starts over).
    """
    return {
        row.field: row
        for row in resource.link_checks.all()
        if row.is_broken and row.url == getattr(resource, row.field, None)
    }
