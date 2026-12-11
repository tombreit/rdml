# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib import admin
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _

from .forms import ResearchResourceAdminForm
from .models import (
    ContributionPosition,
    ContributorPerson,
    CreatorPerson,
    FileInfo,
    RelatedResource,
    ResearchResource,
    Resource,
)


@admin.register(RelatedResource)
class RelatedResourceAdmin(admin.ModelAdmin):
    pass


@admin.register(ContributionPosition)
class ContributionPositionAdmin(admin.ModelAdmin):
    search_fields = ["name"]


@admin.register(ContributorPerson)
class ContributorPersonAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        """
        Hide this model from django admin app list but keep edit and add
        functionality from related model admins alive.
        """
        return False


@admin.register(FileInfo)
class FileInfoAdmin(admin.ModelAdmin):
    pass


class FileInfoInline(admin.StackedInline):
    model = FileInfo
    extra = 0
    classes = ["collapse"]
    verbose_name = "Data files description"


class CreatorPersonInline(admin.StackedInline):
    model = CreatorPerson
    extra = 0
    classes = ["collapse"]
    autocomplete_fields = ["person", "contribution_position", "person_organization"]


class RelatedResourceInline(admin.TabularInline):
    model = RelatedResource
    fk_name = "parent_resource"
    extra = 0
    classes = ["collapse"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        """
        Exclude parent object from selectable child objects.
        https://stackoverflow.com/questions/21337142/django-admin-inlines-get-object-from-formfield-for-foreignkey
        """
        if db_field.name == "child_resource":
            try:
                parent_id = request.resolver_match.kwargs.get("object_id")
                kwargs["queryset"] = Resource.objects.exclude(pk=parent_id)
            except IndexError:
                pass
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class HasDoiListFilter(admin.SimpleListFilter):
    title = _("has DOI")
    parameter_name = "has_doi"

    def lookups(self, request, model_admin):
        return (
            ("True", _("True")),
            ("False", _("False")),
        )

    def queryset(self, request, queryset):
        if self.value() == "False":
            return queryset.filter(dataciteresource__doi__exact=None)
        elif self.value() == "True":
            return queryset.exclude(dataciteresource__doi__exact=None)
        else:
            return queryset


class ResourceBaseAdmin(admin.ModelAdmin):
    save_on_top = False
    change_form_template = "research/admin/change_form.html"

    list_display = [
        "slug",
        "title_en",
        "get_organizational_unit",
        "get_year_start",
        "get_year_completed",
        "get_resource_type",
        "get_doi",
        "is_public",
    ]

    inlines = [
        FileInfoInline,
        CreatorPersonInline,
        RelatedResourceInline,
    ]

    list_filter = [
        "organizational_unit",
        HasDoiListFilter,
        "is_public",
        "updated",
        "curators",
    ]

    search_fields = [
        "title_en",
        "title_de",
        "abstract_en",
        "abstract_de",
        "datacite_resource_type",
    ]

    autocomplete_fields = [
        "publisher",
        "curators",
        "keywords",
        "cv_geographic_areas",
        "research_funding_agency",
        "cv_mode_of_collection",
        "cv_time_dimension",
        "cv_sampling_procedure",
    ]

    filter_horizontal = ("cv_subject_areas",)

    readonly_fields = ("get_doi",)

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "title_en",
                    "title_de",
                    "slug",
                    "get_doi",
                    ("date_start", "date_completed"),
                    (
                        "publisher",
                        "organizational_unit",
                    ),
                    "language",
                    "website",
                )
            },
        ),
        (
            "WORKFLOW",
            {
                "classes": ("collapse",),
                "fields": (
                    "curators",
                    "is_public",
                    ("datacite_resource_type_general", "datacite_resource_type"),
                ),
            },
        ),
        (
            "DESCRIPTIONS",
            {
                "classes": ("collapse",),
                "fields": (
                    "abstract_en",
                    "abstract_de",
                    "cv_subject_areas",
                    "keywords",
                ),
            },
        ),
        (
            "LEGAL ASPECTS",
            {
                "classes": ("collapse",),
                "fields": (
                    "data_protection_concept",
                    "sensitive_information",
                    "ethical_approval",
                    "research_funding_agency",
                    "research_funding_grant_id",
                    "preregistration",
                ),
            },
        ),
        (
            "GEOGRAPHIC AREA",
            {
                "classes": ("collapse",),
                "fields": (
                    "cv_geographic_areas",
                    "geographic_area_specified",
                ),
            },
        ),
        (
            "METHODS",
            {
                "classes": ("collapse",),
                "fields": (
                    "cv_time_dimension",
                    "time_dimension_specified",
                    ("data_collection_start_at", "data_collection_end_at"),
                    "population_universe",
                    "cv_sampling_procedure",
                    "sampling_procedure_specified",
                    "sample_size",
                    "sample_size_specified",
                    "cv_mode_of_collection",
                    "mode_of_collection_specified",
                ),
            },
        ),
        (
            "ARCHIVING & ACCESS",
            {
                "classes": ("collapse",),
                "fields": (
                    "archiving_access_availability",
                    "archiving_access_embargo_until",
                    "archiving_access_license",
                    "archiving_access_remarks",
                    "archiving_access_publications",
                    "study_documentation",
                ),
            },
        ),
    )

    def get_queryset(self, request):
        """
        For performance reasons, we use modify the initial queryset.
        """
        queryset = super().get_queryset(request)
        queryset = queryset.select_related(
            "organizational_unit",
            "dataciteresource",
        )

        return queryset

    @admin.display(description="Type")
    def get_resource_type(self, obj):
        return format_html(
            "{}/<br>{}", obj.get_datacite_resource_type_general_display(), f"{obj.datacite_resource_type or 'unset'}"
        )

    @admin.display(description="OU")
    def get_organizational_unit(self, obj):
        if obj.organizational_unit.abbr:
            return format_html(
                '<span title="{title}">{abbr}</span>',
                title=obj.organizational_unit,
                abbr=obj.organizational_unit.abbr,
            )
        else:
            return obj.organizational_unit

    @admin.display(description="DOI")
    def get_doi(self, obj):
        if obj.dataciteresource.doi:
            doi_img_url = static("img/doi-logo.svg")
            return format_html(
                """<span style="
                    background-color: var(--object-tools-hover-bg); 
                    border-radius: 10px;
                    font-size: smaller;
                    color: white;
                    padding: 2px 4px;
                    white-space: nowrap;
                    display: block; 
                    text-align: center;
                ">
                    <img style="margin-right: 5px; height: 1.2em;" src="{}">
                    <br>
                    {}
                </span>""",
                doi_img_url,
                obj.dataciteresource.doi,
            )

    @admin.display(
        description="Started",
        ordering="date_start",
    )
    def get_year_start(self, obj):
        if obj.date_start:
            return f"{obj.date_start:%Y}"

    @admin.display(
        description="Completed",
        ordering="date_completed",
    )
    def get_year_completed(self, obj):
        if obj.date_completed:
            return f"{obj.date_completed:%Y}"

    def has_change_permission(self, request, obj=None):
        if obj:
            return super().has_change_permission(request, obj) or obj.curators.filter(id=request.user.id).exists()

    def has_delete_permission(self, request, obj=None):
        if obj and request.user.is_superuser:
            return True


