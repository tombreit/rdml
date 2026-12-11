# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Scheduled notices (PLANS/notifications.md, §8.2): embargoes ending, resources without curators."""

import datetime

from django.urls import reverse
from django.utils import timezone

from .emails import absolute_url
from .recipients import curators, data_steward
from .services import notify

# Curators hear of an embargo ending this many days ahead.
EMBARGO_NOTICE_DAYS = 30


def embargoes_ending(today):
    from rdml.research.models import ResearchResource

    return ResearchResource.objects.filter(
        archiving_access_embargo_until__gte=today,
        archiving_access_embargo_until__lte=today + datetime.timedelta(days=EMBARGO_NOTICE_DAYS),
    ).order_by("archiving_access_embargo_until", "title_en")


def send_embargo_notices(now=None):
    """Daily: tell the curators and the data steward of embargoes ending within 30 days.

    Once per resource and embargo date (a missed day does not lose one; a
    changed date gets its own notice).
    """
    today = timezone.localdate(now or timezone.now())
    sent = []
    for resource in embargoes_ending(today):
        until = resource.archiving_access_embargo_until
        sent += notify(
            "embargo_ending",
            recipients=[*curators(resource), data_steward()],
            key=f"{resource.pk}:embargo:{until.isoformat()}",
            resource=resource,
            context={
                "title": resource.title_en,
                "slug": resource.slug,
                "until": until.isoformat(),
                "days": (until - today).days,
                "open": ["access"],
            },
        )
    return sent


def resources_without_curators():
    from rdml.research.models import ResearchResource

    return ResearchResource.objects.exclude(curators__is_active=True).order_by("title_en")


def send_no_curators(now=None):
    """Weekly: one list of the resources without an active curator to the data steward; nothing if there are none."""
    resources = list(resources_without_curators())
    if not resources:
        return []
    year, week, _weekday = timezone.localdate(now or timezone.now()).isocalendar()
    return notify(
        "no_curators",
        recipients=[data_steward()],
        key=f"no_curators:{year}-W{week:02d}",
        context={
            "count": len(resources),
            "resources": [
                {
                    "title": resource.title_en,
                    "url": absolute_url(reverse("admin:research_researchresource_change", args=[resource.pk])),
                }
                for resource in resources
            ],
        },
    )
