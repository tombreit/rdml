<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->
# DataCite 4.7 alignment, institutional affiliation (ROR) gap, batch re-submission

> **Living document.** Update the decisions log (§3), progress (§7) and changelog (§8) as work proceeds.
>
> | | |
> |---|---|
> | Status | IMPLEMENTED on `datacite-doi-fixes` and verified on DataCite TEST (2026-11-24); deployed, Phase 0 done; rollout open: cutover, then PROD dry and live run |
> | Scope | Narrow: publisher ROR, creator affiliations, publicationYear, 4.7 vocabularies, client hardening, batch run. Extra DataCite fields (F4) deferred. |
> | Branch | `datacite-doi-fixes` |
> | Created / last updated | 2026-11-24 / 2026-11-24 |
> | Upstream reference | DataCite Metadata Schema 4.7 (released 2026-03-03, REST API support announced 2026-03-05/23) |

---

## 1. Context

Researchers register DOIs for research resources via DataCite (`rdml/doimanager/`). We want to:

1. Align our DataCite payload with the **current schema 4.7**. Only 4.7, no backward-compatibility shims.
2. Add a **batch re-submission** of all DOIs. It starts from a Django admin button, writes a downloadable log, and is recorded in all of our audit trails.
3. Close the **institutional affiliation gap**. The relation to the MPI-CSL (ROR `https://ror.org/04a8rd767`, dev DB `organization/organization/4e1055e6-…`) does not reach DataCite.
4. Report any other DataCite fields that are missing or sent incorrectly.

---

## 2. Findings (review of current state)

### F1 — The MPI-CSL / ROR gap: what exactly is missing

RDML already *stores* the relation correctly. `Organization` "Max Planck Institute for the Study of Crime, Security and Law" has `ror_id = https://ror.org/04a8rd767`, `Resource.publisher` → `Organization`, and `CreatorPerson.person_organization` → `Organization`. The gap is entirely in **serialisation** (`rdml/doimanager/metadata.py`):

| # | Problem | Evidence (dev DB, 2026-11-24) |
|---|---|---|
| a | `publisher` is sent as a **plain string** (`resource.publisher.name`, `metadata.py:135`), so DataCite never receives `publisherIdentifier` (ROR) even though `Organization.ror_id` is set. | Last recorded PUT in `datacite_history`: `"publisher": "Max Planck Institute for the Study of Crime, Security and Law"` |
| b | Creators are sent **without any `affiliation`** (`get_creators`, `metadata.py:12-51`). `CreatorPerson.person_organization` / `Person.organization` are never used. | 34 of 43 creators on DOI resources are affiliated with MPI-CSL; none of this reaches DataCite |
| c | **Data quality:** a duplicate `Organization` "csl.mpg.de" (`af428789…`, no ROR, no name) is used as publisher. | 8 resources, **4 of 13 DOIs** currently carry publisher "csl.mpg.de" |
| d | Read-back cannot show identifiers. `get_metadata`/state GETs do not pass `?affiliation=true&publisher=true`, so even correct data would be shown as plain names. | `rest_client.py:380-443` |

The organisational unit is deliberately **out of scope for now** (decision D2). Only the organisation/publisher matters for this round.

### F2 — Schema 4.7 status

- The **REST JSON API** is version-agnostic. DataCite generates kernel-4 XML with the current schema, and 4.7 is supported for create and update. No `schemaVersion` needs to be (or should be) sent. JSON attribute names did not change in 4.7.
- 4.7 vs. 4.6: resourceTypeGeneral **+Poster, +Presentation**; relatedIdentifierType **+RAiD, +SWHID**; relationType **+Other**; new sub-property **`relationTypeInformation`**. Nothing was removed.
- 4.6 vs. 4.5: resourceTypeGeneral +Award, +Project (already present); contributorType **+Translator (missing)**; relationType +HasTranslation/IsTranslationOf; dateType +Coverage.
- 4.5: **publisher becomes an object** with `publisherIdentifier`, `publisherIdentifierScheme`, `schemeUri`, `lang`. The plain string is the legacy form, so dropping it is consistent with "no backward compatibility".
- Our vocabularies: `DataCiteResourceTypeGeneral` (`doimanager/models.py:18`) is missing Poster and Presentation. `DataCiteContributorType` (`models.py:86`) is missing Translator. `RelatedResource.RelationType` (`research/models/base_models.py:195`) is a small subset (fine as a subset, but it should come from one 4.7 source).

### F3 — Fields sent incorrectly or sub-optimally

