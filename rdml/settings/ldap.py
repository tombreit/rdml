# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

# ldap/ad auth, only with AUTH_LDAP=True (settings/__init__.py). Then every
# value below is required.
# see: http://django-auth-ldap.readthedocs.io/en/latest/index.html

import logging

import ldap
from django_auth_ldap.config import (
    ActiveDirectoryGroupType,
    LDAPGroupQuery,
    LDAPSearch,
    LDAPSearchUnion,
)

from .base import env

AUTH_LDAP_SERVER_URI = env.str("AUTH_LDAP_SERVER_URI")
AUTH_LDAP_BIND_DN = env.str("AUTH_LDAP_BIND_DN")
AUTH_LDAP_BIND_PASSWORD = env.str("AUTH_LDAP_BIND_PASSWORD")

# First check LDAPBackend, than ModelBackend. RDML's LDAPBackend creates
# unknown users at login only if they are staff in the directory (below);
# curators are added in My resources first.
AUTHENTICATION_BACKENDS = [
    "rdml.accounts.backends.LDAPBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_LDAP_GROUP_TYPE = ActiveDirectoryGroupType()
AUTH_LDAP_FIND_GROUP_PERMS = True
# https://django-auth-ldap.readthedocs.io/en/latest/reference.html#auth-ldap-cache-timeout
AUTH_LDAP_CACHE_TIMEOUT = 0
AUTH_LDAP_USER_ATTR_MAP = {"first_name": "givenName", "last_name": "sn", "email": "mail"}

AUTH_LDAP_USER_SEARCH = LDAPSearchUnion(
    LDAPSearch(
        f"{env.str('AUTH_LDAP_USERS_DN')}",
        ldap.SCOPE_SUBTREE,
        "(mail=%(user)s)",
    ),
)

AUTH_LDAP_GROUP_SEARCH = LDAPSearchUnion(
    LDAPSearch(f"{env.str('AUTH_LDAP_USERS_DN')}", ldap.SCOPE_SUBTREE, "(objectClass=group)"),
)

# https://django-auth-ldap.readthedocs.io/en/latest/groups.html#limiting-access
AUTH_LDAP_MIRROR_GROUPS = env.list("AUTH_LDAP_MIRROR_GROUPS_LIST")

# Set at every login. Not is_active: RDML decides who may log in, the
# directory checks the password (rdml.accounts.backends).
AUTH_LDAP_USER_FLAGS_BY_GROUP = {
    "is_staff": (
        LDAPGroupQuery(env.str("AUTH_LDAP_GROUP_SUPERUSERS")) | LDAPGroupQuery(env.str("AUTH_LDAP_GROUP_STAFF"))
    ),
    "is_superuser": (LDAPGroupQuery(env.str("AUTH_LDAP_GROUP_SUPERUSERS"))),
}

# django-auth-ldap logs to a NullHandler only. Warnings and errors (e.g. an
# unreachable server) go to stderr; with DEBUG every lookup and bind too,
# plus python-ldap's own trace.
logger = logging.getLogger("django_auth_ldap")
logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.DEBUG if env.bool("DEBUG") else logging.WARNING)
if env.bool("DEBUG"):
    ldap.set_option(ldap.OPT_DEBUG_LEVEL, 255)
