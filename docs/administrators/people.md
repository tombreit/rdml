<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# People

For administrators: give people access, and take it away again.

| Who | Needs | Where |
|---|---|---|
| Curator | to be a curator of a research resource. No LDAP group. | *My resources* |
| Administrator | the LDAP administrators' group | LDAP directory, then backend |

Roles and groups: see [Permissions](permissions.md#roles).

## Onboard a curator

No LDAP group, no backend.

1. The person must work from an allowed network (e.g. through the VPN): {{ ip_ranges_allowed }}
1. *My resources* › open the research resource › section *Curators*. A new research resource: see [Add a research resource](resources.md#add-a-research-resource).
1. Type the person's name.
   Never logged in before? Type their institute email address › choose {guilabel}`Add … from the institute directory`.
1. {guilabel}`Save changes`.

Then:

- A new person gets an account, with their name from the institute directory.
- An address that the directory does not know is an error. Nothing is saved.
- RDML emails the person: a link to the research resource, how to log in, the [Curator guide](../curators/index.md). See [Notifications](notifications.md).
- A deactivated user becomes active again.

Is the person also an author? Then check the person in {menuselection}`Backend --> Organization --> Persons` (name, email, ORCID, organization), and add them as a creator.

## Onboard an administrator

1. The person must work from an allowed network (e.g. through the VPN).
1. Add the person to the LDAP administrators' group, or have them added. See [Roles](permissions.md#roles).
1. The person logs in once: {{ '[{0}/accounts/login/]({0}/accounts/login/)'.format(base_url) }}
1. Check {menuselection}`Backend --> Accounts --> Users` › the person:
   - *Active* and *Staff status* are checked.
   - *Groups* has the administrators' group, e.g. `rdml-admins`. Missing? Ask the operator: is the LDAP group mirrored?

Do not set *Staff status*, *Superuser status* or *Groups* by hand. RDML overwrites them from LDAP at every login.

## Offboard a person

1. {menuselection}`Backend --> Accounts --> Users` › the person › uncheck *Active* › {guilabel}`Save`.
   The person is logged out at once and cannot log in again.
1. Remove the person from the *Curators* of their research resources:
   - in *My resources*: section *Curators* of each research resource, or
   - {menuselection}`Backend --> Research resources`, filter by curators.
1. Administrators: also remove them from the LDAP groups, or have them removed.

Good to know:

- An account disabled in the institute directory cannot log in either.
- Removed from the LDAP groups, a person loses *Staff status* and *Superuser status* at their next login. They stay *Active* until you uncheck it.

## Remove staff status

Curators need no staff status. Use this for former members of the LDAP staff group who now need only *My resources*, e.g. after the LDAP staff group changed. Without it, they lose staff status at their next login.

1. Remove them from the LDAP staff group, or have them removed. Otherwise they get staff status again at every login.
1. {menuselection}`Backend --> Accounts --> Users` › select the users › action *Remove staff status of selected users*.

- Needs the permission `accounts | user | Can change`.
- Skips yourself and superusers.
- Records the change in each user's *History*.