| Field | Today | Issue | Proposal |
|---|---|---|---|
| `publicationYear` | `date_start.year` (project start) | 4.7: "year when the data was or will be made publicly available" (embargo end, else registration year) | Decision D3: freeze existing DOIs, correct rule for new ones |
| `titles` | `title_de` sent with `lang` only | Second-language title should be typed | `titleType: "TranslatedTitle"` for `title_de` (`title_en` stays the main title), confirmed (D10) |
| `creators[].nameType` | missing | Ambiguous person vs. org | `"Personal"` |
| `creators[].nameIdentifiers` | ORCID + CoNE | `Person.gnd_id` is stored but never sent (18 of 43 creators have one) | Add GND: `https://d-nb.info/gnd/<id>`, scheme `GND`, `schemeUri https://d-nb.info/gnd/` |
| `contributors` | not sent (commented out) | `ContributorPerson` model exists with DataCite contributorType | Implement, sharing the person serialiser with creators (resolves the `TODO: merge`) |
| `prefix` | always sent | `hasattr(resource, "doi")` is always False (`metadata.py:124`; the relation is `resource.dataciteresource`); `prefix` is meaningless on PUT | Send `prefix` only on POST (draft creation) |
| `url` | `https://{Site.domain}/…` | Dev Site is `example.com`. A batch PUT from a misconfigured site would **redirect every DOI to the wrong host** | Guard in batch: refuse when the domain looks like dev and the instance is PROD; show a sample URL on the confirm page |
| Preflight | requires `date_start` | Only needed for the wrong publicationYear rule | Drop that requirement; check publisher ROR and affiliation and report as warnings |
| `CreatorPerson.datacite_contributor_type` | field exists, default ContactPerson | DataCite creators have no type, so the field is meaningless | Report only; remove later? (*review*) |

### F4 — Valuable fields we do not send (4.7 recommended/optional): **DEFERRED** (D8)

Kept as a record for a later round. None of this is implemented now.

DataCite metadata is **public (CC0)**, including for `registered` (hidden) DOIs. We must never send `data_protection_concept`, `sensitive_information`, `sensitive_variables`, `anonymization_procedures`, or similar fields.

| DataCite property (obligation) | RDML source (dev fill rate) | Mapping proposal | Priority |
|---|---|---|---|
| Subject (R) | `keywords` (84 links), `cv_subject_areas` (46, has `code`) | keywords → free subjects `lang:en`; subject areas → `subjectScheme` + `classificationCode` (scheme name/URI to confirm, looks like GESIS "Klassifikation Sozialwissenschaften") | P2 |
| Date (R) | `data_collection_start_at/end_at`, `date_start/completed`, `archiving_access_embargo_until` | `Collected` as an RKMS-ISO8601 range at **month** granularity (help text: day not evaluated); project period → `Other` + `dateInformation`, **year only** (help text: only the year is public); embargo → `Available` | P2 |
| GeoLocation (R) | `cv_geographic_areas` (14) | `geoLocationPlace` (country / subdivision name) | P3 |
| RelatedIdentifier (R) | `RelatedResource` (0 rows), `preregistration` URL, `website` | Related resources with a DOI → HasPart/IsPartOf; preregistration → `IsDocumentedBy` **or** 4.7 `Other` + `relationTypeInformation: "Preregistration"` (*review*); website → `IsDocumentedBy` (*review*) | P3 |
| Rights (O) | `archiving_access_license` (1 set) | SPDX `rightsIdentifier` + `rightsUri`. Blocked: `License` choices (`CC_BY`, …) have **no version**, and SPDX needs `CC-BY-4.0` (*review: all 4.0?*) | P3 |
| FundingReference (O) | `research_funding_agency` (8; one is "n/a") + `research_funding_grant_id` | `funderName`; identifiers need a new ROR / Crossref Funder ID field on `CVResearchFundingAgency`; `awardNumber` only if exactly one agency; skip "n/a" | P3 |
| Description `Methods` (R) | sampling / mode of collection / time-dimension texts | Only after a content/privacy review | P3 |
| Size / Format (O) | `FileInfo` (17) | Low value for project-level DOIs | P4 / skip |

`language` (ISO 639-1 de/en), `types`, and the abstracts are correct.

### F5 — Robustness and security issues in the current client and view

