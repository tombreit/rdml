# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Events, called explicitly where they happen (views, admin): never from model signals.

So imports, shell sessions, fixtures and tests never send mail by accident,
and the actor is known (PLANS/notifications.md, §8.1).
"""

from django.utils import timezone

from ..doimanager.metadata import DATACITE_SOURCE_FIELDS, PUBLIC_STATES
from .recipients import Recipient, curators, data_steward
from .services import notify

# Inline rows sent to DataCite: model name -> prefix in DATACITE_SOURCE_FIELDS.
DOI_INLINES = {"creatorperson": "creators", "contributorperson": "contributors"}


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


def changed_doi_fields(form, formsets):
    """Labels of what a save changed that DataCite has: form fields and inline rows (``formsets``, saved)."""
    changed = [str(form[name].label) for name in form.changed_data if name in DATACITE_SOURCE_FIELDS]
    for formset in formsets:
        model = formset.model._meta
        prefix = DOI_INLINES.get(model.model_name)
        if prefix is None:
            continue
        doi_fields = {name.split(".", 1)[1] for name in DATACITE_SOURCE_FIELDS if name.startswith(f"{prefix}.")}
        if (
            formset.new_objects
            or formset.deleted_objects
            or any(doi_fields & set(fields) for _row, fields in formset.changed_objects)
        ):
            changed.append(str(model.verbose_name_plural))
    return changed


def doi_metadata_changed(resource, changed, actor):
    """A save changed DOI fields (``changed``: their labels) of a resource with a registered or findable DOI.

    DataCite keeps the old metadata until it is sent again: tell the data
    steward, once until then (the key holds the DOI state and the last push).
    """
    from ..doimanager.models import DataCiteResource

    datacite = DataCiteResource.objects.filter(resource=resource).first()  # fresh: last_pushed_at matters
    if not changed or datacite is None or not datacite.doi or datacite.state not in PUBLIC_STATES:
        return
    pushed = datacite.last_pushed_at.isoformat(timespec="seconds") if datacite.last_pushed_at else "never"
    notify(
        "doi_metadata_outdated",
        recipients=[data_steward()],
        key=f"{resource.pk}:outdated:{datacite.state}:{pushed}",
        resource=resource,
        context={
            **_resource_context(resource, actor),
            "doi": datacite.doi,
            "state": datacite.state,
            "changed": changed,
        },
        actor=actor,
    )
