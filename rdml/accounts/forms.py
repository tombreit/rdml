# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import datetime

from django.contrib.auth import forms as auth_forms
from django.contrib.auth.forms import UserCreationForm as BaseUserCreationForm
from django.utils import timezone

from .models import CustomUser

# At most one "Forgot your password?" email per person in this time: a script
# cannot flood their mailbox. Further requests meanwhile send nothing.
RESET_EMAIL_INTERVAL = datetime.timedelta(minutes=5)


class CustomUserCreationForm(BaseUserCreationForm):
    class Meta:
        model = CustomUser
        fields = ["email"]


class PasswordResetForm(auth_forms.PasswordResetForm):
    """Queues the link to set a password: forgotten, or never set.

    Only without LDAP (rdml.accounts.urls), where every account is local.
    Unlike Django's form, it also finds users without a password: curators
    added in *My resources* who have not set one yet.

    The task consumer sends it (rdml.accounts.passwords), not the request: the
    page does not wait for the mail server.
    """

    def get_users(self, email):
        return CustomUser._default_manager.filter(email__iexact=email, is_active=True)

    def save(self, **kwargs):
        """Queue an account email for each user; the view's email options do not apply."""
        from rdml.notifications.models import AccountEmail
        from rdml.notifications.services import queue_account_email

        since = timezone.now() - RESET_EMAIL_INTERVAL
        for user in self.get_users(self.cleaned_data["email"]):
            if user.account_emails.filter(kind=AccountEmail.Kind.PASSWORD_RESET, created__gte=since).exists():
                continue
            queue_account_email(user, AccountEmail.Kind.PASSWORD_RESET)
