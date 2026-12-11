# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from functools import wraps
from urllib.parse import urlencode

from auditlog.models import LogEntry
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import FieldDoesNotExist, PermissionDenied
from django.core.paginator import Paginator
from django.db import models, transaction
from django.db.models import Count, Q
from django.forms import all_valid
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from rdml.core.decorators import enforce_csp, restrict_to_ip_range
from rdml.notifications import events
from rdml.notifications.linkchecks import field_label, unreachable
from rdml.notifications.models import Notification
from rdml.notifications.reminders import latest_reminder
from rdml.notifications.services import dismiss
from rdml.research.models import CreatorPerson, FileInfo, ResearchResource
from rdml.ui.lookups import lookup_response
from rdml.ui.sections import OPEN, WARNING, Notice, ReadOnlyField, bind_sections, parse_open_ids

from .completeness import active_checks, completeness, prefetches, unmet
from .forms import (
    CreatorFormSet,
    CuratorsField,
    FileFormSet,
    ResourceAdminEditForm,
    ResourceCreateForm,
    ResourceEditForm,
)
from .resources import (
    LOOKUPS,
    NEW_RESOURCE_SECTIONS,
    RESOURCE_SECTIONS,
    doi_display,
    field_markers,
    get_doi_issues,
    get_resource_notices,
    readonly_values,
)

SECTION_IDS = {section.id for section in RESOURCE_SECTIONS}

# Administrators: they edit every resource, its identifier and curators.
CHANGE_PERMISSION = "research.change_researchresource"
ADD_PERMISSION = "research.add_researchresource"
CURATOR_SEARCH_FIELDS = ("first_name", "last_name", "email")
# Unread notifications listed on My resources; the edit page lists a resource's latest.
NOTIFICATIONS_ON_HOME = 10
NOTIFICATIONS_ON_EDIT_PAGE = 5


def workspace_page(view_func):
    """Logged in, from an allowed IP range, never cached, CSP enforced."""
    return login_required(restrict_to_ip_range(never_cache(enforce_csp(view_func))))


def permission_page(*perms):
    """A workspace page for users with one of ``perms``; others get a 403."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not any(request.user.has_perm(perm) for perm in perms):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        wrapper.checks_permission = True
        return workspace_page(wrapper)

    return decorator


def editable_resources(user):
    """The resources ``user`` may edit here: those they curate, or all with the admin's change permission."""
    resources = ResearchResource.objects.all()
    if user.has_perm(CHANGE_PERMISSION):
        return resources
    return resources.filter(curators=user)


def editable_resource(view_func):
    """The only access check of resource views: ``view_func(request, resource, ...)``.

    Unknown resources and resources the user may not edit are both a 404:
    the response never tells whether a resource exists.
    """

    @wraps(view_func)
    def wrapper(request, pk, *args, **kwargs):
        resources = editable_resources(request.user).select_related(
            "organizational_unit", "publisher", "dataciteresource"
        )
        resource = get_object_or_404(resources, pk=pk)
        return view_func(request, resource, *args, **kwargs)

    wrapper.checks_resource_access = True
    return workspace_page(wrapper)


def own_notifications(view_func):
    """The only access check of notification views: ``view_func(request, notifications, ...)``.

    ``notifications`` holds the user's own notifications only; others' are a 404.
    """

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        return view_func(request, Notification.objects.filter(recipient_user=request.user), *args, **kwargs)

    wrapper.checks_notification_access = True
    return workspace_page(wrapper)


def resource_log_entries(resource):
    """Audit log entries of ``resource`` and of its creator and file rows, newest first."""
    rows = ContentType.objects.get_for_models(CreatorPerson, FileInfo).values()
    return (
        LogEntry.objects.filter(
            Q(content_type=ContentType.objects.get_for_model(ResearchResource), object_pk=str(resource.pk))
            | Q(content_type__in=rows, additional_data__resource=str(resource.pk))
        )
        .select_related("actor", "content_type")
        .order_by("-timestamp")
    )


