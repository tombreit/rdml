# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Looking people up in the directory: rdml.accounts.directory, with a fake LDAP connection."""

import ldap
import pytest

from rdml.accounts import directory
from rdml.accounts.backends import LDAPBackend
from rdml.accounts.directory import DirectoryUnavailable, find_in_directory

ADA = (
    "CN=Ada Lovelace,CN=Users,DC=example,DC=org",
    {"givenName": [b"Ada"], "sn": [b"Lovelace"], "mail": [b"Ada@example.org"]},
)
REFERRAL = (None, ["ldap://elsewhere.example.org/DC=example,DC=org"])

pytestmark = pytest.mark.usefixtures("uses_directory")


class FakeConnection:
    def __init__(self, results=(), bind_error=None):
        self.results = list(results)
        self.bind_error = bind_error
        self.binds, self.filters, self.unbound = [], [], False

    def set_option(self, option, value):
        pass

    def start_tls_s(self):
        pass

    def simple_bind_s(self, who, password):
        if self.bind_error:
            raise self.bind_error
        self.binds.append(who)

    def search_s(self, base, scope, filterstr, attrlist=None):
        self.filters.append(filterstr)
        return self.results

    def unbind_s(self):
        self.unbound = True


@pytest.fixture
def connect(monkeypatch):
    """``connect(connection)``: the next lookups use ``connection``."""

    def use(connection):
        module = type("FakeLdap", (), {"initialize": staticmethod(lambda uri, bytes_mode=None: connection)})
        monkeypatch.setattr(LDAPBackend, "ldap", property(lambda self: module))
        return connection

    return use


def test_one_entry_gives_the_mapped_fields(connect, settings):
    connection = connect(FakeConnection([ADA, REFERRAL]))

    assert find_in_directory("ada@example.org") == {
        "first_name": "Ada",
        "last_name": "Lovelace",
        "email": "Ada@example.org",
    }
    assert connection.binds == [settings.AUTH_LDAP_BIND_DN]
    assert connection.filters == ["(mail=ada@example.org)"]
    assert connection.unbound


def test_the_search_filter_is_escaped(connect):
    connection = connect(FakeConnection())

    find_in_directory("*)(mail=*@example.org")

    assert connection.filters == [r"(mail=\2a\29\28mail=\2a@example.org)"]


@pytest.mark.parametrize("results", [[], [REFERRAL], [ADA, (ADA[0].replace("Ada", "Ada2"), ADA[1])]])
def test_none_or_several_entries_give_none(connect, results):
    connect(FakeConnection(results))

    assert find_in_directory("ada@example.org") is None


def test_directory_errors_are_reported_as_unavailable(connect):
    connection = connect(FakeConnection(bind_error=ldap.SERVER_DOWN({"desc": "Can't contact LDAP server"})))

    with pytest.raises(DirectoryUnavailable):
        find_in_directory("ada@example.org")
    assert connection.unbound


def test_errors_of_a_search_in_a_union_are_not_swallowed(connect, monkeypatch):
    """LDAPSearchUnion.execute() would log the error and return nothing: "not found"."""
    connection = connect(FakeConnection())
    monkeypatch.setattr(connection, "search_s", lambda *args: (_ for _ in ()).throw(ldap.TIMEOUT({})))

    with pytest.raises(DirectoryUnavailable):
        directory.find_in_directory("ada@example.org")