1. **Findable DOIs can never be updated.** Metadata is pushed only on state transitions, and `DOI_TRANSITIONS["findable"] = []`, so the admin "Update DOI" button is a no-op. Edits after publication never reach DataCite.
2. **CSRF on irreversible actions.** Transitions (including publish → findable, which cannot be undone) are plain **GET** links (`@require_GET`, `transitions.html`). With the default SameSite=Lax session cookie, a top-level cross-site navigation can trigger them. → Change to POST + CSRF token.
3. `errors.py` factory: **422 Unprocessable Entity** (DataCite's validation error) falls through to `DataCiteServerError`, and the JSON:API `errors[]` are not parsed into readable messages. 429 is not handled.
4. No retry or backoff for 429/5xx, no `requests.Session` reuse, a fixed 15 s timeout.
5. `datetime.utcnow()` (`rest_client.py:107`) is deprecated (the project runs Python 3.14).
6. 18 `print()` calls in `doimanager`; there is no logger.
7. `get_media` reads `resp.json()["relationships"]` (wrong JSON:API path; dead code).
8. Dead templates: `metadata_compare.html` and `doi_manage.html` reference attributes that don't exist (`rdml_metadata_flat`, `metadata_diff`, `action_url`), and the `htmx_doi_*` partials are orphaned.
9. `DataCiteResource` is **not registered with django-auditlog**, and `datacite_history` is never displayed.
10. The view's GET has side effects (`get_or_create`). The existing test `test_datacite_manager_draft_transition` passes `transition_to` as a query param, so it never exercises the transition.
11. Dev DB note: 11 of 13 DOIs carry the PROD prefix `10.57801`, while the active config is TEST (`10.82490`). The batch must skip prefix mismatches instead of failing on them.

---

## 3. Decisions log

| ID | Decision | By / date |
|---|---|---|
| D1 | Stay on the DataCite **REST JSON API**. Target 4.7 vocabularies; send no `schemaVersion`; legacy forms dropped (publisher always an object). | proposal |
| D2 | Institutional relation: **only organisation/publisher** for now (publisher ROR + creator affiliations). OU ROR/mapping deferred. | user, 2026-11-24 |
| D3 | publicationYear: **freeze existing DOIs** (local field backfilled from DataCite's current value) and apply the **correct rule to new DOIs** (embargo-end year, else the year of first register/publish). | user, 2026-11-24 |
| D4 | Batch runs execute in **Huey** with the **SQLite backend** (as in other projects). | user, 2026-11-24 |
| D5 | Batch log is stored in the DB and downloaded as `.log` through a permission-checked admin view, not in MEDIA (which is unauthenticated and served only under DEBUG). | proposal |
| D6 | Duplicate organisation "csl.mpg.de" is merged **manually in the admin** by a curator before the batch run. No data migration. | user, 2026-11-24 |
| D7 | The unused `organization.Publisher` model is **removed** (migration drops the table). | user, 2026-11-24 |
| D8 | **No extra DataCite field groups** this round (subjects, places, dates, related identifiers, rights, funding, methods). F4 and its questions about licence versions, subject scheme, funder IDs and relation types are deferred. | user, 2026-11-24 |
| D9 | Batch run includes **draft** DOIs; it never changes a DOI's state. | user, 2026-11-24 |
| D10 | Small corrections to already-sent fields (`nameType` + GND, `titleType` on `title_de` with `title_en` as the main title, contributors) are **in scope, but in a separate dedicated commit**. | user, 2026-11-24 |
| D11 | Batch refreshes `citation_snippet` for **findable** DOIs after a successful push. Skipped in dry runs and on the DataCite TEST instance. | user, 2026-11-24 |
| D12 | `CreatorPerson.datacite_contributor_type` stays; noted as a later cleanup. | user, 2026-11-24 |

---

## 4. Implementation plan

### Commit plan

Each commit leaves the test suite green.

1. Remove the unused `organization.Publisher` model (D7).
2. DataCite client hardening (Phase 1).
3. 4.7 vocabularies + XSD drift test + ROR validator (Phase 2a).
4. Metadata builder core: publisher ROR, creator affiliations, publicationYear freeze, preflight (Phase 2b).
5. **Small corrections, a dedicated commit** (D10): `nameType` + GND, `titleType`, contributors (Phase 2c).
6. Huey + batch run + audit trails + admin + CLI (Phase 3).
7. Single-resource fixes: POST/CSRF transitions, push-metadata action, dead-template cleanup (Phase 4).
8. Docs: Huey consumer service, batch how-to (`docs/administration.md`, README).

### Phase 0 — Data cleanup (manual, before the first live batch run; D6)
- A curator reassigns the 8 resources with publisher "csl.mpg.de" to the MPI-CSL organisation in the admin, then deletes the duplicate (`Resource.publisher` is `PROTECT`, so reassign first). Do this in prod before the PROD dry run.

### Phase 1 — DataCite client hardening (`rdml/doimanager/datacite/`)
- `errors.py`: map 422 → `DataCiteUnprocessableError(DataCiteRequestError)` and 429 → `DataCiteRateLimitError`; parse JSON:API `errors[]` (`source`, `title`) into a readable message.
- `request.py`: use a `requests.Session` per client, configurable timeout, and retry with backoff for 429/5xx (honour `Retry-After`).
- `rest_client.py`:
  - `get_metadata()` / `get_datacite_doi_state()` pass `affiliation=true&publisher=true`.
  - Add `update_metadata(doi, attributes)`: PUT without `event` and without `prefix`, so the state is unchanged. The existing `update_doi()` can be reused or simplified.
  - Use `datetime.now(UTC)`.
  - `_log_history()` accepts an optional `context` (e.g. `{"batch_run": <id>, "actor": <user>}`).
  - Fix or drop `get_media`.
- Replace `print()` with `logging.getLogger("rdml.doimanager")` across the app.

### Phase 2 — 4.7 vocabularies and metadata builder
**2a (commit 3)**
- New `rdml/doimanager/datacite/vocabularies.py`: a single source for the 4.7 controlled lists (ResourceTypeGeneral, ContributorType, RelationType, RelatedIdentifierType, DateType, DescriptionType, TitleType, NameType, FunderIdentifierType).
  - `models.py` and `RelatedResource.RelationType` import from it (+Poster, +Presentation, +Translator). This produces AlterField migrations.
- Drift guard: vendor the 4.7 `include/datacite-*-v4.xsd` controlled-list files under `rdml/doimanager/datacite/schema/kernel-4.7/` with a REUSE annotation (check the DataCite license).
  - A test parses their `xs:enumeration`s with stdlib `xml.etree` and asserts equality with `vocabularies.py`.
  - When 4.8 ships, dropping in the new files makes the test show exactly what changed. No new dependency.
- `Organization.ror_id`: add a validator (`^https://ror\.org/0[a-z0-9]{6}\d{2}$`) and a data migration that normalises bare IDs to the URL form.

**2b (commit 4)**
- Rewrite `rdml/doimanager/metadata.py`:
  - `build_datacite_attributes(resource, *, publication_year, for_create=False) -> dict` with `select_related`/`prefetch_related` (no N+1).
  - **publisher** → `{"name", "publisherIdentifier": ror, "publisherIdentifierScheme": "ROR", "schemeUri": "https://ror.org/", "lang": "en"}`. Identifier keys appear only when `ror_id` is set.
  - **creators**: a shared `_person()` serialiser (ORCID, CoNE as today) plus `affiliation` from `CreatorPerson.person_organization`, falling back to `Person.organization`, each `{name, affiliationIdentifier, affiliationIdentifierScheme: "ROR", schemeUri}` when a ROR is present.
  - `prefix` only when `for_create`.
  - `preflight(attributes) -> (errors, warnings)` replaces the ad-hoc required-field check. Mandatory: creators, title, publisher, publicationYear, types. Warnings: publisher without ROR, creators without affiliation.
  - Keep `get_rdml_metadata()` as a thin wrapper only if needed by callers (`views.py` is the only one).
- publicationYear (D3):
  - New `DataCiteResource.publication_year` (`PositiveSmallIntegerField`, null).
  - Service helper `resolve_publication_year(dr, remote_attrs)`: if the DOI is registered/findable and the local value is null, adopt the remote value. If it is a draft or new, use the embargo-end year if the embargo is in the future, else the current year. It is fixed at the first `register`/`publish`.

**2c (commit 5, dedicated; D10)**
- `_person()`: `nameType: "Personal"` and the GND identifier (`https://d-nb.info/gnd/<id>`, scheme `GND`, `schemeUri https://d-nb.info/gnd/`).
- `titles`: `title_en` is the main title (untyped); `title_de` is sent with `titleType: "TranslatedTitle"`.
- `contributors`: `ContributorPerson` → DataCite contributors via `_person()` plus `contributorType`; this resolves the `TODO: merge` in `metadata.py`.

### Phase 3 — Huey + batch re-submission
- Dependency: add `huey` to `pyproject.toml` and run `make requirements` (pip-compile with hashes).
- Settings (`rdml/settings/base.py`):
  - Add `"huey.contrib.djhuey"` to `INSTALLED_APPS`.
  - `HUEY = {"huey_class": "huey.SqliteHuey", "name": "rdml", "filename": DATA_DIR / "huey.sqlite3", "immediate": env bool (default False), "consumer": {"workers": 1, "worker_type": "thread"}}`.
  - Tests switch to `HUEY.immediate = True` via fixture.
- Models (`rdml/doimanager/models.py`):
  - `DataCiteBatchRun(TimeStampedBaseModel, UUIDBaseModel)` with:
    - `started_by` (FK user), `status` (queued/running/succeeded/completed_with_errors/failed), `dry_run`
    - Snapshots of `datacite_instance`, `doi_prefix`, `site_domain`
    - `started_at`, `finished_at`; counters `total/updated/unchanged/skipped/failed`
    - `log` (TextField), `results` (JSONField: one dict per DOI), `task_id`
    - Meta permission `run_datacite_batch`.
  - `DataCiteResource` gains `publication_year`, `last_pushed_at`, and `last_push_run` (FK, SET_NULL).
  - `auditlog.register(DataCiteBatchRun, exclude_fields=["log", "results"])` and `auditlog.register(DataCiteResource, exclude_fields=["datacite_history"])`.
- Service `rdml/doimanager/services.py`, shared by the batch, the single-resource action and the CLI:
  - `eligible_dois()`: DataCiteResource with a DOI whose prefix equals the active config prefix, in any state including draft (D9). State is never changed.
  - `push_resource(dr, *, client, actor, run=None, dry_run=False) -> ItemResult`:
    1. GET remote (with `affiliation`/`publisher` detail).
    2. Resolve publicationYear.
    3. Build and preflight the payload.
    4. Diff the keys we manage against the remote values and record the changed keys.
    5. Unless `dry_run`, PUT `update_metadata`.
    6. On success, set `last_pushed_at`/`last_push_run`.
    7. If the DOI is findable, not a dry run and the instance is PROD, refresh `citation_snippet` via `utils.get_citation_snippet` (D11).
  - Errors never abort the run, except 401/403, which abort it.
- Task `rdml/doimanager/tasks.py`:
  - `@db_task()` + `@lock_task("datacite-batch")`, run inside `auditlog.context.set_actor(run.started_by)` so auditlog entries carry the real actor.
  - Iterate, append timestamped lines to `run.log`, save counters per item (progress), and set the final status.
- Audit trails written per run:
  1. **django-auditlog**: the run (create + status/counter changes), and `DataCiteResource` updates (`last_pushed_at`, `publication_year`) with the actor.
  2. **Django admin `LogEntry`**: `LogEntry.objects.log_actions(user_id, [resource], CHANGE, "DataCite metadata re-submitted (batch run <id>, changed: …)")`. It shows in the resource's admin History and in "Recent actions" (`log_actions` is the Django 6.1 API, already verified).
  3. **`datacite_history`**: each PUT entry carries `batch_run` and `actor`.
  4. **Python logging**: logger `rdml.doimanager.batch`.
- Admin (`rdml/doimanager/admin.py`, templates under `rdml/templates/doimanager/admin/`):
  - `DataCiteBatchRunAdmin`: read-only list and detail (status, counters, log preview). No add or change; delete is superuser-only.
  - Changelist object-tool **"Start DataCite batch update…"** (button style from `templates/admin/base_site.html`), also linked from the DataCiteResource changelist.
  - Custom `get_urls()` views wrapped in `admin_site.admin_view` and permission-checked:
    - **Confirm page** (GET): shows TEST/PROD prominently, the prefix, the Site domain with a sample landing URL, the eligible/skipped counts, and a **dry-run checkbox, on by default**.
    - **Start** (POST + CSRF): runs the guards (active config; no queued/running run; site domain sane for PROD), creates the run, enqueues the task, and redirects to the run detail page.
    - **Download log**: `text/plain` attachment `datacite-batch-<YYYYmmdd-HHMM>-<dry|live>.log` (header with config snapshot plus per-DOI lines and a summary).
  - The run detail page auto-refreshes while queued/running (htmx polling; `django-htmx` is installed).
- Management command `datacite_push_metadata [--dry-run] [--doi DOI …] [--sync]`: the same service, for CLI and cron use.
- Ops docs (`docs/administration.md`, README):
  - systemd unit for `./manage.py run_huey`; the huey SQLite file in `data/` must be writable by both mod_wsgi and consumer users.
  - Rollout procedure (§6).

### Phase 4 — Single-resource flow fixes (`views.py`, `transitions.html`)
- Transitions become POST forms with `{% csrf_token %}` (`@require_POST` for the transition endpoint).
- New "Push metadata to DataCite" action for any existing DOI (fixes F5.1), via `services.push_resource`.
- Use the shared builder and services. Remove `print()`s and dead templates (`metadata_compare.html`, `doi_manage.html`, `datacite/htmx_doi_*.html`); optionally replace them with a small "local vs. DataCite" diff panel fed by the service diff.
- Show `datacite_history` read-only (pretty JSON) in `DataCiteResourceAdmin`.

---

## 5. Review questions (resolved 2026-11-24)

| # | Question | Outcome |
|---|---|---|
| 1 | Duplicate "csl.mpg.de" organisation: manual fix or data migration? Unused `Publisher` model? | Manual fix in the admin (D6); remove `Publisher` (D7) |
| 2 | Title rule: `title_en` main, `title_de` as `TranslatedTitle`? | Yes, in the dedicated small-corrections commit (D10) |
| 3 | Which F4 field groups this round? | None, scope stays narrow (D8) |
| 4 | Licence versions for SPDX mapping | Deferred with F4 |
| 5 | Subject-area scheme name/URI | Deferred with F4 |
| 6 | Funder identifiers, grant-ID attribution | Deferred with F4 |
| 7 | Preregistration/website relationTypes | Deferred with F4 |
| 8 | Refresh `citation_snippet` in the batch? | Yes, findable DOIs only (D11) |
| 9 | Include draft DOIs in the batch? | Yes (D9) |
| 10 | Drop `CreatorPerson.datacite_contributor_type`? | No, note only (D12) |
| 11 | Identifier field + DataCite mapping for `OrganizationalUnit` | Deferred (D2) |

**Still open / later rounds:** F4 field groups (with Q4–Q7), the `OrganizationalUnit` identifier (Q11), dropping `CreatorPerson.datacite_contributor_type` (Q10), and Methods descriptions (need a privacy review).

---

## 6. Verification

**Automated** (`pytest`, settings `rdml.settings`; Huey immediate mode via fixture; the DataCite client is monkeypatched as in `doimanager/tests/test_datacite_manager_view.py`):
- Builder (commit 4): MPI-CSL fixture with ROR → publisher object with `publisherIdentifier`; creator affiliation with ROR (via `person_organization`, and via the `Person.organization` fallback); no identifier keys when the ROR is empty; no sensitive fields in the output.
- Small corrections (commit 5): GND identifier, `nameType`, `titleType` on `title_de`, contributors with `contributorType`.
- Citation snippet: refreshed only for findable DOIs on a PROD live run; untouched in dry runs and on TEST.
- Vocabulary drift test against the vendored 4.7 XSDs.
- publicationYear: frozen remote value adopted; embargo rule for new DOIs.
- Errors: 422 → `DataCiteUnprocessableError` with a parsed message; 429 retried.
- Batch:
  - Prefix mismatch is skipped; a 404 or a preflight failure is recorded as failed and the run continues.
  - 401 aborts the run.
  - Dry run sends no PUT.
  - Counters and status are set; log download returns an attachment.
  - auditlog `LogEntry` rows for the run and the DataCiteResource carry the actor; an admin `LogEntry` CHANGE exists per resource; `datacite_history` entries carry `batch_run`.
- Permissions: users without `run_datacite_batch` get 403 on the confirm, start and download views. Transitions reject GET.

**Manual, end to end:**
1. Dev with the TEST config: run `./manage.py run_huey` and start a dry run from the admin. Check the log: 11 PROD-prefix DOIs skipped, 2 TEST DOIs show changed keys.
2. Live run against `api.test.datacite.org`. Then `curl "https://api.test.datacite.org/dois/<doi>?affiliation=true&publisher=true"` shows `publisher.publisherIdentifier = https://ror.org/04a8rd767` and the creator affiliations with ROR. Cross-check in Fabrica test.
3. Production rollout:
   - Phase 0 cleanup.
   - Deploy and start the Huey consumer.
   - **Dry run on PROD** and review the log with the team.
   - Live run, then spot-check 2–3 DOIs via `api.datacite.org` and doi.org.

---

## 7. Progress

- [x] Plan reviewed together (review questions §5 resolved)
- [x] Commit 1 — remove `organization.Publisher` (`75ed086`; preceded by `375ce26`, see §7.1)
- [x] Commit 2 — client hardening, Phase 1 (`fa7ba12`)
- [x] Commit 3 — 4.7 vocabularies, XSD drift test, ROR validator, Phase 2a (`1f9a7b7`)
- [x] Commit 4 — builder core: publisher ROR, affiliations, publicationYear, preflight, Phase 2b (`13918f0`)
- [x] Commit 5 — small corrections: nameType + GND, titleType, contributors, Phase 2c (`4b4b227`)
- [x] Commit 6 — Huey + batch run + audit + admin + CLI, Phase 3 (`90a746e`)
- [x] Commit 7 — single-resource fixes: POST/CSRF, push action, cleanup, Phase 4 (`af602da`)
- [x] Commit 8 — docs (`794052d`)
- [x] TEST instance dry run (2026-11-24, copy of the dev DB): 11 PROD-prefix DOIs skipped; both TEST DOIs report
      `creators` and `publisher` changed (no ROR at DataCite yet), nothing else; the draft additionally reports
      `publicationYear` (draft: current year by design), the findable DOI keeps its frozen 2020
- [x] Follow-up fixes on the branch (see §7.2): ORCID `X` checksum (`5eddcfd`), ADMINS as plain addresses
      (`4ab9634`), email via Django 6.1 `MAILERS` (`43b2ede`, `e4d7cff`: SMTP, console with DEBUG=True;
      `EMAIL_BACKEND` removed, `EMAIL_PORT` optional, default 25)
- [x] Merge review against `main` (2026-11-24), fixes: batch runs survive a consumer restart, failing citation
      service keeps the stored citation (`6bdb5ba`); landing pages show a stored DOI state, synced nightly, no
      DataCite request on public pages (`bc078e2`); missing DataCite configuration and empty DOI handled in the DOI
      manager (`7e509d6`); unused `normalize_ror_id` removed (`5b67f67`). Verified with a real consumer on a copy
      of the dev DB: an interrupted run is marked failed at startup, the queued dry run completes and fills the DOI
      states, `sync_states()` against TEST, a landing page renders with the network blocked
- [x] Affiliation gap (the reason for this branch) verified on the code side: for `10.57801/17fr-za05` the payload
      carries the MPI-CSL ROR in all 4 creator affiliations and in the publisher. On DataCite TEST
      `GET /dois?affiliation-id=ror.org/04a8rd767` finds the updated `10.82490/gkkm-cp09`, i.e. DataCite's index
      links it to the institute. On PROD the same query for prefix `10.57801` returns 0 until the PROD live run
- [x] Deploy with depp (README → "Deployment (depp)"): the pod migrates on start and runs the Huey consumer as
      its `worker` container; import the old production data (README → "Moving from the former mod_wsgi
      installation"); grant `run_datacite_batch` to `rdml-admins`
- [x] `.env` (local and production): `ADMINS` as plain addresses (`ADMINS=a@example.org,b@example.org`), remove
      `EMAIL_BACKEND`, keep `EMAIL_PORT` only if it is not 25. With DEBUG=False mail now always goes via SMTP to
      `EMAIL_HOST`. Then `./manage.py sendtestemail --admins`: a wrong `ADMINS` value fails silently for error mails
- [x] Phase 0 — manual data cleanup in prod (before the PROD dry run): 4 DOIs of the dev copy still have the
      publisher "csl.mpg.de" (no ROR); their creators already get the MPI-CSL affiliation
- [x] TEST instance live run (2026-11-24, copy of the dev DB, run `fb9af0f7`): DataCite accepted both PUTs.
      Read back with `?affiliation=true&publisher=true`: publisher and MPI-CSL creator affiliations carry
      `https://ror.org/04a8rd767`, GND IDs accepted, states unchanged (findable, draft), findable DOI kept
      publicationYear 2020. A second dry run reports both DOIs *unchanged*. All four audit trails recorded the
      run with the user.
- [ ] PROD rollout. DataCite PROD has 16 DOIs under `10.57801` (2026-11-25), **all findable**: a live run
      changes public metadata at once. 15 point to `https://rd.csl.mpg.de/resource/<uuid>/`; `10.57801/8n5m-qt41`
      points to `keeper.mpdl.mpg.de` (probably not created by RDML). A dry run only reads from DataCite; locally it
      stores the run and the DOI states, nothing else. The cutover comes first, before any other change.
    - [ ] Cutover (README → "Moving from the former mod_wsgi installation"): stop changes on the old installation,
          final import, prx `rd.csl.mpg.de` → `rdml.apps.csl.mpg.de`, old vhost off. Check:
        - `https://rd.csl.mpg.de/healthz/` returns 200 (404 while the old installation answers);
        - a DOI resolves via doi.org to its landing page;
        - an LDAP login works;
        - `/admin/` works from an allowed IP.
    - [ ] Redo what lived only in the new database (the final import replaces it):
        - grant `run_datacite_batch` to `rdml-admins`; the old schema has no such permission, so the grant is
          always lost;
        - the organization "csl.mpg.de" is gone, else redo Phase 0 (it is lost if it was done on the new instance);
        - *Backend › Sites* is exactly `rd.csl.mpg.de`. The batch refuses only development domains: e.g.
          `rdml.apps.csl.mpg.de` would pass, and a live run would redirect every DOI there.
    - [ ] Optional: ROR IDs for the organizations of the 8 creators without one (§7.2); otherwise a second run later.
    - [ ] PROD dry run: admin *Doimanager › DataCite batch runs › Start DataCite batch update* (*Dry run* checked),
          or `depp exec -- python3 manage.py datacite_push_metadata --user <email>` (runs without the worker). It
          also fills the stored DOI states, which the import wiped.
    - [ ] Review the log. Expected:
        - PROD instance, prefix `10.57801`;
        - every RDML DOI is *would update* with `creators`, `publisher`, possibly `titles` and `contributors`;
        - `publicationYear` does **not** appear (findable DOIs keep their frozen year);
        - `url` does **not** appear. If it does, check the Site domain, and whether `10.57801/8n5m-qt41` (keeper) is
          in RDML;
        - warnings list the creators without ROR.
    - [ ] PROD live run.
    - [ ] Spot-check 2–3 DOIs: `https://api.datacite.org/dois/<doi>?affiliation=true&publisher=true`. Then
          `https://api.datacite.org/dois?affiliation-id=ror.org/04a8rd767&prefix=10.57801` should no longer return 0

### 7.1 Deviations from the plan

- **ruff config** (`375ce26`): the pre-commit ruff flags RUF012 on every Django `Meta`/`ModelAdmin` list
  (52 in the repo), which blocked commits touching those files. RUF012 is ignored project-wide; other
  pre-existing findings are fixed only in files touched here.
- **Huey 3.5.4** (current major version): `SqliteHuey`, `db_task`, `run_huey`. No `lock_task` (merge review): a
  lock left by a killed consumer blocked every later run. The single worker runs tasks one after another,
  `check_can_start()` refuses a second active run, and a startup hook marks runs left *running* as failed.
- **Only changed DOIs are sent**: each DOI is compared with its DataCite record first (`services.changed_keys`,
  errs on the side of "changed"); the counter is called `sent` (`updated` is the timestamp of the base model).
- **CLI** is `datacite_push_metadata [--live] [--queue] [--user EMAIL]`, dry run by default. No `--doi` filter:
  single DOIs use the new *Update metadata at DataCite* button.
- **auditlog for runs** tracks identity, status and timing only; the counters change with every DOI and would
  write one entry per DOI.
- **publisher `lang`** is not sent: organization names are not necessarily English.
- **Vendored XSDs** are CC-BY-4.0: `LICENSES/CC-BY-4.0.txt` and a REUSE annotation were added.
- The unreachable "hide" transition code (findable → registered) was removed with the view split.
- **Run detail page** refreshes with `<meta http-equiv="refresh">` every 5 s while a run is active, no htmx
  polling.
- **`vocabularies.py`** holds only the lists in use (ResourceTypeGeneral, ContributorType, RelationType,
  NameType, TitleType, DescriptionType). RelatedIdentifierType, DateType and FunderIdentifierType come with the
  deferred F4 fields.
- The optional **"local vs. DataCite" diff panel** (Phase 4) was not built: the batch log and
  `services.changed_keys` show what differs.
- **DOI state stored locally** (merge review, not planned): `DataCiteResource.state`, refreshed by transitions,
  the DOI manager page, batch runs (dry runs included) and a nightly Huey periodic task (03:00 UTC). Landing
  pages render it and make no DataCite request; before, every landing page view asked DataCite live.

### 7.2 Found during implementation, not fixed (candidates for later)

- ~~`validate_orcid` rejects valid ORCID iDs whose checksum character is `X` (e.g. `0000-0002-1694-233X`).~~
  Fixed (`5eddcfd`): `X` accepted, the checksum is validated.
- ~~`ADMINS` uses (name, address) pairs, deprecated in Django 6 (warning when the new `rdml` logger mails admins).~~
  Fixed (`4ab9634`): plain email addresses (`ADMINS=a@example.org,b@example.org`); existing `.env` files need updating.
- ~~`EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT` are deprecated by Django 6.1 `MAILERS`.~~ Fixed (`43b2ede`,
  `e4d7cff`): SMTP in the main settings, console in the `if DEBUG:` block (mail.E001 silenced there); error mails
  to ADMINS use their own mailer with `fail_silently`.
- 8 creators on DOI resources belong to organizations without ROR ID (e.g. Universität Göttingen, University of
  Portsmouth): add ROR IDs to these organizations before the PROD run, the batch log lists them as warnings.
- `core/helpers.py`: `humanized_flatten`, `diff_json_to_html`, `json_html_highlighter` are unused.
- Merge review, accepted as is: an error after a successful PUT (e.g. a locked SQLite DB) logs the DOI as failed
  without `last_pushed_at`; the next run reports it *unchanged*. The stricter ORCID validation would block
  saving a person with a non-canonical stored ORCID; all 10 ORCIDs in the dev copy are valid.

## 8. Changelog
- 2026-11-24 — Initial draft: review findings, user decisions D2–D4 recorded.
- 2026-11-24 — Joint review: D6–D12 recorded, F4 deferred, commit plan added.
- 2026-11-24 — Implemented commits 1–8, TEST dry run verified; progress, deviations and new findings recorded.
- 2026-11-24 — TEST live run verified.
- 2026-11-24 — ORCID, ADMINS and email (MAILERS) fixes; deviations and rollout status brought up to date.
- 2026-11-24 — Merge review against `main`: fixes committed, affiliation gap verified on code and DataCite TEST.
- 2026-11-25 — Deploy, `.env` and Phase 0 done. PROD rollout checklist: cutover first (then redo what lived only
  in the new database), Site domain, no `url` in the dry-run log, then dry and live run.
