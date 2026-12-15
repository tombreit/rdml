# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from rdml.core.decorators import enforce_csp, restrict_to_ip_range

from .forms import PasswordResetForm
from .views import LogoutView, without_directory

app_name = "accounts"


def local_passwords(view):
    """Setting a password: only without LDAP, and from the allowed networks, as the login."""
    return without_directory(restrict_to_ip_range(enforce_csp(view)))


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
    # Without LDAP: "Forgot your password?", and the first password of a new
    # account: the links in account emails (rdml.accounts.passwords).
    path(
        "password_reset/",
        local_passwords(
            auth_views.PasswordResetView.as_view(
                form_class=PasswordResetForm,  # queues an account email, rdml.accounts.passwords
                template_name="accounts/password_reset_form.html",
                success_url=reverse_lazy("accounts:password_reset_done"),
            )
        ),
        name="password_reset",
    ),
    path(
        "password_reset/done/",
        local_passwords(auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html")),
        name="password_reset_done",
    ),
    # Sets the password and logs the person in: they land in My resources.
    path(
        "reset/<uidb64>/<token>/",
        local_passwords(
            auth_views.PasswordResetConfirmView.as_view(
                template_name="accounts/password_reset_confirm.html",
                post_reset_login=True,
                post_reset_login_backend="django.contrib.auth.backends.ModelBackend",
                success_url=reverse_lazy("workspace:home"),
            )
        ),
        name="password_reset_confirm",
    ),
]
