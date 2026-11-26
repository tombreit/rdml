# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from functools import reduce
from operator import or_

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse

MAX_QUERY_LENGTH = 100
MAX_TERMS = 5
PER_PAGE = 20


def lookup_response(request, queryset, search_fields, label=str):
    """The JSON a lookup widget asks for, like the admin's ``AutocompleteJsonView``.

    ``?q=`` holds up to five search terms; each must match one of
    ``search_fields`` (``icontains``). ``?page=`` pages through the results.

    :param queryset: Already limited to what the user may see.
    :param label: The text of a result; use the form field's ``label_from_instance``.
    :return: ``{"results": [{"id", "text"}], "more": bool}``
    """
    terms = request.GET.get("q", "")[:MAX_QUERY_LENGTH].split()[:MAX_TERMS]
    for term in terms:
        queryset = queryset.filter(reduce(or_, (Q(**{f"{field}__icontains": term}) for field in search_fields)))
    ordering = queryset.query.order_by or queryset.model._meta.ordering
    queryset = queryset.order_by(*ordering, "pk")

    page = Paginator(queryset, PER_PAGE).get_page(request.GET.get("page"))
    return JsonResponse(
        {
            "results": [{"id": str(obj.pk), "text": label(obj)} for obj in page],
            "more": page.has_next(),
        }
    )
