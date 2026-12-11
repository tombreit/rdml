# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib import admin


class RDAdminSite(admin.AdminSite):
    def each_context(self, request):
        from rdml.organization.models import Branding

        context = super().each_context(request)

        branding = Branding.objects.first()
        if branding:
            context.update(
                {
                    "site_header": f"{branding.organization_abbr} Research Data Management",
                    "site_title": f"{branding.organization_abbr} Research Data Management",
                    "index_title": f"Welcome to the {branding.organization_name} Research Data Management Portal",
                }
            )
        return context

    def index(self, request, extra_context=None):
        from rdml.notifications.admin import index_overview

        extra_context = {**(extra_context or {}), "notifications": index_overview(request)}
        return super().index(request, extra_context)
