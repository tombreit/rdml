# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib import admin, messages
from django.contrib.auth.views import LoginView, redirect_to_login
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _

from rdml.accounts.views import LogoutView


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

    def login(self, request, extra_context=None):
        """No login form of its own: everybody logs in at LOGIN_URL (/accounts/login/).

        Django has no setting for this: the admin always sends to ``admin:login``.
        Its own form refused users without staff status as if the password were
        wrong; they land on My resources instead (e.g. curators with old links).
        """
        next_url = LoginView().get_redirect_url(request) or reverse("admin:index", current_app=self.name)
        if self.has_permission(request):
            return redirect(next_url)
        if request.user.is_authenticated:
            # Not to the login: it forwards logged-in users to next, back here (a loop).
            messages.info(request, _("The backend is for administrators. Your research resources are here."))
            return redirect("workspace:home")
        return redirect_to_login(next_url)

    def logout(self, request, extra_context=None):
        """The site's logout: "Logged out", and "Log in again" leads to LOGIN_URL."""
        return LogoutView.as_view()(request)
