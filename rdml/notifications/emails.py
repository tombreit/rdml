# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Plain-text notification emails with Django's standard tools (PLANS/notifications.md, §9.2).

Templates, all wrapped in ``{% autoescape off %}`` (plain text, not HTML):

- ``notifications/email/<kind>_subject.txt``: one line
- ``notifications/email/<kind>.txt``: the body, extending ``base.txt``
- ``notifications/email/signature.txt``: appended after the ``-- `` delimiter
"""

from urllib.parse import urlencode

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse

# The standard signature delimiter: dash, dash, space. Built here, not in a
# template, where an editor might strip the trailing space.
SIGNATURE_DELIMITER = "-- "


def absolute_url(path):
    """``https://<Site domain><path>``, like the landing page URLs of DOIs."""
    return f"https://{Site.objects.get_current().domain}{path}"


def tidy(text):
    """Strip trailing spaces and leading/trailing blank lines; at most one blank line in a row."""
    lines = []
    for line in text.splitlines():
        line = line.rstrip()
        if not line and (not lines or not lines[-1]):
            continue
        lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def data_steward_email():
    from ..organization.models import Branding

    branding = Branding.objects.first()
    return branding.data_steward_email if branding else ""


def open_query(notification):
    """``?open=<section ids>``: the edit page opens the sections the notification is about."""
    sections = notification.context.get("open") or []
    return "?" + urlencode({"open": ",".join(sections)}, safe=",") if sections else ""


def email_context(notification):
    from ..organization.models import Branding

    branding = Branding.objects.first()
    user = notification.recipient_user
    resource = notification.resource
    context = {
        "notification": notification,
        "context": notification.context,
        "is_user": user is not None,
        "recipient_name": (user.get_full_name() if user else "") or "",
        "organization": branding.organization_name if branding else "",
        "data_steward_email": branding.data_steward_email if branding else "",
        "home_url": absolute_url(reverse("workspace:home")),
        "guide_url": absolute_url("/docs/onboarding.html"),
        "settings_url": absolute_url(reverse("admin:notifications_notificationsettings_changelist")),
    }
    if resource is not None:
        context.update(
            {
                "resource": resource,
                "edit_url": absolute_url(
                    reverse("workspace:resource_edit", args=[resource.pk]) + open_query(notification)
                ),
                "admin_url": absolute_url(reverse("admin:research_researchresource_change", args=[resource.pk])),
                "landing_page_url": absolute_url(reverse("doiresolver:landing-page", args=[resource.pk])),
                "doi_manager_url": absolute_url(reverse("doimanager:datacite_manager", args=[resource.pk])),
            }
        )
    return context


def render_subject(notification, context):
    subject = render_to_string(f"notifications/email/{notification.kind}_subject.txt", context)
    # One line: a line break in a header raises ValueError.
    return settings.EMAIL_SUBJECT_PREFIX + " ".join(subject.split())


def render_body(notification, context):
    body = tidy(render_to_string(f"notifications/email/{notification.kind}.txt", context))
    signature = tidy(render_to_string("notifications/email/signature.txt", context))
    return f"{body}\n\n{SIGNATURE_DELIMITER}\n{signature}\n"


def build_message(notification):
    """The email of ``notification``: one recipient, Reply-To the data steward (for users)."""
    context = email_context(notification)
    steward = context["data_steward_email"]
    return EmailMessage(
        subject=render_subject(notification, context),
        body=render_body(notification, context),
        to=[notification.recipient_email],
        reply_to=[steward] if steward and notification.recipient_user_id else None,
        headers={
            # RFC 3834: no out-of-office replies to automatic mail.
            "Auto-Submitted": "auto-generated",
            "X-RDML-Notification": notification.kind,
        },
    )