def person_name(user):
    if user is None:
        return _("Research Data Management (automatic)")
    return user.get_full_name() or user.email


def resource_totals():
    """How many resources there are, each number a link to its list (was the dashboard).

    For My resources of users who may edit every resource. ``{block: [ReadOnlyField]}``.
    """
    totals = ResearchResource.objects.aggregate(
        all=Count("pk"),
        with_doi=Count("pk", filter=Q(dataciteresource__doi__isnull=False)),
        public=Count("pk", filter=Q(is_public=True)),
    )
    backend = reverse("admin:research_researchresource_changelist")

    def line(label, count, url):
        return ReadOnlyField(label, format_html('<a href="{}">{}</a>', url, count))

    return {
        "backend": [
            line(_("Resources"), totals["all"], backend),
            line(_("With DOI"), totals["with_doi"], f"{backend}?has_doi=True"),
            line(_("Without DOI"), totals["all"] - totals["with_doi"], f"{backend}?has_doi=False"),
        ],
        "public": [
            line(_("Public"), totals["public"], reverse("doiresolver:doi-list")),
            line(_("Not public"), totals["all"] - totals["public"], f"{backend}?is_public__exact=0"),
        ],
    }


@workspace_page
def home(request):
    """My resources: the resources the user curates (admins see only theirs as well),
    and for admins the numbers of all resources."""
    checks = active_checks()
    resources = (
        ResearchResource.objects.filter(curators=request.user)
        .select_related("organizational_unit", "dataciteresource", "archiving_access_availability")
        .prefetch_related("link_checks", *prefetches(checks))
        .order_by("title_en")
    )
    rows = [
        {
            "resource": resource,
            "doi": doi_display(resource),
            "completeness": completeness(resource, checks),
            "unreachable": [field_label(field) for field in unreachable(resource)],
        }
        for resource in resources
    ]
    inbox = Notification.objects.filter(recipient_user=request.user).unread().select_related("resource")
    context = {
        "rows": rows,
        "notifications": list(inbox[:NOTIFICATIONS_ON_HOME]),
        "notifications_unread": inbox.count(),
    }
    if request.user.has_perm(CHANGE_PERMISSION):
        context["totals"] = resource_totals()
    return TemplateResponse(request, "workspace/home.html", context)


def edit_url(resource, open_ids=(), anchor=""):
    url = reverse("workspace:resource_edit", args=[resource.pk])
    if open_ids:
        url += "?" + urlencode({"open": ",".join(open_ids)}, safe=",")
    if anchor in SECTION_IDS:
        url += f"#{anchor}"
    return url


