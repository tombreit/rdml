# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.http import Http404
from django.template.response import TemplateResponse

from ..research.models.base_models import Resource
from ..workspace.views import editable_resources


def landing_page_list(request):
    resources_public = Resource.public_objects.select_related(
        "organizational_unit",
        "dataciteresource",
    ).all()
    resources_all_count = Resource.objects.count()
    context = {
        "resources_all_count": resources_all_count,
        "resources_public": resources_public,
        "resources_suppressed_count": resources_all_count - resources_public.count(),
    }

    return TemplateResponse(request, "doiresolver/landing_page_listing.html", context)


def landing_page(request, identifier=None, pk_uuid=None):
    # print(f"landing_page called with {identifier=}, {pk_uuid=}")
    try:
        resource_qs = Resource.public_objects.select_related(
            "organizational_unit", "dataciteresource", "publisher"
        ).prefetch_related("keywords")

        if identifier:
            resource = resource_qs.get(slug__exact=identifier)
        elif pk_uuid:
            resource = resource_qs.get(id=str(pk_uuid))
    except Resource.DoesNotExist:
        # Do not interpolate the requested identifier into the message: it is
        # user supplied and is rendered by the 404 template. The link to the
        # listing of resolvable DOIs lives in that template.
        raise Http404("The requested resource does not exist.")

    context = {
        "resource": resource,
        "can_edit": request.user.is_authenticated and editable_resources(request.user).filter(pk=resource.pk).exists(),
    }

    return TemplateResponse(request, "doiresolver/landing_page.html", context)
