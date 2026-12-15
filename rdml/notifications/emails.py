# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Plain-text notification emails with Django's standard tools (PLANS/notifications.md, §9.2).

Templates, all wrapped in ``{% autoescape off %}`` (plain text, not HTML):

- ``notifications/email/<kind>_subject.txt``: one line
- ``notifications/email/<kind>.txt``: the body, extending ``base.txt``
- ``notifications/email/signature.txt``: the common footer, appended after the
  ``-- `` delimiter: who sends, why the recipient gets the email, the data
  steward address, the main link, the guide, and (only with restricted
  networks) where the links work

During a test drive (D20) the email goes to the test drive addresses instead,
tagged, without Reply-To, and starting with whom it was meant for.
"""

from urllib.parse import urlencode

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse

from ..accounts.directory import uses_directory

# The standard signature delimiter: dash, dash, space. Built here, not in a
# template, where an editor might strip the trailing space.
SIGNATURE_DELIMITER = "-- "
TEST_DRIVE_TAG = "[Test drive] "
TEST_DRIVE_RULE = "-" * 72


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
        "site_url": absolute_url("/"),
        "home_url": absolute_url(reverse("workspace:home")),
        # The guide of the recipient's role, in the docs this installation serves.
        "guide_url": absolute_url("/docs/curators/" if user is not None else "/docs/administrators/"),
        "settings_url": absolute_url(reverse("admin:notifications_notificationsettings_changelist")),
        # As ips_allowed_all in core/middleware.py, but read when rendering.
        "network_restricted": settings.RDML_EDIT_ALLOWED_IP_RANGES != ["*"],
        "uses_directory": uses_directory(),
        # Without LDAP, an account without a password yet. Never a link to set
        # one here: a test drive would hand it to the testers. The account
        # email has it (rdml.accounts.passwords).
        "needs_password": user is not None and not uses_directory() and not user.has_usable_password(),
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


def recipient_line(notification, context):
    name = context["recipient_name"]
    return f"{name} <{notification.recipient_email}>" if name else notification.recipient_email


def test_drive_note(notification, context, reply_to):
    """The head of a test drive email: whom RDML would have sent it to."""
    lines = [
        "Test drive: RDML would have sent this email to",
        f"  To:        {recipient_line(notification, context)}",
    ]
    if reply_to:
        lines.append(f"  Reply-To:  {', '.join(reply_to)}")
    return "\n".join([*lines, TEST_DRIVE_RULE, "", ""])


def build_message(notification, *, redirect_to=None):
    """The email of ``notification``: one recipient, Reply-To the data steward (for users).

    :param redirect_to: The test drive addresses (D20): the email goes to them
        instead, tagged, without Reply-To (replies must not reach the data
        steward), and its body starts with whom it was meant for.
    """
    context = email_context(notification)
    steward = context["data_steward_email"]
    reply_to = [steward] if steward and notification.recipient_user_id else None
    subject = render_subject(notification, context)
    body = render_body(notification, context)
    headers = {
        # RFC 3834: no out-of-office replies to automatic mail.
        "Auto-Submitted": "auto-generated",
        "X-RDML-Notification": notification.kind,
    }
    if redirect_to:
        prefix = settings.EMAIL_SUBJECT_PREFIX
        subject = prefix + TEST_DRIVE_TAG + subject.removeprefix(prefix)
        body = test_drive_note(notification, context, reply_to) + body
        headers["X-RDML-Original-To"] = notification.recipient_email
        return EmailMessage(subject=subject, body=body, to=list(redirect_to), headers=headers)
    return EmailMessage(
        subject=subject, body=body, to=[notification.recipient_email], reply_to=reply_to, headers=headers
    )
