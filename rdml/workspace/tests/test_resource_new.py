# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Administrators in the workspace: a new resource, curators from the directory, the curator lookup."""

import re

import pytest
from auditlog.models import LogEntry
from django.contrib.auth.models import Group, Permission
from django.urls import reverse

from rdml.accounts.directory import DirectoryUnavailable
from rdml.notifications.models import AccountEmail, Delivery, NotificationSettings
from rdml.research.models import ResearchResource

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("allow_localhost", "plain_static_storage")]

NIA = {"first_name": "Nia", "last_name": "Neu", "email": "Nia.Neu@example.org"}


def new_url():
    return reverse("workspace:resource_new")


def lookup_url(query=""):
    return reverse("workspace:curator_lookup") + query


def grant(user, *codenames):
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label="research", codename__in=codenames))


@pytest.fixture
def manager(django_user_model):
    """An administrator as the workspace needs them: may add and change resources. Not staff."""
    user = django_user_model.objects.create_user(email="manager@example.org", password="secret")
    user.first_name, user.last_name = "Mona", "Manager"
    user.save()
    grant(user, "add_researchresource", "change_researchresource")
    return user


@pytest.fixture
def manager_client(client, manager):
    client.force_login(manager)
    return client


@pytest.fixture
def new_data(publisher, organizational_unit):
    def data(**changes):
        return {
            "title_en": "Civic panel",
            "slug": "civic-panel",
            "publisher": str(publisher.pk),
            "organizational_unit": str(organizational_unit.pk),
            **changes,
        }

    return data


# Access


def test_anonymous_users_are_sent_to_the_login(client):
    for url in (new_url(), lookup_url()):
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith(reverse("accounts:login"))


def test_curators_may_neither_create_nor_look_up(client, curator):
    client.force_login(curator)

    assert client.get(new_url()).status_code == 403
    assert client.get(lookup_url("?q=a")).status_code == 403


def test_creating_needs_the_add_permission(client, other_user):
    grant(other_user, "change_researchresource")
    client.force_login(other_user)

    assert client.get(new_url()).status_code == 403
    assert client.get(lookup_url("?q=a")).status_code == 200


def test_blocked_ips_get_a_403(manager_client, deny_all_ips):
    assert manager_client.get(new_url()).status_code == 403


def test_my_resources_offers_a_new_resource_only_with_the_add_permission(client, curator, manager):
    client.force_login(curator)
    assert new_url() not in client.get(reverse("workspace:home")).content.decode()

    client.force_login(manager)
    assert new_url() in client.get(reverse("workspace:home")).content.decode()


def test_the_new_page_enforces_the_csp(manager_client, settings):
    settings.DEBUG = False
    response = manager_client.get(new_url())

    assert "'nonce-" in response.headers["Content-Security-Policy"]
    assert "no-cache" in response.headers["Cache-Control"]


# Creating


def test_create_with_a_known_and_a_new_curator(manager_client, manager, curator, directory, new_data):
    directory["nia.neu@example.org"] = NIA

    response = manager_client.post(new_url(), new_data(curators=[str(curator.pk), "Nia.Neu@Example.org"]))

    resource = ResearchResource.objects.get(slug="civic-panel")
    assert response.status_code == 302
    assert response.url == reverse("workspace:resource_edit", args=[resource.pk])
    nia = resource.curators.get(email="nia.neu@example.org")
    assert set(resource.curators.all()) == {curator, nia}
    assert (nia.first_name, nia.last_name, nia.is_active, nia.is_staff) == ("Nia", "Neu", True, False)
    assert not nia.has_usable_password()
    assert LogEntry.objects.filter(object_pk=str(resource.pk), actor=manager, action=LogEntry.Action.CREATE).exists()


def test_creating_tells_the_data_steward_and_the_curators(
    manager_client, manager, curator, directory, new_data, steward, send_notifications, mailoutbox
):
    directory["nia.neu@example.org"] = NIA

    with send_notifications():
        manager_client.post(new_url(), new_data(curators=[str(curator.pk), "nia.neu@example.org", str(manager.pk)]))

    resource = ResearchResource.objects.get(slug="civic-panel")
    sent = sorted((message.to[0], message.extra_headers["X-RDML-Notification"]) for message in mailoutbox)
    assert sent == [
        ("curator@example.org", "curator_added"),
        ("nia.neu@example.org", "curator_added"),
        ("steward@example.org", "resource_created"),
    ]  # not the manager: they added themselves
    assert not AccountEmail.objects.exists()  # with LDAP: no passwords to set
    created = resource.notifications.get(kind="resource_created")
    assert created.summary == "Research resource “Civic panel” was created by Mona Manager."
    assert created.context["curators"] == "Cleo Curator, Mona Manager, Nia Neu"