@editable_resource
def resource_edit(request, resource):
    # Before binding: validation changes the instance in place.
    title = resource.title_en
    issues = get_doi_issues(resource)
    notices = get_resource_notices(issues)
    readonly = readonly_values(resource, issues)
    # Recommended fields (D4): simple checks are flagged and counted by
    # bind_sections() from the form; compound ones (creators) from the stored rows.
    checks = active_checks()
    compound = [check for check in checks if not check.is_simple]
    compound_unmet = unmet(resource, compound)
    for field, row in unreachable(resource).items():
        message = _(
            "Unreachable since %(date)s: Research Data Management could not reach %(url)s from its server "
            "(checked daily). If the link works in your browser, nothing needs to be done."
        ) % {"date": timezone.localdate(row.failing_since).isoformat(), "url": row.url}
        notices.append(Notice(WARNING, message, field))
    if (reminder := latest_reminder(resource)) and (still_open := len(unmet(resource, checks))):
        message = ngettext(
            "Reminder of %(date)s: %(count)d recommended item is still open.",
            "Reminder of %(date)s: %(count)d recommended items are still open.",
            still_open,
        ) % {"date": timezone.localdate(reminder.created).isoformat(), "count": still_open}
        notices.append(Notice(OPEN, message))
    pointed_out = {notice.target for notice in notices}  # e.g. "A DOI needs at least one creator."
    notices += [
        Notice(OPEN, str(check.message), check.section) for check in compound_unmet if check.section not in pointed_out
    ]

    data = request.POST if request.method == "POST" else None
    open_ids = parse_open_ids((data or request.GET).get("open"), RESOURCE_SECTIONS)
    lookup_urls = {name: reverse("workspace:resource_lookup", args=[resource.pk, name]) for name in LOOKUPS}
    # Curators never get the administrators' fields: an explicit choice, not a field filter.
    if request.user.has_perm(CHANGE_PERMISSION):
        form_class = ResourceAdminEditForm
        lookup_urls["curators"] = reverse("workspace:curator_lookup")
    else:
        form_class = ResourceEditForm
    form = form_class(data, instance=resource, lookup_urls=lookup_urls)
    formsets = {
        "creators": CreatorFormSet(data, instance=resource, prefix="creators"),
        "files": FileFormSet(data, instance=resource, prefix="files"),
    }

    if data is not None:
        form_valid = form.is_valid()
        if all_valid(formsets.values()) and form_valid:
            curators_before = set(resource.curators.values_list("pk", flat=True))
            with transaction.atomic():
                form.save()
                for formset in formsets.values():
                    formset.save()
                events.curators_changed(resource, curators_before, request.user)
                changed = events.changed_doi_fields(form, formsets.values())
                events.doi_metadata_changed(resource, changed, request.user)
            messages.success(request, _("Changes saved."))
            return redirect(edit_url(resource, open_ids, data.get("anchor", "")))

    sections = bind_sections(
        RESOURCE_SECTIONS,
        form=form,
        formsets=formsets,
        readonly_values=readonly,
        notices=notices,
        open_ids=open_ids or [RESOURCE_SECTIONS[0].id],
        markers=field_markers(resource),
        recommended={check.field for check in checks if check.is_simple},
    )
    compound_met = len(compound) - len(compound_unmet)
    curators = list(resource.curators.all())
    last_entry = (
        resource_log_entries(resource).filter(action__in=[LogEntry.Action.CREATE, LogEntry.Action.UPDATE]).first()
    )
    # Status: the icons of the field markers, once the resource is public / has a DOI.
    if resource.is_public:
        landing_page = reverse("doiresolver:landing-page", args=[resource.pk])
        visibility = ReadOnlyField(
            _("Visibility"),
            format_html(
                '<i class="fa-solid fa-globe" aria-hidden="true"></i> <a href="{}">{}</a>', landing_page, _("Public")
            ),
        )
    else:
        visibility = readonly["is_public"]
    doi = readonly["doi"]
    datacite = getattr(resource, "dataciteresource", None)  # Not every resource has one.
    if datacite and datacite.doi:
        doi = ReadOnlyField(
            doi.label,
            format_html('<img class="ui-marker__image" src="{}" alt=""> {}', static("img/doi-logo.svg"), doi.value),
        )
    context = {
        "resource": resource,
        "title": title,
        "form": form,
        "sections": sections,
        "open_ids": ",".join(section.id for section in sections if section.is_open),
        "visibility": visibility,
        "status": [
            visibility,
            doi,
            ReadOnlyField(_("Curators"), ", ".join(person_name(user) for user in curators)),
        ],
        # The live count (counters.js) adds the fields filled in to "base".
        "completeness": {
            "base": compound_met,
            "value": sections.recommended_filled + compound_met,
            "max": sections.recommended_total + len(compound),
        },
        "is_admin_view": request.user not in curators,
        "notifications": list(
            Notification.objects.filter(recipient_user=request.user, resource=resource)[:NOTIFICATIONS_ON_EDIT_PAGE]
        ),
        "last_entry": last_entry,
        "last_editor": person_name(last_entry.actor) if last_entry else "",
    }
    return TemplateResponse(request, "workspace/resource_edit.html", context)


