# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Events, called explicitly where they happen (views, admin): never from model signals.

So imports, shell sessions, fixtures and tests never send mail by accident,
and the actor is known (PLANS/notifications.md, §8.1).
"""

from django.utils import timezone

from ..doimanager.metadata import PUBLIC_STATES
from .recipients import Recipient, curators, data_steward
from .services import notify


def person_name(user):
    if user is None:
        return "Research Data Management"
    return user.get_full_name() or user.email


def _resource_context(resource, actor):
    return {"title": resource.title_en, "slug": resource.slug, "actor": person_name(actor)}


def resource_created(resource, actor):
    """A research resource was created: tell the data steward."""
    names = ", ".join(person_name(user) for user in resource.curators.order_by("email"))
    notify(
        "resource_created",
        recipients=[data_steward()],
        key=str(resource.pk),
        resource=resource,
        context={**_resource_context(resource, actor), "curators": names},
        actor=actor,
    )


def curators_changed(resource, before, actor):
    """Tell the users who became curators of ``resource`` since ``before`` (their primary keys).

    Once per resource and user: someone added again later is not told again.
    """
    for user in resource.curators.filter(is_active=True).exclude(pk__in=before).order_by("email"):
        notify(
            "curator_added",
            recipients=[Recipient(user=user)],
            key=str(resource.pk),
            resource=resource,
            context=_resource_context(resource, actor),
            actor=actor,
        )


def doi_registered(resource, datacite, actor):
    """The DOI of ``resource`` became registered or findable: tell its curators and the data steward (D8)."""
    if datacite.state not in PUBLIC_STATES or not datacite.doi:
        return
    notify(
        "doi_registered",
        recipients=[*curators(resource), data_steward()],
        key=f"{datacite.doi}:{datacite.state}",
        resource=resource,
        context={
            **_resource_context(resource, actor),
            "doi": datacite.doi,
            "state": datacite.state,
            # Readable in plain text; get_doi_resolver_url escapes the slash.
            "doi_url": f"https://doi.org/{datacite.doi}",
        },
        actor=actor,
    )


def resource_published(resource, actor):
    """``is_public`` became true: tell the curators where the landing page is."""
    notify(
        "resource_published",
        recipients=curators(resource),
        key=f"{resource.pk}:published:{timezone.now().isoformat(timespec='seconds')}",
        resource=resource,
        context=_resource_context(resource, actor),
        actor=actor,
    )
