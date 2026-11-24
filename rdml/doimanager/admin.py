# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

# import json
from django import forms
from django.contrib import admin, messages
from django.contrib.sites.models import Site
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from . import services
from .metadata import landing_page_url
from .models import DataCiteBatchRun, DataCiteConfiguration, DataCiteResource

# from ..core.helpers import json_html_highlighter

BATCH_PERMISSION = "doimanager.run_datacite_batch"


@admin.register(DataCiteResource)
class DataCiteResourceAdmin(admin.ModelAdmin):
    save_on_top = False
    # change_form_template = "doimanager/admin/change_form.html"
    change_list_template = "doimanager/admin/dataciteresource_change_list.html"

    readonly_fields = [
        "citation_snippet",
        # 'doi',
        "publication_year",
        "last_pushed_at",
        "last_push_run",
        "created",
        "updated",
    ]

    # def get_list_display(self, request):
    #     """
    #     Return a sequence containing the fields to be displayed on the
    #     changelist.
    #     """
    #     res = self.list_display
    #     return res

    list_display = [
        "__str__",
        "publication_year",
        "last_pushed_at",
        "created",
        "updated",
    ]
    # fieldsets = (
    #     ('READONLY', {
    #         'classes': ('collapse',),
    #         'fields': (
    #             'citation_snippet',
    #             'datacite_history_formatted',
    #         ),
    #     }),
    # )

    # @admin.display(description="DataCite Response History")
    # def datacite_history_formatted(self, instance):
    #     """Function to display pretty version of our data"""
    #     json_data = json.dumps(instance.datacite_history, sort_keys=True, indent=2)
    #     return json_html_highlighter(json_data)

    def changelist_view(self, request, extra_context=None):
        extra_context = {**(extra_context or {}), "can_run_batch": request.user.has_perm(BATCH_PERMISSION)}
        return super().changelist_view(request, extra_context)

    def response_change(self, request, obj):
        # if "_datacite_handler" in request.POST:
        #     res = DataCite(obj.id, obj.doi)
        #     res = res.manage_doi()
        #     obj.save()
        #     self.message_user(request, f"Successfully registered DOI ")
        #     return HttpResponseRedirect(".")
        return super().response_change(request, obj)


class DataCiteConfigurationForm(forms.ModelForm):
    """
    Never render the stored DataCite password back to the browser.

    The field is submitted empty and left untouched unless a new value is
    entered, so editing any other field does not wipe the credential.
    """

    backend_password = forms.CharField(
        widget=forms.PasswordInput(render_value=False),
        required=False,
        help_text="Leave empty to keep the current password.",
    )

    class Meta:
        model = DataCiteConfiguration
        fields = "__all__"

    def clean_backend_password(self):
        return self.cleaned_data.get("backend_password") or self.instance.backend_password


@admin.register(DataCiteConfiguration)
class DataCiteConfigurationAdmin(admin.ModelAdmin):
    form = DataCiteConfigurationForm


class BatchRunStartForm(forms.Form):
    dry_run = forms.BooleanField(
        initial=True,
        required=False,
        label="Dry run",
        help_text="Only compare RDML with DataCite and report what would change. Nothing is sent to DataCite.",
    )


@admin.register(DataCiteBatchRun)
class DataCiteBatchRunAdmin(admin.ModelAdmin):
    """Read-only list of batch runs; runs are started via the "start" view."""

    change_list_template = "doimanager/admin/datacitebatchrun_change_list.html"
    change_form_template = "doimanager/admin/datacitebatchrun_change_form.html"

    list_display = [
        "created",
        "mode",
        "status",
        "started_by",
        "datacite_instance",
        "total",
        "sent",
        "unchanged",
        "skipped",
        "failed",
    ]
    list_filter = ["status", "dry_run", "datacite_instance"]
    fields = [
        "status",
        "dry_run",
        "started_by",
        "datacite_instance",
        "doi_prefix",
        "site_domain",
        "created",
        "started_at",
        "finished_at",
        "total",
        "sent",
        "unchanged",
        "skipped",
        "failed",
        "task_id",
        "log_preview",
    ]
    readonly_fields = fields

    @admin.display(description="Mode", ordering="dry_run")
    def mode(self, obj):
        return "dry run" if obj.dry_run else "live run"

    @admin.display(description="Log")
    def log_preview(self, obj):
        return format_html('<pre style="white-space: pre-wrap; margin: 0;">{}</pre>', services.render_log(obj))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm(BATCH_PERMISSION) or super().has_view_permission(request, obj)

    def has_module_permission(self, request):
        return request.user.has_perm(BATCH_PERMISSION) or super().has_module_permission(request)

    def get_urls(self):
        info = f"{self.opts.app_label}_{self.opts.model_name}"
        return [
            path("start/", self.admin_site.admin_view(self.start_view), name=f"{info}_start"),
            path("<uuid:object_id>/log/", self.admin_site.admin_view(self.log_view), name=f"{info}_log"),
            *super().get_urls(),
        ]

    def _check_permission(self, request):
        if not request.user.has_perm(BATCH_PERMISSION):
            raise PermissionDenied

    def start_view(self, request):
        """GET: what a run would do, with a dry-run switch. POST: queue the run."""
        self._check_permission(request)
        errors, warnings = services.check_can_start()
        form = BatchRunStartForm(request.POST or None)

        if request.method == "POST" and not errors and form.is_valid():
            from .tasks import enqueue_batch

            run = services.create_run(actor=request.user, dry_run=form.cleaned_data["dry_run"])
            enqueue_batch(run)
            self.message_user(request, f"{run} queued.", messages.SUCCESS)
            return redirect("admin:doimanager_datacitebatchrun_change", run.pk)

        configuration = DataCiteConfiguration.objects.filter(is_active=True).first()
        dois = services.dois_with_metadata()
        sample = dois.filter(resource__isnull=False).first()
        context = {
            **self.admin_site.each_context(request),
            "opts": self.opts,
            "title": "Start DataCite batch update",
            "form": form,
            "errors": errors,
            "warnings": warnings,
            "configuration": configuration,
            "is_production": configuration is not None
            and configuration.datacite_instance == DataCiteConfiguration.DataCiteInstance.PRODUCTION,
            "site_domain": Site.objects.get_current().domain,
            "sample_url": landing_page_url(sample.resource) if sample else None,
            "doi_count": dois.count(),
            "matching_count": dois.filter(doi__startswith=f"{configuration.doi_prefix}/").count()
            if configuration
            else 0,
            "recent_runs": DataCiteBatchRun.objects.all()[:5],
        }
        return TemplateResponse(request, "doimanager/admin/datacitebatchrun_start.html", context)

    def log_view(self, request, object_id):
        """The run's log as a file download."""
        self._check_permission(request)
        run = get_object_or_404(DataCiteBatchRun, pk=object_id)
        created = timezone.localtime(run.created)
        filename = f"datacite-batch-{created:%Y%m%d-%H%M}-{'dry' if run.dry_run else 'live'}.log"
        response = HttpResponse(services.render_log(run), content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "can_run_batch": request.user.has_perm(BATCH_PERMISSION),
            "log_url": reverse("admin:doimanager_datacitebatchrun_log", args=[object_id]) if object_id else None,
        }
        return super().changeform_view(request, object_id, form_url, extra_context)

    def changelist_view(self, request, extra_context=None):
        extra_context = {**(extra_context or {}), "can_run_batch": request.user.has_perm(BATCH_PERMISSION)}
        return super().changelist_view(request, extra_context)