class UnreachableUrlFilter(admin.SimpleListFilter):
    """Resources with a URL that failed the daily check twice in a row (rdml.notifications.linkchecks)."""

    title = "unreachable URL"
    parameter_name = "unreachable_url"

    def lookups(self, request, model_admin):
        return [("yes", "Yes")]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            from rdml.notifications.models import LinkCheck

            return queryset.filter(pk__in=LinkCheck.objects.broken().values("resource_id"))
        return queryset


@admin.register(ResearchResource)
class ResourceAdmin(ResourceBaseAdmin):
    form = ResearchResourceAdminForm
    list_filter = [*ResourceBaseAdmin.list_filter, UnreachableUrlFilter]

    def save_related(self, request, form, formsets, change):
        """Saves the curators (m2m) and the inlines, then notifies: new resource, new curators,
        published, DOI metadata outdated."""
        from rdml.notifications import events

        resource = form.instance
        curators_before = set(resource.curators.values_list("pk", flat=True)) if change else set()
        super().save_related(request, form, formsets, change)
        if not change:
            events.resource_created(resource, request.user)
        events.curators_changed(resource, curators_before, request.user)
        if "is_public" in form.changed_data and resource.is_public:
            events.resource_published(resource, request.user)
        if change:
            events.doi_metadata_changed(resource, events.changed_doi_fields(form, formsets), request.user)
