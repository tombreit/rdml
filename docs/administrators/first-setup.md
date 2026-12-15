<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# First setup

For administrators: the one-time setup of a new installation, in the backend. The operator has installed RDML and created the first superuser (see [Hand over to the administrators](../operators/index.md#hand-over-to-the-administrators)).

Do the steps in this order. Afterwards, RDML knows your institute, can register DOIs, and your colleagues have the right permissions.

## 1. Switch on the test drive

**Before anything else.** In the test drive, RDML sends every email to you instead of to its recipients. So you can test without emailing real researchers by mistake.

1. {menuselection}`Backend --> Notifications --> Notification settings`.
1. *Test drive addresses*: your own email address.
1. {guilabel}`Save`.

All emails now go to this address. See [Test drive](notifications.md#test-drive).

## 2. Site

1. {menuselection}`Backend --> Sites --> Sites`.
1. Click `example.com`. Change *Domain name* and *Display name* to the public domain of this installation, e.g. `rdml.example.org`.
1. {guilabel}`Save`.

The landing page address of every DOI is built from this domain. Set it before the first DOI. RDML checks it only for a [DataCite batch update](dois.md#datacite-batch-update), not when you register a single DOI.

## 3. Branding

The branding puts your institute's name and logo on every page and in every email. Until it exists, every page shows a warning.

1. {menuselection}`Backend --> Organization --> Branding --> Add`.
1. Fill in the fields below. Logos must be SVG files.
1. {guilabel}`Save`.

| Field | Used for |
|---|---|
| Organization name | backend start page, emails |
| Organization abbreviation | header, footer, page titles |
| Logo file | header. Empty: the RDML logo. |
| Figurative mark | footer. Empty: the RDML logo. |
| Affiliation | footer |
| *Data steward (email)* | footer; receives notifications; receives replies to curators' emails |

Without a data steward address, RDML sends nothing to the administrators. The backend warns about it.

## 4. DataCite configuration

You need a DataCite repository account. Start with the DataCite **TEST** instance.

1. {menuselection}`Backend --> Doimanager --> DataCite Configurations --> Add`.
1. Fill in:
   - *DataCite instance*: `TEST` or `PROD`
   - *DOI Prefix*, e.g. `10.12345`
   - *Repository ID*, e.g. `ABCD.EFGHIJ`
   - *Backend password*: the password of the repository account
   - *Is active*: checked
1. {guilabel}`Save`.

Only one configuration is active. Saving an active one deactivates the others. The audit log never records the password.

## 5. Groups and permissions

Permissions decide what an administrator may do in the backend. Give them to groups, not to single persons: a new colleague then only joins the group.

RDML assigns no permissions by itself.

With LDAP, RDML mirrors some LDAP groups as groups in the backend:

1. Ask the operator for the name of the administrators' LDAP group, e.g. `rdml-admins`.
1. {menuselection}`Backend --> Accounts --> Groups`. A group appears at the first login of one of its members. You can also add it before, with exactly the LDAP group name.
1. Assign the permissions: see [Group permissions](permissions.md#group-permissions).

Without LDAP, you create the group yourself:

1. {menuselection}`Backend --> Accounts --> Groups --> Add`: a name, e.g. `rdml-admins`, and the permissions: see [Group permissions](permissions.md#group-permissions).
1. Add the administrators: see [Onboard an administrator](people.md#without-ldap).

## 6. Organizations, units, persons, vocabularies

1. Add the publisher: {menuselection}`Backend --> Organization --> Organizations`. With its ROR ID: DataCite needs it.
1. Add the organizational units.
1. Check the vocabularies (subject areas, countries, modes of collection, …). Empty? The operator imports them: see [Import vocabularies](../operators/operations.md#import-vocabularies).

See [Persons, organizations and vocabularies](resources.md#persons-organizations-and-vocabularies).

## 7. Recommended fields

1. {menuselection}`Backend --> Notifications --> Notification settings`.
1. Check the *Recommended fields*. These are the fields RDML asks curators to fill in: they count for *Completeness*, and reminders name them. The default is a good start.
1. Leave *Send reminders* off for now. Switch them on after the test drive: curators should get their first reminder for real records only.

See [Settings](notifications.md#settings).

## First week: checklist

- [ ] Create a test research resource, e.g. with the title *Test*. Add yourself as curator.
- [ ] Emails arrive at the test drive address.
- [ ] Publish the test resource. It looks right in *My resources* and on its landing page.
- [ ] Register a *draft* DOI for it on the DataCite TEST instance. Stop at *draft*: a *registered* or *findable* DOI keeps the resource public for good.
- [ ] Delete the test resource (superusers only), or unpublish it: uncheck *Is public*.
- [ ] Switch the DataCite configuration to `PROD`.
- [ ] Empty *Test drive addresses*. Now emails go to their recipients.
- [ ] Switch on reminders: see [Reminders](notifications.md#reminders).
- [ ] Check {menuselection}`Backend --> Notifications --> Deliveries` every day for failed emails. A failed email means: a curator did not get a message. Without LDAP, check *Account emails* too: a failed one means someone did not get the link to set their password.
