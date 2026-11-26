# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib.auth import views as auth_views
from django.shortcuts import resolve_url
from django.template.response import TemplateResponse
from django.utils.http import url_has_allowed_host_and_scheme


class LogoutView(auth_views.LogoutView):
    """Asks first, like the admin's delete pages: GET confirms, POST logs out.

    After logging out it shows "Logged out", as the stock admin does, instead
    of following LOGOUT_REDIRECT_URL (which stays for the admin's own logout).
    """

    http_method_names = ["get", "post", "options"]
    template_name = "accounts/logged_out.html"

    def get(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().get(request, *args, **kwargs)  # Already logged out.
        return TemplateResponse(request, "accounts/logout.html", {"back_url": self.back_url()})

    def back_url(self):
        """Where "No, take me back" leads: the page the user came from (the admin
        uses history.back()), if it is on this site; else My resources."""
        referer = self.request.headers.get("referer", "")
        if url_has_allowed_host_and_scheme(referer, {self.request.get_host()}, self.request.is_secure()):
            return referer
        return resolve_url("workspace:home")

    def get_default_redirect_url(self):
        return self.request.path
