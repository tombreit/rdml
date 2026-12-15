<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Notifications

For administrators: what RDML tells curators and the data steward, and how to configure it.

Notifications keep the curators and the data steward informed, and remind curators to complete their records. RDML sends each notification as an email, and lists it in *My resources*.

| Notification | When | Who gets it |
|---|---|---|
| New research resource | A research resource was created, in *My resources* or in the backend. | data steward |
| You are now a curator | A user became curator of a research resource. | that user |
| DOI registered | The DOI manager made a DOI *registered* or *findable*. Not for drafts. | curators, data steward |
| Reminder: recommended fields | Recommended fields are empty. See [Reminders](#reminders). | curators |
| Unreachable link | *Project website* or *Preregistration* failed two daily checks in a row. See [Unreachable links](#unreachable-links). | curators, data steward |
| Resource published | *Is public* was checked in the backend. | curators |
| Embargo ending | The embargo (*Embargo until*) ends within 30 days. Once per date. | curators, data steward |
| Resources without curators | Weekly (Monday): resources without an active curator. Nobody gets reminders about them. Only if there are any. | data steward |

Rules:

- **Data steward**: *Data steward (email)* in {menuselection}`Backend --> Organization --> Branding`. Without it, RDML sends nothing to the administrators. The backend warns about it.
- Nobody is told about what they did themselves. Exception: the data steward is a shared address. It hears of every new research resource, also of its own.
- Each notification goes out once per person. Saving again sends nothing.
- Curators see their unread notifications in *My resources*, and the latest five on the edit page, until they click {guilabel}`Dismiss`.
- The emails are plain text, in English. Replies to curators' emails go to the data steward.
- Every email ends with the same footer: the organization and the address of RDML, why the recipient gets the email, the data steward address, the main link (curators: *My resources*; data steward: *Notification settings*) and the guide of the recipient's role. If the allowed networks are restricted, the footer also says that these links work only from there.

## Test drive

While *Test drive addresses* are set, **no curator and no data steward gets a notification email**. Every notification email goes to the test drive addresses instead. Only account emails, with a link to set a password, still go to the person: see below. Everything else works as usual: notifications are listed in *My resources* and on the edit page.

:::{warning}
Set the test drive addresses **right after the first deployment**, before anything else. The field starts empty, and empty means: emails go to their recipients. Creating a resource, adding a curator or registering a DOI sends emails at once.
:::

- Each email goes once to all test drive addresses, as its recipient would get it:
  - *[Test drive]* in the subject
  - above the text: whom it was meant for
  - no *Reply-To*: replies never reach the data steward
  - the header `X-RDML-Original-To` holds the recipient's address
- *Deliveries* shows such an email as *Sent to the test drive*, with the text the testers got.
- The backend start page and the settings page warn while the test drive is on.
- Account emails are not notifications. The email with the link to set a password always goes to the person, also during a test drive: the testers never get a link to someone else's account. So, without LDAP, a curator added during a test drive gets the email about the new account, but not the email about the resource. *Account emails* lists it as *Sent*.

To go live: empty the field. Emails still waiting then go to their recipients. Emails sent during the test drive are **not** sent again.

## Settings

{menuselection}`Backend --> Notifications --> Notification settings`. Needs the permission `notifications | notification settings | Can configure notifications and recommended fields`.

*Test drive addresses*
: See [Test drive](#test-drive).

*Recommended fields*
: What a complete record has. Any field the curators edit (except required ones), plus *At least one creator* and *Every creator has an affiliation and a position*.
: Chosen fields are marked *recommended* on the edit page. Empty ones are open items and count for *Completeness*. Nothing blocks saving.
: Default: project start, English abstract, subject areas, keywords, countries and regions, data protection concept, availability, license.

*Reminders*
: See [Reminders](#reminders).

*Active notifications*
: Switch a kind of notification off. While off, none of that kind is created, listed or sent. Switching it on again does not send them later.

## Reminders

Curators of a record with empty recommended fields get a reminder: the open items, and a link that opens their sections. For every resource: public or not, with or without a DOI.

| Setting | Default | Meaning |
|---|---|---|
| *First reminder after (days)* | 14 | after the resource was created |
| *Repeat after (days)* | 30 | 0: no repeats |
| *Reminders at most* | 3 | per resource |

- Reminders stop once the recommended fields are filled in.
- The count is per resource. A curator added later gets the next reminder, not the earlier ones.
- A resource without an active curator gets none. The preview lists it.
- RDML checks every day at 06:00 UTC (07:00 CET, 08:00 CEST).
- After a year, reminders are deleted with the other notifications. A record still incomplete then gets a new series.

Switch them on:

1. *Notification settings* › check the recommended fields and the timings › {guilabel}`Save`.
1. *Reminders: preview* at the bottom lists the reminders due now, and the resources without curators.
1. Check *Send reminders* › {guilabel}`Save`.

Older records are not all reminded at once. Their first reminder comes *First reminder after (days)* after this moment (*Reminders on since*).

To send the due reminders at once, ask the operator: see [Management commands](../operators/operations.md#management-commands).

## Unreachable links

Every day at 04:00 UTC (05:00 CET, 06:00 CEST), RDML fetches the *Project website* and the *Preregistration* of every research resource. A link that fails twice in a row is unreachable:

- The curators and the data steward get one email per outage.
- The edit page warns at the field. *My resources* shows *Unreachable* on the resource. The warnings stay until a check reaches the link again, or a curator changes the link.
- {menuselection}`Backend --> Research resources` › filter *By unreachable URL*. The bottom of *Notification settings* lists them too.
- Some websites refuse automated requests. Such a link counts as unreachable, but works in a browser. Then nothing needs to be done.

## Was it sent?

{menuselection}`Backend --> Notifications`:

- *Notifications*: every notification, its recipient and the state of its email. Filter by kind, state, date.
- *Deliveries*: every email and every attempt to send it, with the mail server's error.
  - Once sent, a delivery shows the email as it went out: *Subject* and *Text*. During a test drive: as the testers got it.
  - So you can check what a curator or the data steward was told. Search by subject, too.
  - The text is personal data: names, addresses, titles. It is deleted with the notification, after a year.
- *Account emails*: only without LDAP. Every email with a link to set a password: for a new account, and for *Forgot your password?*.
  - To whom, which kind, when, and its state, with the mail server's error.
  - **Never its text.** The link in it would let the reader set the person's password.
  - Not a notification: never in *My resources*, never switched off, never sent to the test drive.

| State | Meaning |
|---|---|
| *Pending* | Waiting for the task consumer. |
| *Sent* | The mail server accepted it. RDML does not see later bounces. |
| *Sent to the test drive* | Deliveries only: sent to the test drive addresses only. The recipient got nothing. |
| *Failed* | Given up. A temporary error is tried 3 more times, 15 minutes apart. A permanent error fails at once. |
| *Skipped* | Not sent. A delivery: no address to send to, e.g. no data steward address. An account email: the person has set a password meanwhile, or is deactivated. |

- Actions *Send failed deliveries again* and *Send failed account emails again*: after the cause is fixed. Recorded in its *History*. An account email sent again has a new link.
- The backend start page shows the latest ten notifications. It warns about deliveries and account emails that failed in the last seven days, or are pending for over an hour. Then ask the operator: is the task consumer running?

Old notifications: RDML deletes notifications and account emails older than a year (Sundays).
