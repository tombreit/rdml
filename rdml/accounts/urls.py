# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib.auth import views as auth_views
from django.urls import path

from rdml.core.decorators import enforce_csp, restrict_to_ip_range

from .views import LogoutView

app_name = "accounts"

urlpatterns = [
    # Restricted to the allowed IP ranges: this is the only unauthenticated
    # entry point into the LDAP/AD directory and is otherwise unthrottled.
    path(
        "login/",
        restrict_to_ip_range(
            enforce_csp(
                auth_views.LoginView.as_view(template_name="accounts/login.html", redirect_authenticated_user=True)
            )
        ),
        name="login",
    ),
    # GET asks, POST logs out. Not IP-restricted: logging out is always allowed.
    path("logout/", enforce_csp(LogoutView.as_view()), name="logout"),
]
