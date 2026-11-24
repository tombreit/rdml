# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging

from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_GET

from rdml.core.decorators import restrict_to_ip_range

from ..research.models import Resource
from .datacite.errors import DataCiteError, HttpError
from .datacite.rest_client import DataCiteRESTClient
from .metadata import PUBLIC_STATES, get_rdml_metadata, resolve_publication_year
from .models import DataCiteResource
from .utils import get_citation_snippet

logger = logging.getLogger(__name__)


@restrict_to_ip_range
@login_required
@permission_required("doimanager.register_or_update_dois", raise_exception=True)
@require_GET
def datacite_manager(request, resource_id, transition_to=None):
    errors = []
    sync_citation_snippet = False
    transition_result = None

    project = get_object_or_404(Resource, id=resource_id)
    datacite, _created = DataCiteResource.objects.get_or_create(resource=project)

    # We do not set our DOI suffix manually, we are ok with the randomly
    # assigned DOI suffix from our registrar (here: datacite)
    doi = datacite.doi or None

    client = DataCiteRESTClient()
    remote_attributes = None
    try:
        remote_attributes = client.get_doi_record(doi, datacite_resource=datacite) if doi else None
        datacite_doi_state = remote_attributes["state"] if remote_attributes else "unset"
    except (DataCiteError, HttpError) as e:
        # Never offer or run a transition on an unknown state: an outage
        # must not look like an unregistered DOI.
        logger.warning("Could not fetch the DataCite state of %s: %s", doi, e)
        errors.append(f"Could not fetch the DOI state from DataCite: {e}")
        datacite_doi_state = None
        transition_to = None

    if transition_to and transition_to != datacite_doi_state:
        logger.info("Transition DOI for '%s' from '%s' to '%s'", project, datacite_doi_state, transition_to)
        # https://support.datacite.org/docs/api-create-dois
        # Possible actions:
        # publish - Triggers a state move from draft or registered to findable
        # register - Triggers a state move from draft to registered
        # hide - Triggers a state move from findable to registered

        # We always update metadate on remote datacite endpoint on every
        # DOI state transition.

        try:
            if transition_to not in DataCiteResource.DOI_TRANSITIONS.get(datacite_doi_state, []):
                raise ValueError(f"A transition from '{datacite_doi_state}' to '{transition_to}' is not supported.")
            if transition_to == "draft" and datacite.doi:
                # DataCite does not know the stored DOI, e.g. because it was
                # registered with another DataCite instance or prefix.
                # Creating a new draft would silently replace it.
                raise ValueError(
                    f"This resource already has the DOI {datacite.doi}, but the active DataCite "
                    f"instance does not know it. Check the DataCite configuration."
                )

            publication_year = resolve_publication_year(datacite, remote_attributes)
            rdml_metadata = get_rdml_metadata(project, publication_year=publication_year)

            if transition_to == "draft":
                # Create an identifier in Draft state -> event: None
                transition_result = client.draft_doi(
                    metadata=rdml_metadata,
                    datacite_resource=datacite,
                )
                # draft_doi() returns the validated and draft-saved DOI
                datacite.doi = doi = transition_result

            elif datacite_doi_state == "draft" and transition_to == "registered":
                # Create a Findable DOI -> event: register
                transition_result = client.change_doi_state(
                    doi=doi,
                    state="register",
                    metadata=rdml_metadata,
                    datacite_resource=datacite,
                )
            elif datacite_doi_state == "findable" and transition_to == "registered":
                # Hide a previously findable DOI (state: registered; event: hide):
                transition_result = client.hide_doi(
                    doi=doi,
                    datacite_resource=datacite,
                )
            elif transition_to == "findable":
                # Create a Findable DOI -> event: publish
                transition_result = client.change_doi_state(
                    doi=doi,
                    state="publish",
                    metadata=rdml_metadata,
                    datacite_resource=datacite,
                )

                # Only try to get a citation_snippet for findable DOIs
                sync_citation_snippet = True
            else:
                raise NotImplementedError

        except (ValueError, DataCiteError, HttpError) as e:
            # Incomplete metadata, refused transitions, DataCite rejections.
            logger.warning("DOI transition to '%s' failed for '%s': %s", transition_to, project, e)
            errors.append(e)
        except Exception as e:
            logger.exception("DOI transition to '%s' failed for '%s'", transition_to, project)
            errors.append(e)

        else:
            # If no exceptions are raised, execute this try-else block:
            if transition_to in PUBLIC_STATES and datacite.publication_year is None:
                # From now on the DOI is citable: fix its publicationYear.
                datacite.publication_year = publication_year
            datacite.save()

            if sync_citation_snippet and datacite.doi:
                datacite.citation_snippet = get_citation_snippet(doi)
                datacite.save(update_fields=["citation_snippet"])

            # Redirect to main view without transition url part
            return redirect("doimanager:datacite_manager", resource_id=project.id)

    context = {
        "errors": errors,
        "project": project,
        "datacite": datacite,
        "datacite_doi_state": datacite_doi_state,
        "doi": doi,
        "transition_result": transition_result,
    }

    return TemplateResponse(request, "doimanager/datacite_manager.html", context)
