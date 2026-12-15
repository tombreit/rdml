# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Looks people up in the institute directory (LDAP/AD) with the bind account.

For adding curators who have never logged in. The connection is set up as
for a login: same server, options and user search (``AUTH_LDAP_*``).
"""

import ldap
from django.conf import settings

from .backends import LDAPBackend


def uses_directory():
    """Whether RDML uses the institute directory (``AUTH_LDAP=True``).

    Without it, every account is local, with a password of its own.
    """
    return settings.AUTH_LDAP


class DirectoryUnavailable(Exception):
    """The directory cannot be reached, or refused the bind account."""


def find_in_directory(email):
    """The user fields of ``email`` from the directory, or ``None``.

    :return: ``{"first_name": …, "last_name": …, "email": …}``, as mapped by
        ``AUTH_LDAP_USER_ATTR_MAP``; ``None`` unless exactly one entry matches.
    :raises DirectoryUnavailable:
    """
    backend = LDAPBackend()
    config = backend.settings
    try:
        connection = backend.ldap.initialize(config.SERVER_URI, bytes_mode=False)
        try:
            for option, value in config.CONNECTION_OPTIONS.items():
                connection.set_option(option, value)
            if config.START_TLS:
                connection.start_tls_s()
            connection.simple_bind_s(config.BIND_DN, config.BIND_PASSWORD)
            # Each search of a union on its own: LDAPSearchUnion.execute() logs
            # errors and returns nothing, which would read as "not found".
            searches = getattr(config.USER_SEARCH, "searches", (config.USER_SEARCH,))
            results = [entry for search in searches for entry in search.execute(connection, {"user": email})]
        finally:
            connection.unbind_s()
    except ldap.LDAPError as error:
        raise DirectoryUnavailable(str(error)) from error

    if len(results) != 1:
        return None
    _dn, attrs = results[0]
    attrs = {name.lower(): values for name, values in attrs.items()}
    return {field: attrs[attr.lower()][0] for field, attr in config.USER_ATTR_MAP.items() if attrs.get(attr.lower())}