@permission_page(ADD_PERMISSION)
def resource_new(request):
    """A new research resource: title, identifier, publisher, unit, curators. Then its edit page."""
    data = request.POST if request.method == "POST" else None
    form = ResourceCreateForm(data, lookup_urls={"curators": reverse("workspace:curator_lookup")})
    if data is not None and form.is_valid():
        with transaction.atomic():
            resource = form.save()
            events.resource_created(resource, request.user)
            events.curators_changed(resource, set(), request.user)
        messages.success(request, _("Research resource created. Complete its record, or leave it to its curators."))
        return redirect(edit_url(resource))

    sections = bind_sections(NEW_RESOURCE_SECTIONS, form=form, open_ids=[NEW_RESOURCE_SECTIONS[0].id])
    return TemplateResponse(request, "workspace/resource_new.html", {"form": form, "sections": sections})


def redirect_back(request):
    """To the page the form was on (``next``), if it is ours; else My resources."""
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(next_url)
    return redirect("workspace:home")


@require_POST
@own_notifications
def notification_dismiss(request, notifications, notification_pk):
    """Mark one of the user's notifications as read (D17: the only way besides *Dismiss all*)."""
    notification = get_object_or_404(notifications, pk=notification_pk)
    dismiss(notifications.filter(pk=notification.pk))
    return redirect_back(request)


@require_POST
@own_notifications
def notifications_dismiss_all(request, notifications):
    dismiss(notifications)
    return redirect_back(request)


@require_GET
@permission_page(ADD_PERMISSION, CHANGE_PERMISSION)
def curator_lookup(request):
    """JSON for the curators field: active users, by name or email address."""
    field = CuratorsField()
    return lookup_response(request, field.queryset, CURATOR_SEARCH_FIELDS, label=field.label_from_instance)


@require_GET
@editable_resource
def resource_lookup(request, resource, name):
    """JSON for a lookup widget: the field's own queryset, searched by the fields in LOOKUPS."""
    if name not in LOOKUPS:
        raise Http404
    queryset = ResourceEditForm.base_fields[name].queryset
    return lookup_response(request, queryset, LOOKUPS[name])


@editable_resource
def resource_history(request, resource):
    page = Paginator(resource_log_entries(resource), 50).get_page(request.GET.get("page"))
    entries = [
        {
            "entry": entry,
            "who": person_name(entry.actor),
            "what": describe_entry(entry),
            "changes": describe_changes(entry),
        }
        for entry in page
    ]
    context = {
        "resource": resource,
        "edit_url": edit_url(resource),
        "page": page,
        "entries": entries,
    }
    return TemplateResponse(request, "workspace/resource_history.html", context)


def describe_entry(entry):
    """What happened, e.g. "Changed the resource", "Added creator Example, Ada"."""
    verb = {
        LogEntry.Action.CREATE: _("Added"),
        LogEntry.Action.DELETE: _("Removed"),
    }.get(entry.action, _("Changed"))
    model = entry.content_type.model_class()
    if model is None or issubclass(model, ResearchResource._meta.concrete_model):
        return f"{verb} {_('the resource')}"
    return f"{verb} {model._meta.verbose_name.lower()} {entry.object_repr}"


def describe_changes(entry):
    """``[(field label, old, new)]`` of a log entry.

    Values as auditlog displays them (choices, related objects), dates as
    stored (YYYY-MM-DD); for many-to-many changes the removed or added objects.
    """
    model = entry.content_type.model_class()
    display = entry.changes_display_dict if model else {}
    changes = []
    for name, change in entry.changes_dict.items():
        try:
            field = model._meta.get_field(name)
        except (AttributeError, FieldDoesNotExist):
            field = None  # The model or field no longer exists.
        label = getattr(field, "verbose_name", name)
        if isinstance(change, dict):  # many-to-many
            objects = ", ".join(change.get("objects", []))
            old, new = (objects, "") if change.get("operation") == "delete" else ("", objects)
        elif isinstance(field, models.DateField) and not isinstance(field, models.DateTimeField):
            old, new = change
        else:
            old, new = display.get(label, change)
        changes.append((label, "" if old == "None" else old, "" if new == "None" else new))
    return changes
