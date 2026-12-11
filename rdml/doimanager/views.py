# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ImproperlyConfigured
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_GET, require_POST

from rdml.core.decorators import restrict_to_ip_range
from rdml.notifications import events

from ..research.models import Resource
from . import services
from .datacite.errors import DataCiteError, HttpError
from .datacite.rest_client import DataCiteRESTClient
from .metadata import PUBLIC_STATES, get_rdml_metadata, resolve_publication_year
from .models import DataCiteResource
from .utils import get_citation_snippet

logger = logging.getLogger(__name__)

# Expected failures: incomplete metadata, refused transitions, DataCite
# rejections, connection problems, no active DataCite configuration. Logged as
# warnings, not mailed to ADMINS.
EXPECTED_ERRORS = (ValueError, DataCiteError, HttpError, services.BatchAborted, ImproperlyConfigured)


def _fetch_remote(client, datacite):
    """The DOI's DataCite record (None if unset) and its state."""
    remote_attributes = client.get_doi_record(datacite.doi, datacite_resource=datacite) if datacite.doi else None
    return remote_attributes, remote_attributes["state"] if remote_attributes else "unset"


def doi_manager_view(view):
    """Access rules shared by all DOI manager views."""
    return restrict_to_ip_range(
        login_required(permission_required("doimanager.register_or_update_dois", raise_exception=True)(view))
    )


@doi_manager_view
@require_GET
def datacite_manager(request, resource_id):
    errors = []
    project = get_object_or_404(Resource, id=resource_id)
    datacite, _created = DataCiteResource.objects.get_or_create(resource=project)

    try:
        _remote_attributes, datacite_doi_state = _fetch_remote(DataCiteRESTClient(), datacite)
        datacite.record_state(datacite_doi_state)
    except (DataCiteError, HttpError, ImproperlyConfigured) as e:
        # Never offer a transition on an unknown state: an outage must not
        # look like an unregistered DOI.
        logger.warning("Could not fetch the DataCite state of %s: %s", datacite.doi, e)
        errors.append(f"Could not fetch the DOI state from DataCite: {e}")
        datacite_doi_state = None

    context = {
        "errors": errors,
        "project": project,
        "datacite": datacite,
        "datacite_doi_state": datacite_doi_state,
        "doi": datacite.doi,
    }
    return TemplateResponse(request, "doimanager/datacite_manager.html", context)


@doi_manager_view
@require_POST
def datacite_transition(request, resource_id, transition_to):
    """Move the DOI to another state, sending the current metadata along."""
    project = get_object_or_404(Resource, id=resource_id)
    datacite, _created = DataCiteResource.objects.get_or_create(resource=project)

    try:
        client = DataCiteRESTClient()
        remote_attributes, datacite_doi_state = _fetch_remote(client, datacite)
        logger.info("Transition DOI for '%s' from '%s' to '%s'", project, datacite_doi_state, transition_to)

        # https://support.datacite.org/docs/api-create-dois
        # Possible actions:
        # publish - Triggers a state move from draft or registered to findable
        # register - Triggers a state move from draft to registered
        # hide - Triggers a state move from findable to registered (not supported)
        if transition_to not in DataCiteResource.DOI_TRANSITIONS.get(datacite_doi_state, []):
            raise ValueError(f"A transition from '{datacite_doi_state}' to '{transition_to}' is not supported.")
        if transition_to in PUBLIC_STATES and not project.is_public:
            # The DOI would resolve to the landing page, which only exists for public resources.
            raise ValueError(
                f"'{project}' is not public: a {transition_to} DOI would resolve to a missing landing page. "
                f"Make the research resource public first."
            )
        if transition_to == "draft" and datacite.doi:
            # DataCite does not know the stored DOI, e.g. because it was
            # registered with another DataCite instance or prefix.
            # Creating a new draft would silently replace it.
            raise ValueError(
                f"This resource already has the DOI {datacite.doi}, but the active DataCite "
                f"instance does not know it. Check the DataCite configuration."
            )

        # The current metadata is sent with every state transition.
        publication_year = resolve_publication_year(datacite, remote_attributes)
        rdml_metadata = get_rdml_metadata(project, publication_year=publication_year)

        if transition_to == "draft":
            # We do not set our DOI suffix manually, we are ok with the
            # randomly assigned DOI suffix from our registrar (DataCite).
            datacite.doi = client.draft_doi(metadata=rdml_metadata, datacite_resource=datacite)
        else:
            event = {"registered": "register", "findable": "publish"}[transition_to]
            client.change_doi_state(doi=datacite.doi, state=event, metadata=rdml_metadata, datacite_resource=datacite)

    except EXPECTED_ERRORS as e:
        logger.warning("DOI transition to '%s' failed for '%s': %s", transition_to, project, e)
        messages.error(request, f"The DOI could not be moved to '{transition_to}': {e}")
    except Exception as e:
        logger.exception("DOI transition to '%s' failed for '%s'", transition_to, project)
        messages.error(request, f"The DOI could not be moved to '{transition_to}': {e}")

    else:
        if transition_to in PUBLIC_STATES and datacite.publication_year is None:
            # From now on the DOI is citable: fix its publicationYear.
            datacite.publication_year = publication_year
        datacite.state = transition_to
        datacite.save()

        # Only findable DOIs have a citation snippet. Keep the stored one if
        # the citation service cannot be reached (empty result).
        citation_snippet = get_citation_snippet(datacite.doi) if transition_to == "findable" else ""
        if citation_snippet:
            datacite.citation_snippet = citation_snippet
            datacite.save(update_fields=["citation_snippet", "updated"])
        messages.success(request, f"DOI {datacite.doi} is now {transition_to}.")
        # Registered or findable: tell the curators and the data steward (drafts: nothing).
        events.doi_registered(project, datacite, request.user)

    return redirect("doimanager:datacite_manager", resource_id=project.id)


@doi_manager_view
@require_POST
def datacite_push(request, resource_id):
    """Send the current metadata of an existing DOI to DataCite, keeping its state."""
    project = get_object_or_404(Resource, id=resource_id)
    datacite = get_object_or_404(DataCiteResource.objects.exclude(doi=""), resource=project, doi__isnull=False)

    try:
        result = services.push_resource(datacite, client=DataCiteRESTClient(), actor=request.user)
    except EXPECTED_ERRORS as e:
        logger.warning("Sending the metadata of %s failed: %s", datacite.doi, e)
        messages.error(request, f"The metadata could not be sent to DataCite: {e}")
    except Exception as e:
        logger.exception("Sending the metadata of %s failed", datacite.doi)
        messages.error(request, f"The metadata could not be sent to DataCite: {e}")
    else:
        for warning in result.warnings:
            messages.warning(request, warning)
        if result.status == services.UPDATED:
            messages.success(request, f"Metadata sent to DataCite; changed: {', '.join(result.changed)}.")
        elif result.status == services.UNCHANGED:
            messages.info(request, "DataCite already has the current metadata; nothing was sent.")
        else:
            messages.error(request, f"The metadata was not sent ({result.status}): {result.message}")

    return redirect("doimanager:datacite_manager", resource_id=project.id)