def test_the_new_curator_finds_the_resource_in_my_resources(manager_client, client, directory, new_data):
    directory["nia.neu@example.org"] = NIA
    manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    nia = ResearchResource.objects.get(slug="civic-panel").curators.get()
    client.force_login(nia)
    assert "Civic panel" in client.get(reverse("workspace:home")).content.decode()


def test_an_empty_identifier_becomes_a_random_one(manager_client, new_data):
    manager_client.post(new_url(), new_data(slug=""))

    assert len(ResearchResource.objects.get(title_en="Civic panel").slug) == 36


def test_an_address_the_directory_does_not_know_creates_nothing(manager_client, directory, new_data, django_user_model):
    users = django_user_model.objects.count()

    response = manager_client.post(new_url(), new_data(curators=["nobody@example.org"]))

    assert response.status_code == 200
    assert "nobody@example.org is not in the institute directory." in response.content.decode()
    assert not ResearchResource.objects.exists()
    assert django_user_model.objects.count() == users


@pytest.mark.usefixtures("uses_directory")
def test_an_unreachable_directory_creates_nothing(manager_client, monkeypatch, new_data):
    def unavailable(email):
        raise DirectoryUnavailable("down")

    monkeypatch.setattr("rdml.workspace.forms.find_in_directory", unavailable)

    response = manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    assert response.status_code == 200
    assert "The institute directory cannot be reached." in response.content.decode()
    assert not ResearchResource.objects.exists()


def test_an_invalid_address_is_a_field_error(manager_client, directory, new_data):
    response = manager_client.post(new_url(), new_data(curators=["nia@"]))

    assert response.status_code == 200
    assert "curators" in response.context["form"].errors


def test_typed_addresses_stay_selected_when_the_form_comes_back(manager_client, directory, new_data):
    directory["nia.neu@example.org"] = NIA

    response = manager_client.post(new_url(), new_data(title_en="", curators=["nia.neu@example.org"]))

    html = response.content.decode()
    assert '<option value="nia.neu@example.org" selected>nia.neu@example.org</option>' in html
    assert 'data-create="email"' in html
    assert "Not created." in html


def test_a_deactivated_user_is_activated_again(manager_client, directory, new_data, django_user_model):
    gone = django_user_model.objects.create_user(email="nia.neu@example.org")
    gone.is_active = False
    gone.save()
    directory["nia.neu@example.org"] = NIA

    manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    gone.refresh_from_db()
    assert gone.is_active
    assert list(ResearchResource.objects.get().curators.all()) == [gone]


# Without LDAP


def no_directory_lookup(email):
    raise AssertionError("no directory lookup without LDAP")


def account_emails(mailoutbox):
    """The emails with a link to set a password; no notification has one."""
    return [message for message in mailoutbox if message.subject.endswith("Your new account: set your password")]


def curator_added_emails(mailoutbox):
    return [message for message in mailoutbox if message.extra_headers.get("X-RDML-Notification") == "curator_added"]


SET_PASSWORD_LINK = re.compile(r"\nhttps://example\.com/accounts/reset/[^/\s]+/[^/\s]+/\n")


@pytest.mark.usefixtures("no_directory")
def test_without_ldap_a_new_address_gets_an_account_without_a_password(
    manager_client, monkeypatch, new_data, steward, send_notifications, mailoutbox
):
    monkeypatch.setattr("rdml.workspace.forms.find_in_directory", no_directory_lookup)

    with send_notifications():
        response = manager_client.post(new_url(), new_data(curators=["Nia.Neu@Example.org"]))

    assert response.status_code == 302
    nia = ResearchResource.objects.get(slug="civic-panel").curators.get()
    assert (nia.email, nia.first_name, nia.last_name) == ("nia.neu@example.org", "", "")
    assert (nia.is_active, nia.is_staff) == (True, False)
    assert not nia.has_usable_password()
    # Two emails: the account email has the link, the notification only points to it.
    (account,) = account_emails(mailoutbox)
    assert account.to == ["nia.neu@example.org"]
    assert SET_PASSWORD_LINK.search(account.body)
    (record,) = AccountEmail.objects.all()
    assert (record.user, record.kind, record.status) == (nia, "new_account", "sent")
    (added,) = curator_added_emails(mailoutbox)
    assert added.to == ["nia.neu@example.org"]
    assert "/accounts/reset/" not in added.body
    assert "Your account has no password yet." in added.body


@pytest.mark.usefixtures("no_directory")
def test_without_ldap_the_test_drive_never_gets_the_link_to_set_a_password(
    manager_client, new_data, steward, send_notifications, mailoutbox
):
    settings = NotificationSettings.load()
    settings.test_drive_addresses = "tester@example.org"
    settings.save()

    with send_notifications():
        manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    # The account email is no notification: it goes to the person, as always.
    (account,) = account_emails(mailoutbox)
    assert account.to == ["nia.neu@example.org"]
    assert SET_PASSWORD_LINK.search(account.body)
    # The notifications go to the test drive only, without the link.
    (added,) = curator_added_emails(mailoutbox)
    assert added.to == ["tester@example.org"]
    for message in mailoutbox:
        if message.to == ["tester@example.org"]:
            assert "/accounts/reset/" not in message.body
    # Nor does the text kept for the administrators.
    assert Delivery.objects.exists()
    for delivery in Delivery.objects.all():
        assert "/accounts/reset/" not in delivery.body
    assert AccountEmail.objects.get().status == "sent"


