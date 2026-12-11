<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Administration

For Research Data Management administrators. For users see [Onboarding](onboarding).

## Access layers

Every layer must be passed:

1. **IP range**
    - Restricts: backend, login, workspace (*My resources*), DOI manager. Not the public frontend.
    - Allowed IP address ranges: {{ ip_ranges_allowed }}
    - Setting: `RDML_EDIT_ALLOWED_IP_RANGES` (`.env`)
1. **LDAP login**
    - Username: institute email (LDAP `mail`). LDAP checks the password.
    - May log in: users Research Data Management knows and who are *Active*.
    - Unknown users are created at their first login only if they are in `AUTH_LDAP_GROUP_STAFF` or `AUTH_LDAP_GROUP_SUPERUSERS` (administrators). Everybody else is refused until an administrator adds them as a curator, see [Onboard a curator](#onboard-a-curator).
1. **LDAP groups → user flags**, set at *every* login:
    - `AUTH_LDAP_GROUP_STAFF`: staff (may log in to the backend)
    - `AUTH_LDAP_GROUP_SUPERUSERS`: staff + superuser
    - In none of these groups: neither. Curators need no LDAP group.
    - Manual changes of these flags in the backend are overwritten at the next login. *Active* is not: Research Data Management manages it, see [Offboard a person](#offboard-a-person).
1. **Django groups → model permissions**
    - LDAP groups listed in `AUTH_LDAP_MIRROR_GROUPS_LIST` are mirrored as Django groups. Membership is synced at every login.
    - Permissions are assigned to these groups: *Backend › Accounts › Groups*
    - No groups or permissions are created automatically. See [Group permissions](#group-permissions).
1. **Curators** (per research resource)
    - A curator may edit this research resource in *My resources* ({{ '[{base_url}/workspace/]({base_url}/workspace/)'.format(base_url=base_url) }}), without any model permission and without staff status.
    - In the backend, being a curator is not sufficient alone. See [Curators](#curators).
1. **DOI permission**
    - `doimanager | datacite resource | Can register and update DOI records`
    - The research resource must be public.

## Roles

| Role | LDAP groups | Django group |
|------|-------------|--------------|
| *Curator* | none; `AUTH_LDAP_GROUP_STAFF` + `rdml-editors` only to work in the backend | none; `rdml-editors` for the backend |
| *Administrator* | `AUTH_LDAP_GROUP_STAFF` + `rdml-admins` | `rdml-admins` |
| *Superuser* | `AUTH_LDAP_GROUP_SUPERUSERS` | – |

Group names are examples. They must match the LDAP group names in `AUTH_LDAP_MIRROR_GROUPS_LIST`.

```{note}
*Curators* ≠ *Creators*:

- `Resource.curators`: users who may log in. Grants edit permission.
- `Resource.creators`: persons (*Organization › Persons*). DataCite metadata only. No login, no permissions.
```

## Curators

### In *My resources* (`/workspace/`)

Being a curator is the only permission needed: no LDAP group, no staff status. A curator can, for each research resource they curate:

1. Edit all fields except *Is public*, *Short identifier* (slug) and *Curators* (shown read-only).
1. Add, change and remove creators and data files descriptions.
1. Pick persons, organizations and vocabulary entries from the existing lists. New persons, organizations and keywords: administrators add them in the backend.
1. See the history of the research resource, its creators and data files.

They cannot add research resources, publish them, register DOIs or edit related resources.

Users with `research | research resource | Can change` (administrators, superusers) can open **every** research resource in the workspace, e.g. to see what a researcher sees. They also edit the *Short identifier* and the *Curators* there. *My resources* lists only the resources they curate themselves; beside the list it shows them the numbers of all research resources (with and without DOI, public and not public), each linked to its list in the backend.

Users with `research | research resource | Can add` get *New research resource* on *My resources*, see [Add a research resource](#add-a-research-resource).

:::{figure} ./_static/rdml-workspace-home.png
:alt: My resources of an administrator: two research resources, and the numbers of all research resources on the right
:width: 100%

*My resources* of an administrator: the numbers of all research resources beside the list.
:::

Other users get a *404* for research resources they may not edit. These rules are covered by `rdml/workspace/tests/`.

### In the backend

What a curator without further permissions gets:

1. Can open and save their research resources via direct URL.
1. Cannot open other research resources.
1. No research resource listing. Needs `research | research resource | Can view`.
1. No inlines (creators, data files description, related resources). Needs add/change/delete on these models.
1. No autocomplete search (publisher, curators, keywords, …). Needs *view* on the linked model.
1. No *+* (add) buttons next to linked fields. Needs *add* on the linked model.
1. No *Audit*. Needs `auditlog | log entry | Can view`.
1. Cannot add research resources. Needs `research | research resource | Can add`.
1. Cannot delete research resources. Superusers only, regardless of permissions.
1. The header shows *Backend* only to staff users.

These rules are covered by `rdml/research/tests/test_curator_permissions.py`.

## Group permissions

One-time setup per installation: *Backend › Accounts › Groups*

Curators who only use *My resources* need none of these permissions. `rdml-editors` is for curators who also work in the backend.

1. `rdml-editors`
    - research | research resource | Can view
    - research | creator | Can add, change, delete, view
    - research | file information | Can add, change, delete, view
    - research | related resource | Can add, change, delete, view
    - research | contribution position | Can view
    - organization | organization, organizational unit | Can view
    - organization | person | Can add, view
    - accounts | user | Can view
    - classification | all models | Can view
    - classification | classification keyword | Can add
    - auditlog | log entry | Can view
1. `rdml-admins`
    - all permissions of `rdml-editors`
    - research | research resource | Can add, change
    - research | contribution position | Can add, change
    - organization | organization, organizational unit, person | Can add, change
    - classification | all models | Can add, change
    - doimanager | datacite resource | Can view, change
    - doimanager | datacite resource | Can register and update DOI records
    - doimanager | datacite batch run | Can run DataCite batch metadata updates, see [DataCite batch update](#datacite-batch-update)
    - notifications | notification | Can view
    - notifications | delivery | Can view, change (*Send failed deliveries again*)
    - notifications | notification settings | Can configure notifications and recommended fields, see [Notifications](#notifications)

## Onboard a curator

No LDAP group, no backend. In *My resources*:

1. Network: the person must work from an allowed IP range (e.g. via VPN).
1. Open the research resource (or create it: [Add a research resource](#add-a-research-resource)) › *Curators*.
1. Type the person's name; someone who has never logged in: type their institute email address and choose *Add … from the institute directory*.
1. Save. A new person is looked up in the institute directory and gets an account with their name from there. An address the directory does not know is an error; nothing is saved.
1. RDML emails the person (*You are now a curator of …*): a link to the research resource, how to log in, the guide for curators. See [Notifications](#notifications).
1. If the person is also an author: create or check *Backend › Organization › Persons* (name, email, ORCID, organization).

Adding a deactivated user as a curator activates them again.

## Onboard an administrator

1. Network: the person must work from an allowed IP range (e.g. via VPN).
1. Ask IT to add the person to the LDAP groups of the role, see [Roles](#roles).
1. Do not set *staff*, *superuser* or *groups* manually in the backend; they are overwritten at the next login.
1. The person logs in once: {{ '[{base_url}/accounts/login/]({base_url}/accounts/login/)'.format(base_url=base_url) }}
1. Check *Backend › Accounts › Users*:
    - *Active*, *Staff status* checked
    - *Groups*: expected Django group
    - Group missing: LDAP group listed in `AUTH_LDAP_MIRROR_GROUPS_LIST`?

## Offboard a person

1. *Backend › Accounts › Users* › the person › uncheck *Active*. They are logged out at once and cannot log in again. An account disabled in the institute directory cannot log in either.
1. Remove the user from *Curators* of their research resources: *Curators* on the research resource in *My resources*, or *Backend › Research resources › filter by curators*.
1. Administrators: also ask IT to remove them from the LDAP groups. Removed from the groups, they lose staff and superuser at their next login, but stay *Active* until unchecked.

## Remove staff status

Curators need no staff status, e.g. former members of `AUTH_LDAP_GROUP_STAFF` who only work in *My resources*.

1. Ask IT to remove them from `AUTH_LDAP_GROUP_STAFF`: members get staff status again at every login.
1. *Backend › Accounts › Users* › select the users › action *Remove staff status of selected users*.

The action needs `accounts | user | Can change`. It skips yourself and superusers (neither could log in to the backend any more), and records the change in each user's *History*.

## DataCite batch update

Sends the metadata RDML holds now to DataCite, for every DOI of the active DataCite configuration (draft, registered, findable). DOI states never change. Use it after an RDML update that changes the DataCite metadata (e.g. a new schema version), or after fixing data many DOIs share, e.g. the ROR ID of the publisher.

DataCite keeps a DOI's metadata until it is sent again: edits to fields marked *DOI*, to creators, contributors, persons or organizations do not reach it by themselves, and RDML sends no notification about them. A *Dry run* shows which DOIs DataCite has outdated metadata for (*would update*, with the changed fields).

1. Requirements:
    - permission `doimanager | datacite batch run | Can run DataCite batch metadata updates`
    - the [task consumer](#task-consumer) is running
    - *Backend › Sites*: the domain of this installation. The landing page URLs of all DOIs are built from it; for the PROD instance a development domain (e.g. `example.com`) is refused.
1. *Backend › Doimanager › DataCite batch runs › Start DataCite batch update*
1. Check the DataCite instance (TEST/PROD), DOI prefix and the sample landing page URL.
1. Start with *Dry run* checked (default). Nothing is sent to DataCite.
1. The run page refreshes until the run has finished. *Download log*: per DOI *would update* (with the changed fields), *unchanged*, *skipped* or *failed*, and warnings, e.g. a publisher without ROR ID.
1. Fix what the log reports, then start again without *Dry run*.

Per DOI the run fetches the DataCite record, compares it with RDML's metadata and sends only changed records. DOIs with another prefix (e.g. PROD DOIs in a TEST setup) are skipped. Failures do not stop the run; rejected DataCite credentials do.

Every run is recorded:

- *DataCite batch runs*: status, counters, log
- *Auditlog*: the run, and each updated DOI record (*datacite resource*), with the user who started the run
- *History* of each updated research resource
- *DataCite API history* of each updated DOI (*Backend › Doimanager › Datacite resources*), with the run ID

The same from the command line, dry run unless `--live` is given:

```bash
./manage.py datacite_push_metadata --user admin@example.org          # dry run
./manage.py datacite_push_metadata --user admin@example.org --live   # send changes
```

## Task consumer

Long running jobs (the DataCite batch update) run in a separate process, the [Huey](https://huey.readthedocs.io/) consumer. Its queue is the SQLite file `data/huey.sqlite3`.

Every night (03:00 UTC) the consumer also stores the DataCite state (draft, registered, findable) of every DOI. Landing pages show this stored state and never ask DataCite themselves. The DOI manager and batch runs (dry runs included) refresh it as well, so after the first deployment a dry run fills it at once.

In production the consumer is the container `worker` of the RDML pod (`depp/kube.yaml`): the same image as the web application, the same settings and the same volume, both write to `data/`. It starts with the pod and waits until the web application has migrated the database. Its log, run from the project directory on the deploying machine:

```bash
depp logs -f -n 200 --container worker
```

Every `depp deploy` restarts the pod, the consumer included. A batch run cut off by a restart is marked *Failed* when the consumer starts again; start a new one.

The consumer also sends the [notification](#notifications) emails, and when it starts it queues again every email still waiting. Every day at 04:00 UTC it checks the links ([Unreachable links](#unreachable-links)), at 06:00 UTC it sends the due [reminders](#reminders) and the notices of embargoes ending; every Monday (06:00 UTC) the list of resources without curators; every Sunday (05:00 UTC) it deletes notifications older than a year.

Without a pod (development): `./manage.py run_huey`. Or `HUEY_IMMEDIATE=True` in `.env` runs tasks in the web process.

## Notifications

RDML tells curators and the data steward what happened: by email, and in *My resources*.

| Notification | When | Who |
|---|---|---|
| New research resource | a research resource was created, in *My resources* or in the backend | data steward |
| You are now a curator | a user became curator of a research resource | that user |
| DOI registered | the DOI manager made a DOI *registered* or *findable* (drafts: nothing) | curators, data steward |
| Reminder: recommended fields | daily, while recommended fields are empty, see [Reminders](#reminders) | curators |
| Unreachable link | the *Project website* or *Preregistration* failed the daily check twice in a row, see [Unreachable links](#unreachable-links) | curators, data steward |
| Resource published | *Is public* was checked in the backend | curators |
| Embargo ending | the embargo (*Embargo until*) ends within 30 days; once per date | curators, data steward |
| Resources without curators | weekly (Mondays): the list of resources without an active curator, which nobody gets reminders or notices about; only if there are any | data steward |

- **Data steward**: the address *Data steward email* in *Backend › Organization › Branding*. Without it, nothing is sent to the administrators; the backend warns about it.
- Whoever did it is not told: an administrator who adds themselves as a curator gets no email. The data steward is a shared address: it hears of every new research resource, also of its own.
- Each notification goes out once per person: saving again, or a DOI moving from *registered* to *registered* again, sends nothing.
- Curators find their notifications in *My resources* (the unread ones) and on the edit page of the research resource (the latest five), until they click *Dismiss* or *Dismiss all*.
- The emails are plain text, in English, from `DEFAULT_FROM_EMAIL`. Replies to curators' emails go to the data steward. `EMAIL_SUBJECT_PREFIX` starts every subject.
- With `DEBUG=True` the emails are printed to the console of the [task consumer](#task-consumer) (or of the web process, with `HUEY_IMMEDIATE=True`).

### Test drive

While *Test drive addresses* are set (*Notification settings*), no curator and no data steward gets a notification email: every email goes to these addresses instead. Everything else works as always: the notifications are listed in *My resources* and on the edit page, notices and reminders are created.

- **Right after the first deployment, before anything else**, enter the test drive addresses: the field starts empty, and empty means the emails go to their recipients. Nothing is sent by itself before the next morning (reminders are off, a link must fail two nightly checks), but creating a resource, adding a curator or registering a DOI is.
- Each email goes once to all test drive addresses, as its recipient would get it, with *[Test drive]* in the subject, no *Reply-To* (replies never reach the data steward), and above the text whom it was meant for (and the *Reply-To* it would have had). The header `X-RDML-Original-To` holds the recipient's address.
- *Deliveries* shows such an email as *Sent to the test drive*; the backend's start page and the settings page warn while the test drive is on.
- To go live, empty the field. Emails still queued then go to their recipients. Emails sent during the test drive are **not** sent again to their recipients: each notification reaches a person once.

### Settings

*Backend › Notifications › Notification settings*, needs the permission `notifications | notification settings | Can configure notifications and recommended fields`.

- *Test drive addresses*: see [Test drive](#test-drive).
- *Recommended fields*: what a complete record has. Any field the curators edit (except required ones), plus *At least one creator* and *Every creator has an affiliation and a position*. The chosen ones are marked *recommended* on the edit page, give an open item while empty, and are counted as *Completeness* (edit page, *My resources*). Nothing blocks saving. Default: project start, English abstract, subject areas, keywords, countries and regions, data protection concept, availability, license.
- *Reminders*: see [Reminders](#reminders).
- *Active notifications*: switch a kind off. While off, no notification of that kind is created: none is listed, none is sent, and switching it on again does not send them later.

### Reminders

Curators of a record with recommended fields still empty get a reminder: the open items, and a link that opens their sections. Every resource, public or not, with or without a DOI.

- The first comes *First reminder after (days)* (default 14) after the resource was created, then one every *Repeat after (days)* (default 30; 0: no repeats), at most *Reminders at most* (default 3). They stop once the recommended fields are filled in.
- The count is per resource: a curator added later gets the next reminder, not the earlier ones. A resource without an active curator gets none; the preview lists it.
- The edit page recalls the latest reminder as long as items are open.
- The task consumer checks daily at 06:00 UTC.
- After a year the reminders are deleted with the other notifications: a record still incomplete then gets a new series.

Switching them on:

1. *Notification settings* › check the recommended fields and the timings › *Save*.
1. The preview *Reminders: preview* at the bottom lists the reminders due now and the resources without curators. `./manage.py notifications_due` lists the same.
1. Check *Send reminders* › *Save*. Records older than the delay are not all reminded at once: their first reminder comes *First reminder after (days)* after this moment (*Reminders on since*).
1. To send the due reminders at once instead of at 06:00 UTC: `./manage.py notifications_due --send`.

### Unreachable links

Every day at 04:00 UTC the task consumer fetches the *Project website* and the *Preregistration* of every research resource, as saving does. A link that fails twice in a row counts as unreachable:

- The curators and the data steward get one email per outage.
- The edit page warns on the field, *My resources* shows *Unreachable* on the resource, until a daily check reaches the link again or the link is changed.
- *Backend › Research resources* › filter *By unreachable URL*; the bottom of *Notification settings* lists them.
- Some sites refuse automated requests; such a link counts as unreachable although it works in a browser. A changed link starts over.

### Was it sent?

*Backend › Notifications*:

- *Notifications*: every notification, its recipient and the state of its email. Filter by kind, state, date.
- *Deliveries*: every email and every attempt to send it, with the mail server's error. States:
    - *Pending*: waiting for the task consumer.
    - *Sent*: the mail server accepted it. A later bounce goes to `DEFAULT_FROM_EMAIL`, RDML does not see it.
    - *Sent to the test drive*: sent to the [test drive](#test-drive) addresses only; the recipient got nothing.
    - *Failed*: given up. A temporary error (mail server not reachable, timeout, a 4xx reply) is tried 3 more times, 15 minutes apart; a permanent one (an address the mail server refuses, a 5xx reply) fails at once. Each failure is logged as an error, which reaches `ADMINS`.
    - *Skipped*: no address to send to, e.g. no data steward address in Branding.
- Action *Send failed deliveries again*: queues them again, after the cause is fixed. The attempts continue the same log; the action is recorded in the delivery's *History*.
- The backend's start page shows the latest ten notifications, and warns about deliveries that failed in the last seven days or are pending for over an hour (is the task consumer running?).

## Add a research resource

Needs `research | research resource | Can add`.

1. Check or create in the backend:
    - *Organization* (publisher)
    - *Organizational unit*
    - *Persons* for all creators
1. *My resources* › *New research resource*
1. Title, short identifier (empty: a random one), publisher, organizational unit, curators (as in [Onboard a curator](#onboard-a-curator)) › *Create*.
1. The edit page of the new research resource opens: add more, or leave it to the curators.
1. RDML emails the curators and the data steward, see [Notifications](#notifications). Further steps for curators: [Onboarding](onboarding).

:::{figure} ./_static/rdml-workspace-new.png
:alt: The page New research resource: title, short identifier, publisher, organizational unit, and the curators field offering to add an email address from the institute directory
:width: 100%

*New research resource*: a curator who has never logged in is added by their institute email address.
:::
