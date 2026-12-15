# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from .directory import uses_directory


def accounts(request):
    """``uses_directory``: the texts about logins and passwords differ with and without LDAP."""
    return {"uses_directory": uses_directory()}