@pytest.mark.usefixtures("no_directory")
def test_without_ldap_a_deactivated_user_is_activated_again_and_keeps_their_names(
    manager_client, monkeypatch, new_data, django_user_model, send_notifications, mailoutbox
):
    monkeypatch.setattr("rdml.workspace.forms.find_in_directory", no_directory_lookup)
    gone = django_user_model.objects.create_user(email="nia.neu@example.org")  # never had a password
    gone.first_name, gone.last_name, gone.is_active = "Nia", "Neu", False
    gone.save()

    with send_notifications():
        manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    gone.refresh_from_db()
    assert (gone.first_name, gone.last_name, gone.is_active) == ("Nia", "Neu", True)
    assert list(ResearchResource.objects.get().curators.all()) == [gone]
    assert [message.to for message in account_emails(mailoutbox)] == [["nia.neu@example.org"]]


@pytest.mark.parametrize("ldap", [True, False])
def test_a_former_administrator_comes_back_as_a_curator_only(request, ldap, new_data, django_user_model):
    # Before the login: the mode changes the authentication backends.
    if ldap:
        request.getfixturevalue("directory")["nia.neu@example.org"] = NIA
    else:
        request.getfixturevalue("no_directory")
    manager_client = request.getfixturevalue("manager_client")
    gone = django_user_model.objects.create_user(email="nia.neu@example.org", password="secret")
    gone.is_staff = gone.is_superuser = True
    gone.is_active = False
    gone.save()
    gone.groups.add(Group.objects.create(name="rdml-admins"))
    gone.user_permissions.add(Permission.objects.get(codename="add_researchresource"))

    manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    gone.refresh_from_db()
    assert (gone.is_active, gone.is_staff, gone.is_superuser) == (True, False, False)
    assert not gone.groups.exists()
    assert not gone.user_permissions.exists()
    assert list(ResearchResource.objects.get().curators.all()) == [gone]


@pytest.mark.usefixtures("no_directory")
def test_without_ldap_a_user_with_a_password_gets_no_account_email(
    manager_client, new_data, django_user_model, send_notifications, mailoutbox
):
    gone = django_user_model.objects.create_user(email="nia.neu@example.org", password="secret")
    gone.is_active = False
    gone.save()

    with send_notifications():
        manager_client.post(new_url(), new_data(curators=["nia.neu@example.org"]))

    assert account_emails(mailoutbox) == []
    assert not AccountEmail.objects.exists()
    (added,) = curator_added_emails(mailoutbox)
    assert "Log in with your email address and your password" in added.body


@pytest.mark.parametrize(
    ("ldap", "texts"),
    [
        (True, ["looked up in the institute directory", "institute email address and password"]),
        (
            False,
            [
                "they get an account when you save, and an email with a link to set their password",
                "New accounts also get an email with a link to set their password.",
            ],
        ),
    ],
)
def test_the_page_says_how_new_curators_log_in(request, ldap, texts):
    # Before the login: no_directory changes the authentication backends.
    request.getfixturevalue("uses_directory" if ldap else "no_directory")
    manager_client = request.getfixturevalue("manager_client")

    html = manager_client.get(new_url()).content.decode()

    for text in texts:
        assert text in html


def test_inactive_users_cannot_be_picked_by_id(manager_client, other_user, new_data):
    other_user.is_active = False
    other_user.save()

    response = manager_client.post(new_url(), new_data(curators=[str(other_user.pk)]))

    assert response.status_code == 200
    assert "curators" in response.context["form"].errors


@pytest.mark.usefixtures("resource")
def test_titles_and_identifiers_stay_unique(manager_client, new_data):
    response = manager_client.post(new_url(), new_data(title_en="RESOURCE", slug="resource"))

    assert response.status_code == 200
    assert "A research resource with this title (EN) already exists." in response.content.decode()
    assert "slug" in response.context["form"].errors
    assert ResearchResource.objects.count() == 1


# The curator lookup


def test_the_lookup_finds_active_users_by_name_or_address(manager_client, curator, other_user):
    other_user.is_active = False
    other_user.save()

    by_name = manager_client.get(lookup_url("?q=cleo")).json()
    by_address = manager_client.get(lookup_url("?q=example.org")).json()

    assert by_name["results"] == [{"id": str(curator.pk), "text": "Cleo Curator (curator@example.org)"}]
    assert str(other_user.pk) not in {result["id"] for result in by_address["results"]}
