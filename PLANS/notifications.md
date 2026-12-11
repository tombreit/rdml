<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Notifications: keeping administrators and curators in the loop

| | |
|---|---|
| Status | **Implemented**: P1–P5, 2026-12-11. Reviewed before the merge (merge review, security audit): fixes and D19, one initial migration. Email test drive (D20). Open: manual checks (§14) on a test system |
| Created | 2026-12-11 |
| Branch | `notifications` |
| How to use | A living document. Comment inline as `> **TB:** …`. Answered questions move to the [decision log](#decision-log). Tick the [phases](#phases) as they land. |

## 1. Context and goal

RDML has no way yet to tell people that something happened or that something is missing. Administrators learn about new resources by chance. Curators get no reminder that their record is incomplete. Nobody notices when a project website goes dead. The docs ask administrators to "tell the curators" by hand.

**Goal:** RDML keeps its stakeholders informed automatically: by email first, and visibly in the app (*My resources*, the edit page, the Django admin). It prompts curators to complete their records.

**Constraints:**

- The core is channel-generic. Email is the first channel; others (chat webhooks, …) must fit without changing the core.
- Curator-facing parts go into the workspace (`/workspace/`, *My resources*). Parts only administrators touch go into the Django admin for this first step.
- Keep it simple: a single operator, few settings, no new `.env` variables. Configuration lives in the database (Django admin).

## 2. Stakeholders

You named two: RDML admins and data curators. There are more, and some of them coincide in practice:

| Stakeholder | Who in RDML | Reached via | Needs | In scope |
|---|---|---|---|---|
| **Data curators** | `Resource.curators`: users who log in to *My resources* | email to `user.email`; *My resources*; edit page | reminders to complete the record; DOI registered; website unreachable | yes |
| **RDML administrators** | group `rdml-admins`. As a recipient: the **data steward address** `Branding.data_steward_email` (D2) | email to that address; Django admin | new resource; DOI registered; website unreachable | yes |
| **Data steward** | `Branding.data_steward_email` (footer contact) | the same as the administrators (D2) | as administrators | yes |
| **Web admin** of project websites | the data steward (D3) | as above | website unreachable | yes |
| **Creators / researchers** | `Person` records with an email address, no login. Named in the DOI metadata | not in v1 (D1) | "a DOI naming you was registered" | later; needs a decision on consent |
| **Technical operator** | `ADMINS` (`.env`) | existing error mails (logging handler `mail_admins`) | failed deliveries, task errors | nothing new to build: errors are logged at ERROR level |
| Heads of organizational units / PIs | no contact field on `OrganizationalUnit` | – | overviews of their unit's records | out of scope |

"Dashboard" in this document means *My resources* (`workspace:home`); `/dashboard/` already redirects there.

## 3. Concepts

| Term | Meaning |
|---|---|
| **Condition** | A *state* of a resource, computed live: recommended fields empty, website currently unreachable. Shown as notices and counts. It disappears when fixed and has no "read" state. |
| **Event** | Something that *happened* at a point in time: resource created, DOI registered, reminder sent, website found unreachable. Stored as a `Notification`. |
| **Notification** | One event for **one recipient**: a stored row, listed in the app until it is dismissed. |
| **Channel** | A way to deliver a notification: `email` (v1). It is pluggable. The in-app list is not a channel: the `Notification` row *is* the inbox. |
| **Delivery** | One notification sent through one channel, with its status (pending, sent, failed, skipped), attempts and error. |
| **Check** | One recommended-field rule, e.g. "Abstract (English) is set" or "every creator has an affiliation and a position". |

A reminder is an event *about* a condition. The email lists what was missing when it was sent; the edit page always shows what is missing now.

## 4. Notification catalog

| Kind | Trigger | Recipients | Workspace | Django admin | Phase |
|---|---|---|---|---|---|
| `resource_created` | A resource is created: *New research resource* in the workspace, or *Add* in the admin | data steward | – | log | P1 |
| `doi_registered` | The DOI manager moves a DOI to *registered* or *findable* | curators + data steward | *My resources*, edit page | log | P1 |
| `fields_reminder` | Daily job: recommended checks unmet, N days after creation, repeated | curators | *My resources*, edit page | log, preview | P3 |
| `url_unreachable` | Daily job: a URL field (`website`, `preregistration`) failed two checks in a row | curators + data steward | *My resources*, edit page (on the field) | log, filter | P4 |
| `curator_added` | A user becomes curator of a resource | that user | *My resources* | log | P1 |
| `resource_published` | `is_public` changes from false to true | curators | *My resources* | log | P5 |
| `embargo_ending` | Daily job: 30 days before `archiving_access_embargo_until` | curators + data steward | *My resources*, edit page | log | P5 |
| `no_curators` | Weekly job: one list of the resources without curators, which reminders cannot reach; sent only if there are any | data steward | – | preview | P5 |
| ~~`doi_metadata_outdated`~~ (dropped, D19) | A save changes a DOI field (`DATACITE_SOURCE_FIELDS`, creators included) of a resource with a registered or findable DOI: DataCite still has the old metadata. Once until the metadata is next sent. | data steward | – | log | P5 |

`curator_added` replaces the manual step "Tell the person …" in `docs/administration.md` (*Onboard a curator*, *Add a research resource*). It is in P1, because it uses the same code path as `CuratorsFormMixin`. `record_complete` was proposed and dropped (D13).

## 5. Architecture

A new app, `rdml/notifications/`:

```
rdml/notifications/
  apps.py
  models.py        NotificationSettings, Notification, Delivery, LinkCheck
  kinds.py         Kind registry: key, label, channels, templates
  channels.py      Channel base class, EmailChannel, CHANNELS registry
  recipients.py    curators(resource), data_steward()
  services.py      notify(), deliver(), due_reminders(), check_urls()
  events.py        resource_created(), doi_registered(): called by views
  tasks.py         Huey: deliver_notification, send_due_reminders, check_urls, purge_notifications
  admin.py         settings (singleton), notification log
  management/commands/notifications_due.py   dry run / send, like datacite_push_metadata
  templates/notifications/email/<kind>_subject.txt, <kind>.txt
  tests/
rdml/workspace/completeness.py   the check catalog (needs the workspace's labels and section ids)
```

Flow:

```
view or job ── notify(kind, resource, recipients, context, key) ──▶ Notification (one per recipient)
                                                                └─▶ Delivery (one per channel) ── on_commit ──▶ Huey
Huey deliver_notification(delivery) ──▶ CHANNELS[channel].send(notification) ──▶ sent | failed (retried) | skipped
workspace / admin ── read ──▶ Notification rows (events) + live checks and LinkCheck (conditions)
```

Reused:

- the Huey consumer: worker container `worker` in `depp/kube.yaml`; the pattern of `rdml/doimanager/tasks.py`
- `SingletonBaseModel` (`rdml/core/models.py`), as `Branding` uses it
- `linkchecker()` (`rdml/core/helpers.py`): SSRF-safe, and a 3xx counts as reachable
- `Notice`, `bind_sections()` (`rdml/ui/sections.py`): notices on fields and sections
- `edit_url(resource, open_ids)` (`rdml/workspace/views.py`): a link that opens the sections with missing fields
- `workspace_page` / `permission_page` (`rdml/workspace/views.py`): access to the new workspace views
- `landing_page_url()` (`rdml/doimanager/metadata.py`): absolute URLs from the `Site` domain

## 6. Data model

**`NotificationSettings`** (`SingletonBaseModel`, edited in the Django admin):

| Field | Type | Default | Note |
|---|---|---|---|
| `recommended_checks` | JSON list of check keys | today's 8 recommended fields | D4: the one list of recommended fields |
| `disabled_kinds` | JSON list of kind keys | `[]` | switch a kind off without a deploy. Stores the kinds switched *off*, so a kind added later starts active. The admin shows checkboxes *Active notifications*. |
| `reminders_enabled` | bool | `False` | |
| `reminders_active_since` | datetime, null | set when reminders are first enabled | rollout guard, see §11 |
| `reminder_first_after_days` | small int | 14 | "time delta relative to the initial entry" |
| `reminder_repeat_after_days` | small int | 30 | 0 = no repeats |
| `reminder_max_count` | small int | 3 | |

`Meta.permissions = [("configure_notifications", "Can configure notifications and recommended fields")]`

**`Notification`** (`UUIDBaseModel`, `TimeStampedBaseModel`):

| Field | Note |
|---|---|
| `kind` | choices from the kind registry |
| `resource` | FK `research.Resource`, null, CASCADE |
| `recipient_user` | FK user, null: curators |
| `recipient_email` | snapshot. The data steward has only this. |
| `context` | JSON: what the text needs (DOI, state, missing checks, URL, actor's name). No sensitive fields. |
| `key` | dedupe key, e.g. `<resource>:reminder:2` |
| `read_at` | null until the recipient dismisses it (D17) |

Unique `(kind, recipient_email, key)`: jobs and retries never create a notification twice. Index on `(recipient_user, read_at)`.

**`Delivery`**: `notification` (FK), `channel` (`email`), `status` (pending, sent, failed, skipped), `attempts`, `sent_at`, `last_error`, `attempt_log` (JSON list, one entry per attempt). Unique `(notification, channel)`. See [§9.1](#91-auditing-delivery-errors).

**`LinkCheck`**: `resource`, `field` (`website` or `preregistration`), `url` (the URL checked; a changed URL resets the row), `last_checked_at`, `last_ok_at`, `failures` (consecutive), `broken_since`. Unique `(resource, field)`.

No auditlog registration: `Notification` and `Delivery` are a log themselves.

## 7. Recommended fields: one configurable list (D4)

Today `Section.recommended` (`rdml/workspace/resources.py`) hard-codes 8 fields. They drive the "recommended" flag on fields, the "X is not set yet." notices, the completeness bar on the edit page, and *Completeness* on *My resources*. One configurable list of **checks** replaces them.

**Catalog** (`rdml/workspace/completeness.py`): `Check(key, label, target, is_met(resource), field=None)`

- **Simple checks**, generated for every field of `ResourceEditForm.Meta.fields`. The label comes from the form; the target is the field name. Empty means `None`, `""` or no m2m rows.
- **Compound checks**, written by hand. Your example "Creator, at least 1; including organization and position" becomes two checks:
  - `creators`: "At least one creator" (target: section `creators`)
  - `creators_details`: "Every creator has an affiliation and a position" (target: section `creators`)

**Wiring:**

- `active_checks()` reads `NotificationSettings.load().recommended_checks`, in catalog order. Unknown keys (a field was removed) are ignored, with a warning on the settings page.
- `bind_sections(..., recommended=<field names of the active simple checks>)` replaces `Section.recommended`. `rdml/ui/sections.py` stays generic. Field flags and field notices work as today.
- Compound checks become `Notice(OPEN, message, "creators")` in the view. The live section counters already count notices that are not tied to a field (`counters.js`).
- *Implemented:* a compound check adds no notice when another notice already points at its section: with no creator, the DOI warning "A DOI needs at least one creator." says it already. A list of zero checks hides *Completeness*.
- Completeness = checks met / active checks. `count_recommended()` becomes `completeness(resource, checks)`. The prefetch on *My resources* also needs the creator rows (with affiliation and position).
- The live completeness bar in `counters.js` counts only `[data-recommended]` fields. The progress element gets `data-progress-base="<compound checks met>"`, which is added to that count.
- The migration's default is today's list (`date_start`, `abstract_en`, `cv_subject_areas`, `keywords`, `cv_geographic_areas`, `data_protection_concept`, `archiving_access_availability`, `archiving_access_license`). Nothing changes on deploy; the "0 of 8" assertion in `test_workspace_home.py` keeps passing. Administrators then add `creators`, `creators_details`, `website`, `abstract_en`, …
- The label stays "recommended", because nothing blocks saving.

## 8. Triggers

### 8.1 Events: explicit calls, not model signals

The actor is known at the call site, and imports, shell sessions, fixtures and tests never send mail by accident.

| Event | Call site |
|---|---|
| `resource_created` | `rdml/workspace/views.py: resource_new` after saving; `rdml/research/admin.py: ResourceAdmin.save_model` when adding |
| `doi_registered` | `rdml/doimanager/views.py: datacite_transition`, success branch, `transition_to in PUBLIC_STATES` |
| `curator_added` | `rdml/workspace/forms.py: CuratorsFormMixin._save_m2m` (curators before vs. after: *New research resource* and the admin's edit form); `rdml/research/admin.py: ResourceAdmin.save_related` (the same comparison) |
| `resource_published` | `rdml/research/admin.py: ResourceAdmin.save_model`, when `is_public` is among the changed fields and now true. Only the Django admin can set `is_public`. |
| ~~`doi_metadata_outdated`~~ (dropped, D19) | `rdml/workspace/views.py: resource_edit` and `rdml/research/admin.py` after saving: changed fields (form and creator rows) ∩ `DATACITE_SOURCE_FIELDS`, and the DOI state is in `PUBLIC_STATES`. Key: `<pk>:outdated:<when DataCite last received metadata>`, so it is sent once until the next push. |

All go through `transaction.on_commit`. The actor is excluded where they are a user recipient: an admin who adds themselves as curator gets no `curator_added`. The data steward address is never excluded (D14).

*Implemented (P5):*

- `resource_published` also fires when a resource is added in the backend as public. Its key holds the time, so publishing again after unpublishing notifies again.
- (Dropped, D19.) `doi_metadata_outdated` keyed on `<pk>:outdated:<state>:<last_pushed_at>`. Both the DOI manager's *Update metadata at DataCite* and batch runs set `last_pushed_at`, and the one remaining transition (registered → findable) changes the state. Changed fields are the form's `changed_data` ∩ `DATACITE_SOURCE_FIELDS`, plus *Creators* / *Contributors* when an inline row was added, deleted or changed in a DOI field.
- `embargo_ending` fires for embargoes ending in 0–30 days, keyed by date, so a missed day loses nothing and a changed date notifies again.
- `no_curators` is keyed by ISO week (`no_curators:2026-W50`). The settings preview lists every resource without an active curator.

### 8.2 Periodic jobs (Huey, `rdml/notifications/tasks.py`)

Times are UTC, like `sync_datacite_states` (03:00).

| Task | When | What it does |
|---|---|---|
| `check_urls` | daily 04:00 | updates the `LinkCheck` of every filled-in URL field (`website`, `preregistration`); notifies when one breaks |
| `send_due_reminders` | daily 06:00 (07:00 Berlin) | reminder rules, §8.3 |
| `send_embargo_notices` | daily 06:00 | `embargo_ending` for embargoes ending in 30 days (key `<pk>:embargo:<date>`) |
| `send_no_curators` | weekly, Monday 06:00 | `no_curators` (key `no_curators:<ISO week>`) |
| `purge_notifications` | weekly, Sunday 05:00 | deletes notifications older than 12 months |
| `deliver_notification(delivery_id)` | on demand | `retries=3`, `retry_delay` 15 min |

### 8.3 Reminder rules

```
for each resource with ≥ 1 active curator and ≥ 1 unmet active check:
    start = max(resource.created, settings.reminders_active_since)
    n     = reminders already sent for this resource; last = when the latest was sent
    due   = (n == 0 and now ≥ start + first_after_days)
         or (0 < n < max_count and repeat_after_days > 0 and now ≥ last + repeat_after_days)
    if due: notify("fields_reminder", curators, context={missing checks}, key=f"{pk}:reminder:{n + 1}")
```

- "Initial entry" means `resource.created`.
- `n` counts per resource, not per curator: a curator added later gets only the next reminder.
- Resources without curators get no reminder. They are counted in the preview (and in the weekly `no_curators` list).
- The email links to the edit page with the sections of the missing checks open (`edit_url(resource, open_ids)`).
- v1 sends one email per resource and curator; there is no digest.
- *Implemented:* the count comes from the stored reminders (keys `<pk>:reminder:<n>`). The purge deletes them after 12 months, so a record still incomplete then starts a new series. Reminders never switched on count as switched on *now* (nothing due), so the preview shows nothing before the first switch-on. `notifications_due --send` refuses while reminders are off.
- *Implemented:* *My resources* shows no separate *Open items: N*: *Completeness X of Y* says the same.

### 8.4 URL checks (D11)

- `linkchecker(url)` runs daily for every filled-in URL field of a resource: `website` and `preregistration`, the same fields the save-time check covers (`LinkCheckMixin`).
- Two consecutive failures: `broken_since` is set to the first failure, and the curators and the data steward are notified **once** per broken period (key `<pk>:<field>:<broken_since date>`).
- When the site is reachable again: `failures = 0`, `broken_since = None`, no email; the notices disappear.
- A changed URL resets the row; until the next check, a row whose URL is no longer the resource's does not count as unreachable (`LinkCheckQuerySet.broken()`, `unreachable()`; review finding). The save-time check (`LinkCheckMixin`) already rejects unreachable new URLs.
- The email says "RDML could not reach … from its server": some sites block automated requests.
- *Implemented:* `LinkCheck` stores `failing_since` (the first failure of the current run) and `failures`; "broken" means `failures >= LinkCheck.BROKEN_AFTER` (2), so the key date is `failing_since`. A field emptied since drops its row. No admin of its own: the settings page lists the unreachable links, and *Research resources* has the filter.

## 9. Delivery and email

- **Channel API:** `class Channel: key; skip_reason(notification) -> str; send(notification) -> list` (raises on failure; returns the test drive addresses it went to instead, D20), registered in `CHANNELS = {"email": EmailChannel()}`. A kind lists its channels (default `("email",)`). A new channel is one class and one registry entry.
- **EmailChannel:** plain-text email built with Django's standard mail tools (§9.2). Reply-To is the data steward, so curators who answer reach the right person.
- **Links:** absolute, `https://<Site domain>`, like `landing_page_url()`. Curator emails add: "*My resources* works only from the institute network or VPN."
- **Test drive** (D20): while `test_drive_addresses` are set, every email goes to them only (tagged, no Reply-To, the intended recipient above the text); status `redirected`.
- **No data steward address** in Branding: the delivery is `skipped`, with that reason, and the settings page shows a warning.
- **Failures:** see §9.1.
- **Language:** English, the app's language; texts are marked for translation.

### 9.1 Auditing delivery errors

Every attempt to send is recorded, whether it succeeds or not, so an administrator can always answer: *was this mail sent, when, and if not, why not?*

**What is recorded**, on the `Delivery`:

| Field | Content |
|---|---|
| `status` | `pending` → `sent`, `failed` or `skipped` |
| `attempts` | number of attempts so far |
| `attempt_log` | one entry per attempt: `{"at", "outcome": "sent" \| "transient" \| "permanent" \| "skipped", "error": "<exception class>: <message>", "smtp_code", "recipient"}` |
| `last_error` | the error of the latest failed attempt, for the list view |
| `sent_at` | when the mail server accepted the mail |

`attempt_log` is append-only. An entry is written before the task re-raises for a retry, so even a crashing consumer leaves a trace.

**Error classes:**

| Kind | Examples | Handling |
|---|---|---|
| transient | `OSError` (connection refused, DNS failure, `TimeoutError` from the mailer's 30 s timeout), `SMTPServerDisconnected`, `SMTPConnectError`, any `SMTPResponseException` with a 4xx code | retried by Huey (3×, 15 min apart). After the last retry: `failed`. |
| permanent | `SMTPRecipientsRefused` and other `SMTPResponseException`s with a 5xx code (`smtp_code` and the server's reply are recorded), `ValueError` (an invalid address, or a line break in a header) | no retry: `failed` at once |
| configuration | `MailerDoesNotExist`, `InvalidMailer` | no retry: `failed`, logged at ERROR at once: every mail would fail the same way |
| skipped | no recipient address (data steward unset, or a curator without an email) | `skipped`, with the reason in `attempt_log`; not an error. A kind switched off creates no notification at all, so nothing is skipped. |

**Where errors surface:**

- **Logger** `rdml.notifications`: a transient error is logged at WARNING; the final failure at ERROR, which reaches `ADMINS` through the existing handler (its mailer fails silently, so a mail outage cannot loop).
- **Django admin, *Notifications › Deliveries*:** a read-only list with filters for status, channel, kind and date. It shows `last_error`, and the full `attempt_log` on the detail page. The *Notifications* log also shows the delivery status per notification (§10.2).
- **Warnings:** the admin index and the settings page show "N deliveries failed in the last 7 days" and "N deliveries pending for over 1 hour" (the consumer is probably down), each linked to the filtered list.
- **Retry:** the admin action *Send failed deliveries again* queues them again. The action is recorded in the delivery's Django admin history (`log_change`, as `remove_staff_status` in `rdml/accounts/admin.py` does), and the new attempts go on the same `attempt_log`.

**Stuck deliveries:** when the Huey consumer starts (`@on_startup`, like `fail_interrupted_runs` in `rdml/doimanager/tasks.py`), it queues every delivery still `pending` again. A `pending` delivery older than 1 hour counts as stuck in the warnings above.

**Out of scope for v1:** bounces. A mail the server accepted (`sent`) can still bounce later to `DEFAULT_FROM_EMAIL`. RDML cannot see that without reading that mailbox; it is noted as a possible later step.

**Retention:** deliveries are purged together with their notifications (12 months).

### 9.2 Email with Django 6.1 tooling (D18)

Checked against the installed Django 6.1.3 (`django/core/mail/`) and the 6.1 docs: *Sending email*, *Migrating email to mailers*, and the 6.0 and 6.1 release notes. Only standard Django tools; no email library.

**Mailer.** The docs recommend one `MAILERS` alias per purpose ("transactional notifications and bulk …"). Notifications get their own alias next to `default` and `admin-logging` in `rdml/settings/base.py`:

```python
"notifications": {
    "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    # Without a timeout, SMTP waits forever and blocks the single Huey worker.
    "OPTIONS": {"host": env.str("EMAIL_HOST"), "port": env.int("EMAIL_PORT", default=25), "timeout": 30},
},
```

The `if DEBUG:` block maps it to the console backend, like the other two. No new `.env` variable.

**Building and sending:**

```python
message = EmailMessage(
    subject=subject,  # one line, see below
    body=body,
    to=[notification.recipient_email],
    reply_to=[steward] if steward else None,
    headers={"Auto-Submitted": "auto-generated", "X-RDML-Notification": notification.kind},
)
message.send(using="notifications")
```

- **`EmailMessage`, not `send_mail()`:** `send_mail()` cannot set Reply-To or headers. All arguments are keywords: positional arguments are deprecated since 6.0.
- **Deprecated, never used:** `fail_silently`, `connection=`, `get_connection()`, direct backend instances, and `BadHeaderError` (it is now `ValueError`). Errors must raise, so the delivery audit sees them.
- **One recipient per message.** Django's SMTP backend ignores recipients the server refuses while it accepts others: `smtplib` returns them and Django drops that return value. With exactly one recipient, a refusal raises `SMTPRecipientsRefused` and belongs to exactly one `Delivery`.
- **From:** `DEFAULT_FROM_EMAIL` (`from_email` is left out). If a display name is wanted later, use `email.headerregistry.Address`, never an f-string (the docs call it unsafe).
- **`Auto-Submitted: auto-generated`** (RFC 3834): tells mail servers not to send out-of-office replies to it. **`X-RDML-Notification: <kind>`** lets the data steward filter in their mail client.

**Templates** (`rdml/notifications/templates/notifications/email/`), rendered with `render_to_string()`:

- `base.txt` with `{% block content %}`; one `<kind>.txt` per kind, extending it; `<kind>_subject.txt` for the subject.
- Every text template is wrapped in `{% autoescape off %}`, as Django's own password-reset email is. Otherwise a title like "Health & Safety" arrives as `Health &amp; Safety`.
- **Subject:** rendered, then collapsed to one line (`" ".join(subject.split())`), because a line break in a header raises `ValueError`. It is prefixed with `EMAIL_SUBJECT_PREFIX` (Django adds that only to `mail_admins`).

**"Nicely formatted" plain text:**

- A greeting with the name, then one or two short sentences saying what happened and what to do.
- Facts as an aligned block (`Resource:`, `DOI:`, `Since:`), lists with `- `, and blank lines between blocks.
- Lines of at most 72 characters, written so in the templates (no automatic reflow). URLs stay whole, each on a line of its own, so mail clients make them clickable.
- Dates as `YYYY-MM-DD`, as in the app. No Markdown or HTML markup.
- A signature after the standard delimiter `-- ` (dash, dash, space): sender, why the recipient gets this email, the data steward contact, and the VPN hint for *My resources*.
- Plain text only for now (`EmailMessage`, `text/plain`). HTML can come later as `EmailMultiAlternatives.attach_alternative()`, in the channel only.

Example (`doi_registered`, to a curator):

```text
Subject: [rd.csl.mpg.de]: DOI registered: Civic Panel 2024

Hello Ada Example,

The DOI of a research resource you curate is now registered.

  Resource:  Civic Panel 2024
  DOI:       10.12345/abcd-efgh
  State:     registered: it resolves, but search engines
             do not list it yet

The DOI leads to the public landing page:
https://doi.org/10.12345/abcd-efgh

Your record in My resources:
https://rd.csl.mpg.de/workspace/resource/3f0c9a2e-…/

-- 
Research Data Management, ACME Institute
You receive this email as a curator of "Civic Panel 2024".
Questions? Reply to this email, or write to datasteward@acme.example.
My resources works only from the institute network or via VPN.
```

**Testing:** the test runner replaces every `MAILERS` backend with `locmem`, so tests use `mailoutbox` (pytest-django), and no mail leaves the machine. Since 6.1 each message records its mailer: tests assert `sent_using == "notifications"`, the Reply-To and `Auto-Submitted` headers, a one-line subject with the prefix, a title with `&` arriving unescaped, and lines of at most 72 characters apart from URLs.

## 10. Where notifications appear

### 10.1 Workspace (curators)

- ***My resources*:**
  - A *Notifications* block above the list shows the user's unread notifications, newest first, at most 10: the text, a link to the resource, the date and *Dismiss*. A *Dismiss all* button clears them.
  - Each resource row adds *Open items: N* (unmet checks) and an *Unreachable link* badge.
- **Edit page:**
  - If a reminder was sent and checks are still unmet, a page notice reads "Reminder of 2026-12-01: 3 recommended fields are still empty." The fields themselves are already flagged.
  - If a URL is unreachable, a WARNING notice on its field (`website`, `preregistration`) reads "Unreachable since …".
  - A *Notifications* block in the aside lists the latest notifications of this resource for this user; unread ones have *Dismiss* there too.
  - Only *Dismiss* marks a notification as read. Opening the resource does not (D17), so nothing disappears unnoticed.
- **New views**, `@workspace_page` and POST only:
  - `workspace:notification_dismiss` (pk): only the user's own notifications, a 404 otherwise
  - `workspace:notifications_dismiss_all`
- Administrators who open resources they don't curate see only their own notifications.

### 10.2 Django admin (administrators)

- ***Notifications › Notification settings*** (singleton, needs `configure_notifications`):
  - checkbox lists of the recommended checks and the active kinds
  - the reminder timings
  - a read-only **preview**: reminders due now, resources without curators, unreachable URLs
  - a warning when Branding has no data steward address
- ***Notifications › Notifications***: a read-only log.
  - Columns: kind, resource, recipient, created, read, delivery status.
  - Filters: kind, status, date.
  - A `Delivery` inline, and the action *Send failed deliveries again*.
- ***Notifications › Deliveries***: a read-only list of every attempt to send, with errors and the *Send again* action (§9.1). Warnings about failed and stuck deliveries appear on the admin index and the settings page.
- *Research resources*: a list filter *Unreachable URL* (P4).
- A *Recent notifications* block in the admin index sidebar, below *Recent actions* (`rdml/templates/admin/index.html`, D16): the 10 latest notifications, all kinds and recipients, each with its delivery status and a link to its log entry. Only shown to users who may view notifications.

## 11. Safety

- **Rollout:** reminders are off by default. `reminders_active_since` keeps old resources from all being reminded on day one: their first reminder comes `first_after_days` after reminders are enabled. Check the preview and `./manage.py notifications_due` (a dry run) first.
- **Deduplication:** the unique `(kind, recipient_email, key)` means re-runs and retries never send twice.
- **No accidental mail:** events are explicit calls (§8.1), and tests use `mailoutbox`.
- **Privacy:** only RDML users and the data steward get mail; creators don't (D1). `context` holds only what the text needs. Notifications are purged after 12 months.
- **Single worker:** URL checks (5 s timeout each) can briefly delay deliveries. That is fine at the current scale.

## 12. Files

**New:**

- `rdml/notifications/`: see §5, plus `migrations/0001_initial.py` (one initial migration: the four of P1–P4 were squashed before the first deploy), `templates/notifications/email/*.txt` and `tests/`
- `rdml/workspace/completeness.py`

**Changed:**

| File | Change |
|---|---|
| `rdml/settings/base.py` | `LOCAL_APPS += ["rdml.notifications"]`; the `notifications` mailer with a 30 s timeout, and its console backend in the `if DEBUG:` block (§9.2) |
| `rdml/ui/sections.py` | `recommended` becomes a parameter of `bind_sections()`; `Section.recommended` is removed |
| `rdml/workspace/resources.py` | `recommended=` removed from `RESOURCE_SECTIONS`; `recommended_fields()` / `count_recommended()` use the checks |
| `rdml/workspace/views.py`, `urls.py` | `home`, `resource_edit`; the dismiss views; emits `resource_created` |
| `rdml/workspace/templates/workspace/home.html`, `resource_edit.html` | the notification blocks; open items; notices |
| `rdml/ui/static_src/js/counters.js` | `data-progress-base` |
| `rdml/doimanager/views.py` | emits `doi_registered` |
| `rdml/research/admin.py` | emits `resource_created` on add; the *Unreachable URL* filter |
| `rdml/conftest.py` | fixtures: data steward (Branding), Huey immediate, no network for URL checks |
| `docs/administration.md`, `docs/onboarding.md` | see §15 |

## 13. Phases

Each phase can ship on its own.

- [x] **P0** Review this plan; settle the [open questions](#open-questions) (2026-12-11)
- [x] **P1 Core + events:** the app, models, kinds, channels, `notify`/`deliver`, the Huey delivery task with the delivery audit (§9.1: `attempt_log`, error classes, *Deliveries* admin, warnings, *Send again*, re-queueing at startup), the settings admin with its permission, the notification log; `resource_created`, `doi_registered` and `curator_added`; the *Notifications* block and dismiss views in *My resources*; tests; docs
- [x] **P2 One list of recommended fields:** the check catalog, the settings field, the workspace refactor, the `counters.js` base; tests; docs
- [x] **P3 Reminders:** the job and rules, the preview, `notifications_due`, the edit-page notices; tests; docs
- [x] **P4 URL checks:** `LinkCheck`, the job, notices, the admin filter; tests; docs
- [x] **P5 Extras** (D13): `resource_published`, `embargo_ending`, `no_curators`; `doi_metadata_outdated` was implemented, then dropped in the review (D19)

## 14. Testing and verification

**Automated** (`.venv/bin/pytest`; not `uv run`):

- Per kind: the recipients, and that a second run sends nothing (`mailoutbox`).
- Email format (§9.2): `sent_using == "notifications"`, Reply-To, `Auto-Submitted`, a one-line prefixed subject, `&` unescaped, lines of at most 72 characters apart from URLs.
- No data steward address: the delivery is `skipped`, with the reason in `attempt_log`.
- Delivery errors (SMTP mocked to raise): a transient error is retried, and each attempt lands in `attempt_log`; after the last retry the status is `failed` and an ERROR is logged. A permanent error (`SMTPRecipientsRefused`) fails at once, without a retry. *Send again* adds new attempts to the same log and records the admin history entry. Consumer startup queues pending deliveries again. The warnings count failed and stuck deliveries.
- Reminder schedule, with `now` passed in: the first reminder, repeats, the maximum, the rollout guard, no curators.
- Checks: simple and compound (creators); the default list is still "0 of 8".
- `LinkCheck`: the two-failure threshold, recovery, and a reset on a changed URL (`linkchecker` monkeypatched).
- Permissions: the settings admin needs `configure_notifications`; dismiss works only on the user's own notifications (404 otherwise) and only by POST.
- Workspace: the *My resources* block, the edit-page notices; opening the edit page leaves notifications unread, and *Dismiss* (single, all) marks them read.

**Manual** (`DEBUG=True`, so mail goes to the console; `./manage.py run_huey`, or `HUEY_IMMEDIATE=True`):

1. Create a resource in *My resources*: the data steward email appears on the console.
2. DOI manager on the TEST DataCite instance, draft → registered: emails to the curators and the data steward, and a notification on the curator's *My resources*.
3. Enable reminders with `reminder_first_after_days=0`. `./manage.py notifications_due` lists what is due; `--send` sends it. Check the email links: the sections with missing checks open.
4. Set a website (and, separately, a preregistration URL) to an unreachable host and run `check_urls` twice: a notice on the field, a badge on *My resources*, and emails.
5. Delivery errors: with `DEBUG=False` and `EMAIL_HOST` pointing at an unused port, create a resource. The delivery shows transient attempts in *Deliveries*, then `failed`, and the admin index shows the warning. Point `EMAIL_HOST` back, use *Send again*, and check that the same `attempt_log` ends with `sent`.
6. Docs: `make screenshots` if the layouts changed.

## 15. Docs to update

- `docs/administration.md`:
  - a new section *Notifications*: who gets what (the §4 catalog), the data steward address required in Branding, the settings page and its permission, rollout steps
  - *Task consumer*: the new schedules
  - *Group permissions* for `rdml-admins`: `notifications | notification settings | Can configure notifications and recommended fields`, `notifications | notification | Can view`
- `docs/onboarding.md` (curators): the emails they get, the notifications on *My resources*, and that reminders stop once the recommended fields are filled in; the daily URL check.

## Open questions

All answered on 2026-12-11; the decisions are in the [decision log](#decision-log). New questions get the next number (Q11, …).

| # | Question | Proposed default |
|---|---|---|
| Q1 | Notify about *draft* DOIs too? | **Decided, D8** |
| Q2 | Reminder timings? | **Decided, D9** |
| Q3 | Remind about public resources and resources with a DOI too? | **Decided, D10** |
| Q4 | Check `preregistration` URLs too? | **Decided, D11** |
| Q5 | One email per resource, or a digest per curator? | **Decided, D12** |
| Q6 | Which proposed extras (§4), and when? | **Decided, D13** |
| Q7 | Send `resource_created` even when the data steward created the resource? | **Decided, D14** |
| Q8 | Email language? | **Decided, D15** |
| Q9 | A *Recent notifications* block on the admin index? | **Decided, D16** |
| Q10 | Mark notifications read on opening the edit page, in addition to *Dismiss*? | **Decided, D17** |

## Decision log

| # | Date | Decision |
|---|---|---|
| D1 | 2026-12-11 | "The researcher" for DOI notifications means the **curators**. Creators (`Person`) are not notified in v1. |
| D2 | 2026-12-11 | The administrators' recipient is the **data steward address**, `Branding.data_steward_email`: one shared address, no per-user permission. |
| D3 | 2026-12-11 | The "web admin" for unreachable websites is the **data steward**. |
| D4 | 2026-12-11 | **One** configurable list of recommended checks replaces `Section.recommended`. The completeness bar, the notices and the reminders all use it. |
| D5 | 2026-12-11 | Curator-facing parts go in the workspace, admin-only parts in the Django admin (first step). This departs from the general direction that "admins work in `/workspace/`"; revisit after P4. |
| D6 | 2026-12-11 | The recommended-checks configuration is in the Django admin, gated by a new custom permission (`notifications.configure_notifications`). |
| D7 | 2026-12-11 | Every attempt to send is audited: each `Delivery` keeps an append-only `attempt_log`, and errors are classified as transient or permanent. Failures are logged and listed in the Django admin, with warnings and a recorded *Send again* (§9.1). |
| D8 | 2026-12-11 | `doi_registered` is sent when a DOI becomes *registered* and when it becomes *findable*, at most once per state and DOI (key `<doi>:<state>`). Drafts send nothing: they can still be deleted. (Q1) |
| D9 | 2026-12-11 | Reminder defaults: the first 14 days after creation (or after reminders are enabled, if later), then every 30 days, at most 3. Admins can change them on the settings page. (Q2) |
| D10 | 2026-12-11 | Reminders go out for all resources: public ones and ones with a DOI too. When curators fill in DOI fields later, DataCite keeps the old metadata until an admin re-sends it (`doi_metadata_outdated` was dropped, D19: a batch dry run shows outdated DOIs). (Q3) |
| D11 | 2026-12-11 | The daily URL check covers every URL field of a resource, `website` and `preregistration`, the same fields as the save-time check. The kind is renamed `url_unreachable`; recipients as in D3. (Q4) |
| D12 | 2026-12-11 | The daily jobs send one email per resource and recipient; there is no digest. Accepted risk: a mass outage (e.g. the institute web server) sends the data steward one email per affected resource. If that hurts, add a digest later: the per-resource notifications go in-app only, and one `digest` notification per recipient and job run carries the email. No model change needed. (Q5) |
| D13 | 2026-12-11 | Extras kept: `curator_added` (P1); `resource_published`, `embargo_ending`, `doi_metadata_outdated`, `no_curators` (P5). `record_complete` is dropped. (Q6) `doi_metadata_outdated` was dropped later (D19). |
| D14 | 2026-12-11 | `resource_created` always emails the data steward address, whoever created the resource: the mailbox records every new resource. Actor exclusion (§8.1) applies only to user recipients, never to the data steward address. (Q7) |
| D15 | 2026-12-11 | Emails are in English, the interface's language. Texts are marked for translation, so German can follow together with a German interface. (Q8) |
| D16 | 2026-12-11 | The Django admin index shows a *Recent notifications* block: the 10 latest, all kinds and recipients, with their delivery status. It sits next to the D7 delivery warnings. (Q9) |
| D17 | 2026-12-11 | Only an explicit *Dismiss* or *Dismiss all* marks a curator's notification as read; opening the resource does not. *Dismiss* is offered wherever an unread notification is shown (*My resources*, the edit page's aside). (Q10) |
| D18 | 2026-12-11 | Emails use standard Django 6.1 tools, checked against the 6.1 docs: their own `notifications` mailer with a timeout, `EmailMessage(...).send(using="notifications")`, one recipient per message, `render_to_string()` with `.txt` templates in `{% autoescape off %}`, `locmem` and `mailoutbox` in tests. No deprecated APIs. Nicely formatted plain text for now; HTML possibly later (§9.2). |
| D19 | 2026-12-11 | Pre-merge review. **Reminders** keep their behaviour: the weekly purge deletes notifications older than a year, reminders included, so a record still incomplete after a year gets a new series (documented). **`doi_metadata_outdated` is dropped for v1**: its key on `last_pushed_at` missed edits after a push that changed nothing (UNCHANGED does not bump it), and edits outside the two save paths (contributor popups, persons, organizations) never reached it. A DataCite batch *dry run* shows the outdated DOIs instead (docs). If it is wanted again: a nightly comparison like the dry run, not save hooks. |
| D20 | 2026-12-11 | **Email test drive** before going live: `NotificationSettings.test_drive_addresses`, edited in the admin. One field: set means test drive, empty means live (no separate switch). While set, `EmailChannel.send()` (read at send time) sends each email once to all these addresses instead of its recipient: subject tagged *[Test drive]*, no Reply-To, a block above the text naming the recipient (and the Reply-To it would have had), header `X-RDML-Original-To`. The delivery gets the status *Sent to the test drive* (`redirected`), the attempt log `redirected_to`; the admin index and settings page warn. Only emails are gated: in-app notifications, notices and reminders work as always. Emails of the test drive are not sent again later (once per person). The field starts empty: enter the addresses right after the first deploy. |
