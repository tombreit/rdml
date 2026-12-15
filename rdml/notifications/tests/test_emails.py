# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Plain-text notification emails, built with Django's standard tools (PLANS/notifications.md, §9.2)."""

import pytest

from rdml.notifications import services
from rdml.notifications.emails import SIGNATURE_DELIMITER, build_message, render_subject, tidy
from rdml.notifications.kinds import KINDS
from rdml.notifications.recipients import Recipient

pytestmark = pytest.mark.django_db

CONTEXT = {
    "title": "Health & Safety <Panel>",
    "slug": "health-safety",
    "actor": "Mona Manager",
    "curators": "Cleo Curator",
    "doi": "10.12345/abcd-efgh",
    "state": "registered",
    "doi_url": "https://doi.org/10.12345/abcd-efgh",
}
REMINDER = {
    "missing": ["Abstract (English)", "Every creator has an affiliation and a position"],
    "open": ["description", "creators"],
    "open_items": "2 open items",
    "number": 2,
    "max_count": 3,
}
UNREACHABLE = {
    "field": "website",
    "field_label": "Project website",
    "url": "https://civic.example.org/a/rather/long/path/to/the/project/page.html",
    "since": "2026-03-02",
    "open": ["basics"],
}
KIND_CONTEXT = {
    "fields_reminder": REMINDER,
    "url_unreachable": UNREACHABLE,
    "embargo_ending": {"until": "2027-01-10", "days": 30, "open": ["access"]},
    "no_curators": {"count": 1, "resources": [{"title": "Orphan", "url": "https://example.com/admin/x/"}]},
}


def sent_email(kind, recipient, resource, mailoutbox, **context):
    (notification,) = services.notify(
        kind, recipients=[recipient], key="k", resource=resource, context={**CONTEXT, **context}
    )
    services.deliver(notification.deliveries.get().pk)
    (message,) = mailoutbox
    return message


def assert_plain_text(body):
    assert "&amp;" not in body and "&lt;" not in body  # autoescape off: plain text, not HTML
    assert "{{" not in body and "{%" not in body
    assert "\n\n\n" not in body
    for line in body.splitlines():
        assert line == SIGNATURE_DELIMITER or line == line.rstrip(), repr(line)
        assert len(line) <= 72 or "://" in line, repr(line)


def test_a_curator_email(resource, curator, steward, settings, mailoutbox):
    settings.EMAIL_SUBJECT_PREFIX = "[rdml]: "

    message = sent_email("curator_added", Recipient(user=curator), resource, mailoutbox)

    assert message.sent_using == "notifications"
    assert message.to == ["curator@example.org"]
    assert message.from_email == settings.DEFAULT_FROM_EMAIL
    assert message.reply_to == ["steward@example.org"]
    assert message.extra_headers == {"Auto-Submitted": "auto-generated", "X-RDML-Notification": "curator_added"}
    assert message.subject == "[rdml]: You are now a curator of Health & Safety <Panel>"
    assert message.body.startswith("Hello Cleo Curator,\n\nMona Manager added you as a curator")
    assert "  Resource:  Health & Safety <Panel>\n" in message.body
    assert f"https://example.com/workspace/resource/{resource.pk}/\n" in message.body
    assert f"\n{SIGNATURE_DELIMITER}\nResearch Data Management, ACME Institute\nhttps://example.com/\n" in message.body
    assert "You get this email as a curator of a research resource." in message.body
    assert "write to the data steward:\nsteward@example.org\n" in message.body
    assert "My resources:\nhttps://example.com/workspace/\n" in message.body
    assert "Guide for curators:\nhttps://example.com/docs/curators/" in message.body
    assert_plain_text(message.body)
    message.message()  # serializes: headers are valid


def test_with_ldap_curators_log_in_with_the_institute_password(resource, curator, uses_directory, mailoutbox):
    curator.set_unusable_password()
    curator.save()

    message = sent_email("curator_added", Recipient(user=curator), resource, mailoutbox)

    assert "Log in with your institute email address and password" in message.body
    assert "/accounts/reset/" not in message.body
    assert_plain_text(message.body)


