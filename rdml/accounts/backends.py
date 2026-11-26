# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Who may log in with the institute directory (LDAP/AD).

The directory checks the password. A user RDML does not know yet is created
at login only if the directory makes them staff (``AUTH_LDAP_GROUP_STAFF``,
``AUTH_LDAP_GROUP_SUPERUSERS``): administrators. Everybody else, the curators,
can log in once an administrator has added them in *My resources*
(:py:class:`rdml.workspace.forms.CuratorsField`).
"""

from django_auth_ldap import backend


class LDAPBackend(backend.LDAPBackend):
    def get_or_build_user(self, username, ldap_user):
        user, built = super().get_or_build_user(username, ldap_user)
        if built and not self.settings.USER_FLAGS_BY_GROUP["is_staff"].resolve(ldap_user):
            # Caught by django-auth-ldap: the login fails, no user is saved.
            raise ldap_user.AuthenticationFailed("not added in RDML, and not staff in the directory")
        return user, built

    def get_user(self, user_id):
        """Like ``ModelBackend``: the session of a deactivated user ends at once."""
        user = super().get_user(user_id)
        return user if user is not None and user.is_active else None
