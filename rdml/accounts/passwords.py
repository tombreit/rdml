# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Local passwords, without LDAP (``AUTH_LDAP=False``): the link to set one.

The same link sets the first password of a new account and replaces a
forgotten one: Django's password reset (rdml.accounts.urls).

The emails with the link are account emails
(:py:class:`~rdml.notifications.models.AccountEmail`): queued with
``rdml.notifications.services.queue_account_email``, sent by the task
consumer, always to the person. They are no notifications, so a test drive
never redirects them, and their text is never stored: the link would let
anyone who reads it set the person's password.
"""

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sites.models import Site
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

# Per AccountEmail.Kind: <prefix>_subject.txt and <prefix>_email.txt.
TEMPLATES = {
    "new_account": "accounts/new_account",
    "password_reset": "accounts/password_reset",
}


def link_days():
    """How many days a link works: ``PASSWORD_RESET_TIMEOUT``, 3 days by default."""
    return settings.PASSWORD_RESET_TIMEOUT // (24 * 60 * 60)


def account_email_message(account_email):
    """The email of ``account_email``, with a link made now: it works once, for :py:func:`link_days`."""
    user = account_email.user
    context = {
        "email": user.email,
        # As the links in notification emails: https://<Site domain>/…
        "domain": Site.objects.get_current().domain,
        "protocol": "https",
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
        "subject_prefix": settings.EMAIL_SUBJECT_PREFIX,
        "link_days": link_days(),
    }
    prefix = TEMPLATES[account_email.kind]
    # One line: a line break in a header raises ValueError.
    subject = " ".join(render_to_string(f"{prefix}_subject.txt", context).split())
    body = render_to_string(f"{prefix}_email.txt", context)
    headers = {
        # RFC 3834: no out-of-office replies to automatic mail.
        "Auto-Submitted": "auto-generated",
        "X-RDML-Account-Email": account_email.kind,
    }
    return EmailMessage(subject=subject, body=body, to=[account_email.recipient_email], headers=headers)