def test_without_ldap_an_account_without_a_password_is_pointed_to_its_account_email(
    resource, curator, no_directory, mailoutbox
):
    curator.set_unusable_password()
    curator.save()

    message = sent_email("curator_added", Recipient(user=curator), resource, mailoutbox)

    # Never the link itself: during a test drive, the testers get this email.
    assert "/accounts/reset/" not in message.body
    assert "Your account has no password yet. Set one with the link in the\nseparate email" in message.body
    assert '"Your new account: set your password"' in message.body
    assert f"and open\nthe resource:\nhttps://example.com/workspace/resource/{resource.pk}/\n" in message.body
    assert_plain_text(message.body)


def test_without_ldap_an_account_with_a_password_gets_no_link(resource, curator, no_directory, mailoutbox):
    message = sent_email("curator_added", Recipient(user=curator), resource, mailoutbox)

    assert "/accounts/reset/" not in message.body
    assert "Log in with your email address and your password for Research\nData Management" in message.body
    assert_plain_text(message.body)


def test_a_data_steward_email(resource, steward, mailoutbox):
    message = sent_email("resource_created", Recipient(email="steward@example.org"), resource, mailoutbox)

    assert message.to == ["steward@example.org"]
    assert message.reply_to == []  # it would be their own address
    assert message.body.startswith("Hello,\n\nA new research resource was created")
    assert f"/admin/research/researchresource/{resource.pk}/change/" in message.body
    assert "You get this email at the data steward address:\nsteward@example.org\n" in message.body
    assert "Notification settings:\nhttps://example.com/admin/notifications/notificationsettings/\n" in message.body
    assert "Guide for administrators:\nhttps://example.com/docs/administrators/" in message.body
    assert "Questions?" not in message.body
    assert_plain_text(message.body)


def test_the_footer_names_the_allowed_networks_only_if_restricted(resource, curator, steward, settings):
    (notification,) = services.notify(
        "curator_added", recipients=[Recipient(user=curator)], key="k", resource=resource, context=CONTEXT
    )
    note = "My resources works only from the allowed networks: see the guide."

    settings.RDML_EDIT_ALLOWED_IP_RANGES = ["*"]
    assert note not in build_message(notification).body

    settings.RDML_EDIT_ALLOWED_IP_RANGES = ["10.1"]
    body = build_message(notification).body
    assert body.endswith(f"/docs/curators/\n\n{note}\n")
    assert_plain_text(body)


def test_without_a_data_steward_the_footer_offers_no_reply(resource, curator, mailoutbox):
    message = sent_email("curator_added", Recipient(user=curator), resource, mailoutbox)

    assert message.reply_to == []
    assert "Questions?" not in message.body
    assert "My resources:\nhttps://example.com/workspace/\n" in message.body
    assert_plain_text(message.body)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("to", ["curator", "data steward"])
def test_every_kind_renders_for_every_recipient(kind, to, resource, curator, steward):
    recipient = Recipient(user=curator) if to == "curator" else Recipient(email="steward@example.org")
    context = {**CONTEXT, **KIND_CONTEXT.get(kind, {})}
    (notification,) = services.notify(kind, recipients=[recipient], key="k", resource=resource, context=context)

    message = build_message(notification)

    assert message.subject
    assert_plain_text(message.body)
    message.message()


@pytest.mark.parametrize("state", ["registered", "findable"])
def test_doi_email_explains_the_state(state, resource, curator, steward, mailoutbox):
    message = sent_email("doi_registered", Recipient(user=curator), resource, mailoutbox, state=state)

    assert f"is now {state}." in message.body
    assert "  DOI:       10.12345/abcd-efgh\n" in message.body
    assert "https://doi.org/10.12345/abcd-efgh\n" in message.body
    assert ("search engines list it" in message.body) == (state == "findable")


def test_subject_is_one_line(resource, steward, settings):
    settings.EMAIL_SUBJECT_PREFIX = ""
    (notification,) = services.notify(
        "resource_created",
        recipients=[Recipient(email="steward@example.org")],
        key="k",
        resource=resource,
        context={"title": "Line\nbreak"},
    )

    assert render_subject(notification, {"context": notification.context}) == "New research resource: Line break"


def test_tidy():
    assert tidy("\n\nHello,  \n\n\n\nText\n  \n") == "Hello,\n\nText"
