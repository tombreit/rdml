# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Local passwords without LDAP: "Forgot your password?", and the first password of a new account."""

import datetime
import re

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from rdml.notifications.models import AccountEmail
from rdml.notifications.services import queue_account_email

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]

LOGIN = "/accounts/login/"
RESET = "/accounts/password_reset/"
DONE = "/accounts/password_reset/done/"
NEW_PASSWORD = "a-new-Passw0rd!"


@pytest.fixture
def new_curator(curator):
    """A curator as an administrator adds them without LDAP: no password yet."""
    curator.set_unusable_password()
    curator.save()
    return curator


def set_password_path(user):
    """The path of a link that sets the password of ``user``, as Django makes it."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return reverse("accounts:password_reset_confirm", args=[uid, default_token_generator.make_token(user)])


def link_path(body):
    return re.search(r"https?://[^/\s]+(/accounts/reset/\S+/)\n", body).group(1)


def set_password(client, path, password=NEW_PASSWORD):
    """Open the link, then send the form: Django moves the token into the session first."""
    form_url = client.get(path).url
    return client.post(form_url, {"new_password1": password, "new_password2": password})


def test_urls():
    assert reverse("accounts:password_reset") == RESET
    assert reverse("accounts:password_reset_done") == DONE
    assert reverse("accounts:password_reset_confirm", args=["uid", "token"]) == "/accounts/reset/uid/token/"


@pytest.mark.usefixtures("no_directory")
def test_without_ldap_the_login_page_offers_to_set_a_password(client):
    html = client.get(LOGIN).content.decode()

    assert f'href="{RESET}"' in html
    assert "Use your email address and your password for Research Data Management." in html


@pytest.mark.usefixtures("uses_directory")
def test_with_ldap_the_login_page_asks_for_the_institute_password(client):
    html = client.get(LOGIN).content.decode()

    assert RESET not in html
    assert "Use your institute email address and password." in html


@pytest.mark.usefixtures("uses_directory")
def test_with_ldap_the_password_pages_do_not_exist(client, new_curator):
    for url in [RESET, DONE, set_password_path(new_curator)]:
        assert client.get(url).status_code == 404, url
    assert client.post(RESET, {"email": new_curator.email}).status_code == 404


@pytest.mark.usefixtures("no_directory")
def test_the_password_pages_are_restricted_to_the_allowed_ips(client, deny_all_ips):
    assert client.get(RESET).status_code == 403


@pytest.mark.usefixtures("no_directory")
def test_the_pages_enforce_the_csp(client, settings):
    settings.DEBUG = False

    assert "'nonce-" in client.get(RESET).headers["Content-Security-Policy"]


@pytest.mark.usefixtures("no_directory")
def test_a_curator_without_a_password_gets_a_link_and_sets_one(
    client, new_curator, settings, send_notifications, mailoutbox
):
    settings.EMAIL_SUBJECT_PREFIX = "[rdml]: "

    with send_notifications():
        response = client.post(RESET, {"email": "Curator@Example.org"})

    assert response.url == DONE
    (account_email,) = AccountEmail.objects.all()
    assert (account_email.kind, account_email.user, account_email.status) == ("password_reset", new_curator, "sent")
    (message,) = mailoutbox
    assert message.to == ["curator@example.org"]
    assert message.subject == "[rdml]: Set your password"
    assert "The link works once, and for 3 days." in message.body

    response = set_password(client, link_path(message.body))

    assert response.status_code == 302
    assert response.url == "/workspace/"  # logged in: My resources
    assert client.get("/workspace/").status_code == 200
    new_curator.refresh_from_db()
    assert new_curator.check_password(NEW_PASSWORD)


@pytest.mark.usefixtures("no_directory")
def test_the_page_answers_before_the_email_is_sent(client, new_curator, mailoutbox):
    """The task consumer sends it: the request does not wait for the mail server."""
    response = client.post(RESET, {"email": new_curator.email})  # tests never commit: nothing sent

    assert response.url == DONE
    assert mailoutbox == []
    assert AccountEmail.objects.get().status == "pending"


@pytest.mark.usefixtures("no_directory")
def test_at_most_one_reset_email_per_person_in_five_minutes(client, curator):
    for _attempt in range(3):
        assert client.post(RESET, {"email": curator.email}).url == DONE  # the same page every time

    (first,) = AccountEmail.objects.all()
    AccountEmail.objects.filter(pk=first.pk).update(created=first.created - datetime.timedelta(minutes=6))
    client.post(RESET, {"email": curator.email})

    assert AccountEmail.objects.count() == 2


@pytest.mark.usefixtures("no_directory")
def test_a_new_account_email_does_not_hold_back_a_reset_email(client, new_curator):
    queue_account_email(new_curator, AccountEmail.Kind.NEW_ACCOUNT)

    client.post(RESET, {"email": new_curator.email})

    assert sorted(AccountEmail.objects.values_list("kind", flat=True)) == ["new_account", "password_reset"]


@pytest.mark.usefixtures("no_directory")
def test_a_new_account_sets_its_password_with_the_link_in_its_email(
    client, new_curator, settings, send_notifications, mailoutbox
):
    settings.EMAIL_SUBJECT_PREFIX = "[rdml]: "

    with send_notifications():
        queue_account_email(new_curator, AccountEmail.Kind.NEW_ACCOUNT)

    (message,) = mailoutbox
    assert message.to == ["curator@example.org"]
    assert message.subject == "[rdml]: Your new account: set your password"
    assert "You log in with your email address: curator@example.org" in message.body
    assert "\nhttps://example.com/accounts/reset/" in message.body
    assert "The link works once, and for 3 days." in message.body

    response = set_password(client, link_path(message.body))

    assert response.url == "/workspace/"  # logged in: My resources
    new_curator.refresh_from_db()
    assert new_curator.check_password(NEW_PASSWORD)


@pytest.mark.usefixtures("no_directory")
def test_a_link_works_once(client, new_curator):
    path = set_password_path(new_curator)
    set_password(client, path)
    client.logout()

    response = client.get(path)

    assert response.status_code == 200
    assert "This link does not work any more" in response.content.decode()


@pytest.mark.usefixtures("no_directory")
def test_a_forgotten_password_is_replaced(client, curator, send_notifications, mailoutbox):
    with send_notifications():
        client.post(RESET, {"email": curator.email})
    (message,) = mailoutbox

    set_password(client, link_path(message.body))

    curator.refresh_from_db()
    assert curator.check_password(NEW_PASSWORD)
    assert not curator.check_password("secret")


@pytest.mark.usefixtures("no_directory")
def test_unknown_and_deactivated_addresses_get_no_email_but_the_same_page(
    client, curator, send_notifications, mailoutbox
):
    curator.is_active = False
    curator.save()

    with send_notifications():
        for email in ["nobody@example.org", curator.email]:
            assert client.post(RESET, {"email": email}).url == DONE
    assert mailoutbox == []
    assert not AccountEmail.objects.exists()
