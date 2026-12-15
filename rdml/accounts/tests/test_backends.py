# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Who may log in with the directory: rdml.accounts.backends."""

from types import SimpleNamespace

import pytest
from django.conf import settings as django_settings
from django_auth_ldap.backend import _LDAPUser

from rdml.accounts.backends import LDAPBackend

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.usefixtures("uses_directory", "allow_localhost", "plain_static_storage"),
]

BACKEND = "rdml.accounts.backends.LDAPBackend"


class GroupQuery:
    """Stands in for the LDAPGroupQuery of ``is_staff``: no directory in tests."""

    def __init__(self, result):
        self.result = result

    def resolve(self, ldap_user):
        return self.result


def ldap_user():
    return SimpleNamespace(AuthenticationFailed=_LDAPUser.AuthenticationFailed)


@pytest.fixture
def staff_in_directory(settings):
    def set_staff(is_staff):
        settings.AUTH_LDAP_USER_FLAGS_BY_GROUP = {"is_staff": GroupQuery(is_staff)}

    return set_staff


def test_settings_use_the_backend_and_leave_is_active_to_rdml():
    assert django_settings.AUTHENTICATION_BACKENDS[0] == BACKEND
    assert set(django_settings.AUTH_LDAP_USER_FLAGS_BY_GROUP) == {"is_staff", "is_superuser"}


def test_unknown_staff_users_are_built_at_their_first_login(staff_in_directory, django_user_model):
    staff_in_directory(True)

    user, built = LDAPBackend().get_or_build_user("Admin@Example.org", ldap_user())

    assert built
    assert user.email == "admin@example.org"
    assert not django_user_model.objects.exists()  # django-auth-ldap saves it after populating


def test_unknown_users_who_are_not_staff_are_refused(staff_in_directory, django_user_model):
    staff_in_directory(False)

    with pytest.raises(_LDAPUser.AuthenticationFailed):
        LDAPBackend().get_or_build_user("someone@example.org", ldap_user())
    assert not django_user_model.objects.exists()


def test_users_added_in_rdml_log_in_without_being_staff(staff_in_directory, curator):
    staff_in_directory(False)

    user, built = LDAPBackend().get_or_build_user("Curator@example.org", ldap_user())

    assert (user, built) == (curator, False)


def test_get_user_skips_inactive_users(curator):
    assert LDAPBackend().get_user(curator.pk) == curator

    curator.is_active = False
    curator.save()
    assert LDAPBackend().get_user(curator.pk) is None


def test_the_session_of_a_deactivated_user_ends(client, curator):
    client.force_login(curator, backend=BACKEND)
    assert client.get("/workspace/").status_code == 200

    curator.is_active = False
    curator.save()
    response = client.get("/workspace/")

    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/")
