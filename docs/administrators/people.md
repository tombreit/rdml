<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# People

For administrators: give people access, and take it away again.

| Who | Needs | Where |
|---|---|---|
| Curator | to be a curator of a research resource. No LDAP group. | *My resources* |
| Administrator | with LDAP: the LDAP administrators' group. Without LDAP: *Staff status* and the administrators' group, set by a superuser. | with LDAP: LDAP directory, then backend. Without LDAP: backend. |

Roles and groups: see [Permissions](permissions.md#roles).

Some steps differ with and without LDAP. LDAP is the institute directory: with it, people log in with their institute password. The operator decides whether RDML uses it. Not sure? Look at the login page: with LDAP, it asks for the institute email address and password.

## Onboard a curator

No LDAP group, no backend.

1. The person must work from an allowed network (e.g. through the VPN): {{ ip_ranges_allowed }}
1. *My resources* › open the research resource › section *Curators*. A new research resource: see [Add a research resource](resources.md#add-a-research-resource).
1. Type the person's name.
   No account yet? Type their email address › choose {guilabel}`Add … as a new curator`. With LDAP: their institute email address.
1. {guilabel}`Save changes`.

Then:

- A new person gets an account. With LDAP, their name comes from the institute directory. Without LDAP, the account has only the email address. A superuser can add the name: {menuselection}`Backend --> Accounts --> Users`.
- With LDAP, an address that the directory does not know is an error. Nothing is saved.
- RDML emails the person: a link to the research resource, how to log in, the [Curator guide](../curators/index.md). See [Notifications](notifications.md).
- Without LDAP, a new account also gets an email of its own, with a link to set the password. The link works once, and for 3 days. After that, the person uses *Forgot your password, or never set one?* on the login page.
  - This email always goes to the person, also during a [test drive](notifications.md#test-drive).
  - The email about the research resource only says that the account has no password yet.
  - Was it sent? {menuselection}`Backend --> Notifications --> Account emails`. See [Was it sent?](notifications.md#was-it-sent).
- A deactivated user becomes active again, as a curator only: *Staff status*, *Superuser status*, groups and permissions from an earlier role are removed. A former administrator who should be one again gets them back by hand (with LDAP: at their next login, from the directory).

Is the person also an author? Then check the person in {menuselection}`Backend --> Organization --> Persons` (name, email, ORCID, organization), and add them as a creator.

## Onboard an administrator

### With LDAP

1. The person must work from an allowed network (e.g. through the VPN).
1. Add the person to the LDAP administrators' group, or have them added. See [Roles](permissions.md#roles).
1. The person logs in once: {{ '[{0}/accounts/login/]({0}/accounts/login/)'.format(base_url) }}
1. Check {menuselection}`Backend --> Accounts --> Users` › the person:
   - *Active* and *Staff status* are checked.
   - *Groups* has the administrators' group, e.g. `rdml-admins`. Missing? Ask the operator: is the LDAP group mirrored?

Do not set *Staff status*, *Superuser status* or *Groups* by hand. RDML overwrites them from LDAP at every login.

### Without LDAP

A superuser does this, in the backend.

1. The person must work from an allowed network (e.g. through the VPN).
1. {menuselection}`Backend --> Accounts --> Users --> Add`: the person's email address, and a random password, twice. Nobody needs to know it: the person sets their own later. {guilabel}`Save`.
1. On the next page:
   - *First name*, *Last name*
   - *Staff status*: checked
   - *Groups*: the administrators' group, e.g. `rdml-admins`. See [Roles](permissions.md#roles).
1. {guilabel}`Save`.
1. Tell the person: open the login page › *Forgot your password, or never set one?* › enter the email address. RDML emails them a link to set their password.

## Offboard a person

1. {menuselection}`Backend --> Accounts --> Users` › the person › uncheck *Active* › {guilabel}`Save`.
   The person is logged out at once and cannot log in again.
1. Remove the person from the *Curators* of their research resources:
   - in *My resources*: section *Curators* of each research resource, or
   - {menuselection}`Backend --> Research resources`, filter by curators.
1. Administrators, with LDAP: also remove them from the LDAP groups, or have them removed.

Good to know, with LDAP:

- An account disabled in the institute directory cannot log in either.
- Removed from the LDAP groups, a person loses *Staff status* and *Superuser status* at their next login. They stay *Active* until you uncheck it.

## Remove staff status

Curators need no staff status. Use this for users who now need only *My resources*, e.g. former administrators. With LDAP, they also lose staff status at their next login; this action takes it away at once.

1. With LDAP: remove them from the LDAP staff group, or have them removed. Otherwise they get staff status again at every login.
1. {menuselection}`Backend --> Accounts --> Users` › select the users › action *Remove staff status of selected users*.

- Needs the permission `accounts | user | Can change`.
- Skips yourself and superusers.
- Records the change in each user's *History*.
