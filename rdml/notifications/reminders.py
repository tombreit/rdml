# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Reminders to complete a record (PLANS/notifications.md, §8.3, D9, D10).

A resource with recommended fields still empty (the active checks) and at
least one active curator gets its first reminder ``reminder_first_after_days``
after it was created, or after reminders were switched on, whichever is
later; then one every ``reminder_repeat_after_days``, at most
``reminder_max_count``. The count is per resource: a curator added later
gets the next one. Each reminder goes to every curator, one email each.
"""

import datetime
from dataclasses import dataclass

from django.utils import timezone
from django.utils.translation import ngettext

from .models import Notification, NotificationSettings
from .recipients import Recipient
from .services import notify

KIND = "fields_reminder"


@dataclass(frozen=True)
class Due:
    resource: object
    number: int  # 1 for the first reminder
    missing: list  # rdml.workspace.completeness.Check
    curators: list  # Recipient


def sent_reminders(resource_ids):
    """``{resource id: (reminders sent, when the latest was sent)}``; counted by their keys."""
    sent = {}
    rows = (
        Notification.objects.filter(kind=KIND, resource_id__in=resource_ids)
        .order_by()
        .values_list("resource_id", "key", "created")
    )
    for resource_id, key, created in rows:
        number = int(key.rsplit(":", 1)[1])
        count, last = sent.get(resource_id, (0, created))
        sent[resource_id] = (max(count, number), max(last, created))
    return sent


def is_due(settings, *, created, count, last, since, now):
    if count == 0:
        start = max(created, since)
        return now >= start + datetime.timedelta(days=settings.reminder_first_after_days)
    if count >= settings.reminder_max_count or settings.reminder_repeat_after_days == 0:
        return False
    return now >= last + datetime.timedelta(days=settings.reminder_repeat_after_days)


def due_reminders(now=None, settings=None):
    """The reminders due at ``now``, and the resources with open items but no active curator.

    Reminders that were never switched on count as switched on ``now``: nothing is due yet.

    :return: ``(due, without_curators)``
    """
    from rdml.research.models import ResearchResource
    from rdml.workspace.completeness import active_checks, prefetches, unmet

    now = now or timezone.now()
    settings = settings or NotificationSettings.load()
    checks = active_checks()
    if not checks:
        return [], []
    since = settings.reminders_active_since or now
    resources = ResearchResource.objects.prefetch_related("curators", *prefetches(checks)).order_by("title_en")
    sent = sent_reminders([resource.pk for resource in resources])
    due, without_curators = [], []
    for resource in resources:
        missing = unmet(resource, checks)
        if not missing:
            continue
        curators = [Recipient(user=user) for user in resource.curators.all() if user.is_active]
        if not curators:
            without_curators.append(resource)
            continue
        count, last = sent.get(resource.pk, (0, None))
        if is_due(settings, created=resource.created, count=count, last=last, since=since, now=now):
            due.append(Due(resource, count + 1, missing, sorted(curators, key=lambda curator: curator.address)))
    return due, without_curators


def open_items(count):
    return ngettext("%(count)d open item", "%(count)d open items", count) % {"count": count}


def send(due, settings):
    """Notify the curators of one due reminder."""
    resource = due.resource
    sections = list(dict.fromkeys(check.section for check in due.missing))
    return notify(
        KIND,
        recipients=due.curators,
        key=f"{resource.pk}:reminder:{due.number}",
        resource=resource,
        context={
            "title": resource.title_en,
            "slug": resource.slug,
            "missing": [str(check.label) for check in due.missing],
            "open": sections,
            "open_items": open_items(len(due.missing)),
            "number": due.number,
            "max_count": settings.reminder_max_count,
        },
    )


def send_due_reminders(now=None):
    """The daily job; does nothing while reminders are off. Returns the reminders sent."""
    settings = NotificationSettings.load()
    if not settings.reminders_enabled:
        return []
    due, _without_curators = due_reminders(now, settings)
    for reminder in due:
        send(reminder, settings)
    return due


def latest_reminder(resource):
    return Notification.objects.filter(kind=KIND, resource=resource).order_by("-created").first()
