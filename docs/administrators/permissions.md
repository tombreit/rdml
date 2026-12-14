<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Permissions

For administrators: reference. Who may do what, and why.

You need this page at the [first setup](first-setup.md), to give the groups their permissions. Later, use it when someone cannot do something they should, or can do something they should not.

## Access layers

A user must pass every layer.

1. **Network**
   - Applies to: login, *My resources*, backend, DOI manager. Not to the public frontend.
   - Allowed IP address ranges: {{ ip_ranges_allowed }}
   - The operator sets them.
1. **Login**
   - One login for everybody, also for the backend: {{ '[{0}/accounts/login/]({0}/accounts/login/)'.format(base_url) }}
   - User name: the institute email address. LDAP (the institute directory) checks the password.
   - May log in: users that RDML knows and that are *Active*.
   - Unknown users: RDML creates them at their first login only if they are in the LDAP staff or superuser group (administrators). Everybody else must first be added as a curator: see [Onboard a curator](people.md#onboard-a-curator).
1. **LDAP groups → user flags**, set at every login:
   - LDAP staff group: *Staff status* (may open the backend)
   - LDAP superuser group: *Staff status* and *Superuser status*
   - neither: no flags. Curators need no LDAP group.
   - Changes by hand are overwritten at the next login. *Active* is not: RDML manages it, see [Offboard a person](people.md#offboard-a-person).
1. **Groups → permissions**
   - RDML mirrors some LDAP groups as groups in the backend. The operator chooses which. Membership is updated at every login.
   - You assign permissions to these groups: {menuselection}`Backend --> Accounts --> Groups`. See [Group permissions](#group-permissions).
1. **Curators**, per research resource
   - A curator may edit this research resource in *My resources*. No permission and no staff status needed.
   - The backend is not for curators. See [Curators and the backend](#curators-and-the-backend).
1. **DOI permission**
   - `doimanager | datacite resource | Can register and update DOI records`
   - The research resource must be public.

## Roles

| Role | LDAP group | Group in the backend |
|---|---|---|
| *Curator* | none | none |
| *Administrator* | LDAP staff group, e.g. `rdml-admins` | `rdml-admins` |
| *Superuser* | LDAP superuser group | – |

- One LDAP group for the administrators. It is the LDAP staff group, and RDML mirrors it: its group in the backend carries the permissions.
- The group names are examples. They must match the LDAP group names that RDML mirrors.
- The operator configures the LDAP staff group, the superuser group and the mirrored groups: see [LDAP settings](../operators/configuration.md#ldap).

## Group permissions

Set up once per installation: {menuselection}`Backend --> Accounts --> Groups`.

Curators need none of these permissions.

`rdml-admins`: administrators
: - research | research resource | Can add, change, view
  - research | creator | Can add, change, delete, view
  - research | file information | Can add, change, delete, view
  - research | related resource | Can add, change, delete, view
  - research | contribution position | Can add, change, view
  - organization | organization, organizational unit, person | Can add, change, view
  - classification | all models | Can add, change, view
  - accounts | user | Can view
  - auditlog | log entry | Can view
  - doimanager | datacite resource | Can view, change
  - doimanager | datacite resource | Can register and update DOI records
  - doimanager | datacite batch run | Can run DataCite batch metadata updates
  - notifications | notification | Can view
  - notifications | delivery | Can view, change (for *Send failed deliveries again*)
  - notifications | notification settings | Can configure notifications and recommended fields

## Curators in *My resources*

A curator can, for each research resource they curate:

1. Edit all fields except *Is public*, *Short identifier* and *Curators* (shown read-only).
1. Add, change and remove creators and data files.
1. Choose persons, organizations and vocabulary entries from the lists.
1. See the history of the research resource, its creators and data files.

A curator cannot add research resources, publish them, register DOIs or edit related resources. Other research resources answer *404 Not Found*.

Users with `research | research resource | Can change` (administrators, superusers):

- open **every** research resource in *My resources*
- also edit *Short identifier* and *Curators* there

Users with `research | research resource | Can add` see {guilabel}`New research resource`.

## Curators and the backend

Curators have no staff status. They work in *My resources* only.

- A curator who opens a backend address, e.g. an old bookmark, logs in as usual and then lands on *My resources*.
- The header shows *Backend* only to staff users.
