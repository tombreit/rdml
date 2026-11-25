<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->
# Researcher workspace: a non-admin editing UI for curators

> | | |
> |---|---|
> | Status | IN PROGRESS: implementation started 2026-11-26, see *Implementation log* |
> | Branch | `new-researcher-frontend` |

## Context

Researchers maintain their research resources in the Django admin today. The admin is unwelcoming for occasional users. A curator also needs a whole set of model permissions (`rdml-editors`) before inlines, lookups and the list work at all (`docs/administration.md` › Curators). The result: researchers don't maintain their data.

Goal: a dedicated, inviting UI for the **curators of a research resource** (`Resource.curators`). It explains itself, so nobody needs the docs to finish a task. Everything else (adding resources, persons, organizations, DOIs, vocabularies) stays in the admin for `rdml-admins`, unchanged. The patterns we need (sections, inlines, field types, lookups, counters) are built as **reusable building blocks**: further modules will follow. Naming follows the Django 6.1 admin (`InlineModelAdmin`, `helpers.Fieldset`, `AutocompleteJsonView`, `AutocompleteMixin`) and Wagtail (panels with `bind`). There is no viewset layer yet: the views are plain functions. Once a second module exists, the repeated pattern in its views shows whether a Wagtail-style `ModelViewSet` is worth extracting.

At the end, remove the corresponding item from `tmp/TODO.md`.

Checked against the installed versions (2026-11-26): Django 6.1.2 (`django.views.decorators.csp.csp_override`, `DjangoTemplates.bound_field_class`, built-in `{% partialdef %}`), django-auditlog 3.4.1, browserslist 4.28.9 (resolves `baseline 2025`).

## Decisions

| Topic | Decision |
|---|---|
| Who | The curators of a resource. In addition, users with `research.change_researchresource` (admins, superusers) may open **every** resource, so they can see what a researcher sees when helping. It gives them nothing new: they can already edit in the admin, and auditlog records who saved. *My resources* (`/workspace/`) lists only the resources a user curates. |
| Permission | Being a curator is the only permission a researcher needs (object level). No Django model permissions: creators, files, lookups and history work for every curator of that resource. |
| Read-only for curators | `is_public`, `slug`, `curators`, DOI and DOI state: shown, never form fields. |
| Lookup widget | Tom Select (npm, bundled by Parcel). Remote search via our JSON endpoint **only for geographic areas** (4,870 rows). Everything else, persons included (49 rows, labelled "Last, First", no email), is a local `<select>` with Tom Select search. Switching a field to remote later = change its widget + add a `LOOKUPS` key. |
| Visibility markers | Every field shown on a public page carries a *Public* marker; fields sent to DataCite carry a *DOI* marker. Both lists are code with drift tests against the real landing page and `build_datacite_attributes`, so a marker can't lie. See *Field visibility*. |
| Concurrent edits | Last write wins: no version check. Most resources have one curator (21 of 24); the history shows who saved what. |
| CSP | The new pages (workspace views, login) **enforce** the existing policy via Django 6's `csp_override`, outside DEBUG; the rest of the site stays report-only. |
| Related resources | Left out for now (no relation exists yet): they stay admin-only. Adding the section later = a tabular inline template, the formset and a scoped `child_resource` queryset (public + own + already linked, so earlier admin relations keep saving; self excluded). |
| URLs | Everything of the app lives under `/workspace/`, so URL and app name match. The edit URL is the public landing URL with `/workspace` in front. UUID only (admins can change slugs). |
| Abstraction | Building blocks only (forms, widgets, sections, lookups, templates, JS); plain function views with one shared curator decorator; no viewset, registry or permission-policy classes yet. |
| Structure | Two flat top-level apps: `rdml/ui` (reusable UI components and the design system, incl. **all** frontend sources) and `rdml/workspace` (the researcher frontend). Nothing new in `core`, no deep nesting. |
| Browsers | Current evergreen browsers only (browserslist `baseline 2025`). Native HTML first (`<details>`, `<dialog>`, `<template>`, `<search>`, invoker commands); JS only where HTML has no answer. |
| JavaScript | Modern ES modules, no jQuery, no globals. Biome (lint + format + import sorting, the JS counterpart of ruff) as a local pre-commit hook; `package-lock.json` is its only version pin. No type check. |

**Further defaults (discussed):**
- Inline rows (creators, files) are added to the auditlog, so the history shows them; this also logs admin edits of these rows.
- Recommended fields (they produce "not set yet" open items): `date_start`, `abstract_en`, `cv_subject_areas`, `keywords`, `cv_geographic_areas`, `data_protection_concept`, `archiving_access_availability`, `archiving_access_license`, plus the DOI-required ones via the preflight. Defined in one tuple in `resources.py`, so it's easy to adjust. (Observed: `archiving_access_availability`'s vocabulary has a single entry, "not yet".)
- `contributors` (ContributorPerson) stays out, as in the admin today.

## URLs

```
/workspace/                                             my resources            workspace:home
/workspace/resource/<uuid>/                             edit form               workspace:resource_edit
/workspace/resource/<uuid>/?open=methods,legal#methods  sections to start open + scroll target
/workspace/resource/<uuid>/lookup/<key>/?q=&page=       autocomplete JSON       workspace:resource_lookup
/workspace/resource/<uuid>/history/                     change history          workspace:resource_history
/resource/<uuid>/                                       public landing page     (doiresolver, unchanged)
/accounts/login/   /accounts/logout/                    own templates; logout POST only
```

- Anonymous → login redirect; outside the allowed IP ranges → 403 (as the dashboard); neither curator nor admin, or unknown UUID → **404** (no existence leak).
- `rdml/urls.py` gets `path("workspace/", include("rdml.workspace.urls"))`. Its own prefix: no ordering dependency on the public `resource/` include, and the public URL space stays untouched.
- The UI calls `/workspace/` *My resources*; the code, URL and namespace say `workspace`.
- `LOGIN_REDIRECT_URL = "workspace:home"` (the default `/accounts/profile/` does not exist).

## Architecture

Two flat top-level apps, like `accounts`, `dashboard` and `doimanager`. **The workspace is built from `ui`**, the way the admin is built from its widgets, helpers, templates and static files.

- `ui`: reusable, domain-free UI components with everything they need (Python, templates, JS, SCSS side by side) plus the site's design system (tokens, Bootstrap theme, fonts). No models, views or URLs; imports nothing from `rdml.*`. A test enforces the import rule, so `ui` can't turn into a junk drawer.
- `workspace`: everything that knows about research resources and curators: access, pages, field choices, texts, lookups. It has no assets of its own.

```
rdml/ui/                      reusable components + design system: no models, no views, no URLs
  apps.py                     installed app, so the form renderer finds its templates
  forms.py                    EDIT_RENDERER, EditBoundField, EditForm, EditInlineFormSet
  widgets.py                  LookupSelect, LookupSelectMultiple
  sections.py                 Notice, Section, InlineSection, bind_sections()
  lookups.py                  lookup_response()
  templates/ui/               field, section, inline_stacked, readonly_field, toc, status
  static_src/                 ALL frontend sources (moved from assets/), built by the root package.json
    js/   app.js              bundle: site (Bootstrap, htmx), every page
          edit.js             bundle: edit-page components + Tom Select
          sections.js toc.js inlines.js lookups.js dirty.js counters.js list-filter.js
    scss/ app.scss edit.scss _tokens.scss _bootstrap_custom.scss _style.scss _<component>.scss
  tests/test_ui.py

rdml/workspace/               the researcher frontend: views, URLs, pages (no assets of its own)
  apps.py
  resources.py                the research resource: sections, intros, recommended fields,
                              lookup whitelist, DOI preflight → notices
  forms.py                    ResourceEditForm, inline formsets
  views.py                    editable_resource decorator, home, resource_edit, resource_lookup, resource_history
  urls.py
  templates/workspace/        home, resource_edit, resource_history
  tests/test_workspace_home.py, test_resource_edit.py, test_resource_lookups.py
```

A later module adds a `<module>.py` (like `resources.py`) plus its views to `workspace`.

### `rdml/ui`: components

| Module | Contents | Admin / Wagtail analogue |
|---|---|---|
| `forms.py` | `EditRenderer(DjangoTemplates)` with `field_template_name="ui/field.html"` and `bound_field_class=EditBoundField` (adds Bootstrap classes + `is-invalid`). **Module-level `EDIT_RENDERER` instance**. `EditForm(ModelForm)`: `default_renderer=EDIT_RENDERER` (admin and global `FORM_RENDERER` unaffected), `_update_errors` override that moves errors for fields outside the form to non-field errors and keeps them in `excluded_field_errors` (pitfall 1), `lookup_urls` kwarg that sets the URL on lookup widgets. `EditInlineFormSet(BaseInlineFormSet)`: renderer, `max_num`/`validate_max`, lookup URLs for its forms and its `empty_form` | `helpers.AdminForm`, `BaseInlineFormSet` |
| `widgets.py` | `LookupWidgetMixin` (`data-lookup-url`, placeholder, allow-clear); `optgroups()` renders **only the selected options** and drops ids the pk field cannot parse (pitfall 4); `LookupSelect`, `LookupSelectMultiple`. Local selects get `data-enhance` for Tom Select, no endpoint | `AutocompleteMixin` |
| `sections.py` | `Notice(level, message, target)`; `Marker(key, label, description)` (generic field markers, rendered next to the label; `ui` knows no meaning); `ReadOnlyField(label, value)`; `Section(id, title, fields=(), intro="", recommended=(), readonly=())`, where a tuple in `fields` is a row; `InlineSection(id, title, formset, intro="")` (stacked; a `layout` option comes with the first tabular inline); `bind_sections(sections, *, form, formsets, readonly_values, notices, open_ids, markers={})` (`markers`: field name or `"<inline>.<field>"` → markers) → bound sections with `rows`, `notices`, `error_count`, `warning_count`, `notice_count`, `is_open`, and for inlines `formset`, `forms`, `empty_form`; `parse_open_ids(value, sections)` (whitelist) | fieldset / `MultiFieldPanel`, `FieldRowPanel`, `InlinePanel`, `HelpPanel`, `get_bound_panel` |
| `lookups.py` | `lookup_response(request, queryset, search_fields, label=str)`: `q` cut to 100 characters and ≤ 5 terms (AND of OR-`icontains`), stable ordering + pk, `Paginator(20).get_page()`, `JsonResponse({"results": [{"id", "text"}], "more"})`. The caller passes an already scoped queryset | `AutocompleteJsonView` |
| `templates/ui/` | `field.html`, `section.html`, `inline_stacked.html`, `readonly_field.html`, `toc.html`, `status.html` (labelled lines); counters rendered once by `{% partialdef section-badges %}`, reused by section header and TOC. Template tags only if includes stop being enough | admin `fieldset.html`, `stacked.html`, `tabular.html` |
| `static_src/` | All frontend sources, see *Frontend sources and bundles* | admin `static/admin/` |

### `rdml/workspace`: the researcher frontend

- `views.py`:
  - `editable_resource` decorator: `login_required` + `restrict_to_ip_range` + `never_cache` + enforced CSP (below), then `get_object_or_404(editable_resources(request.user).select_related(...), pk=pk)` → `view(request, resource)`. `editable_resources(user)` is all `ResearchResource`s for users with `research.change_researchresource`, else `filter(curators=user)`. This is the only access check; every resource view uses it, so none can forget it.
  - `home` (`/workspace/`, `login_required` + `restrict_to_ip_range`): only `filter(curators=user)`, also for admins. `resource_edit` (GET/POST, flow below), `resource_lookup` (GET only; key from the whitelist in `resources.py`, else 404), `resource_history` (auditlog, 50 per page).
  - An admin who isn't a curator of the resource sees a quiet note on the edit page: "You can edit this resource as an administrator. You are not one of its curators."
- `resources.py`: `RESOURCE_SECTIONS` (table below) with intros and recommended fields; `LOOKUPS = {"cv_geographic_areas": (queryset function, search fields)}` (search fields declared here, never copied from the admin); `get_resource_notices(resource)` maps `check_metadata()` onto fields and sections; `readonly_values(resource)` for is_public, slug, landing page, DOI + state, curators; `PUBLIC_FIELDS` and `field_markers(resource)` (see *Field visibility*).
- `forms.py`: `ResourceEditForm(LinkCheckMixin, EditForm)` with an explicit `fields` whitelist (section fields minus read-only), date fields as `<input type="date">`, the lookup widget for `cv_geographic_areas`, link check only for changed URL fields; inline formsets via `inlineformset_factory(..., formset=EditInlineFormSet)` for CreatorPerson and FileInfo, prefixes = section ids.
- The workspace always works with **`ResearchResource`** instances, so auditlog sees the saves (pitfall 2).

### Elsewhere (nothing new in `core`)

- `rdml/research/forms.py`: the link check moves out of `ResearchResourceAdminForm.clean` into `LinkCheckMixin` in the same file; the admin form uses it, unchanged behaviour. `linkchecker` itself stays in `core/helpers.py`.
- `rdml/doimanager/metadata.py`: `DATACITE_SOURCE_FIELDS` (the model fields `build_datacite_attributes` reads, incl. `creators.person`, `creators.person_organization`) next to the builder; `Issue(level, attribute, message)` + `check_metadata(attributes)`; `preflight()` rebuilt on top of it with **identical strings** (`test_metadata.py`, `services.py`).
- `rdml/accounts/urls.py`: `LoginView` with the new `rdml/templates/accounts/login.html` (IP-restricted as today, `redirect_authenticated_user=True`), `LogoutView` (POST only, not IP-restricted).
- `rdml/settings/base.py`: `rdml.ui` and `rdml.workspace` in `LOCAL_APPS`; `LOGIN_REDIRECT_URL`; `_CSP_DIRECTIVES` renamed to `CSP_DIRECTIVES` so views can use it (no new setting).
- Enforced CSP: a small `enforce_csp` view decorator in `rdml/workspace/views.py` applies `csp_override(settings.CSP_DIRECTIVES)`, or `{}` (no header) when `settings.DEBUG`, evaluated per request so tests can toggle it. Used by `editable_resource`, `home` and the login view. Once the whole site enforces `SECURE_CSP`, the decorator goes away.

### Save flow (`resource_edit` POST, as admin `_changeform_view`)

1. `resource` comes from the `editable_resource` decorator.
2. Compute `notices` and the page title **before** binding the form (validation changes the instance in place).
3. Bind the form + inline formsets; validate both (`form.is_valid()` and `all_valid(formsets)`, both always evaluated).
4. Valid → `transaction.atomic()`: `form.save()` (incl. m2m), each `formset.save()` → message "Changes saved." → redirect to the edit URL with the whitelisted `?open=` and `#anchor`. Last write wins (no version check, decided).
5. Invalid → re-render; sections with errors open.

### Notices and counters

- **Errors** (counter a, red): the section's field errors; the inline formset's `total_error_count()` (deleted forms excluded); model errors for fields outside the form (e.g. `is_public`) are routed to their read-only field's section.
- **Warnings** (counter a, outlined): DOI preflight errors mapped to their field/section (`creators`, `title_en`, `publisher`, `language`, `datacite_resource_type_general`, `datacite_resource_type`, `doi`).
- **Open items** (counter b, amber): empty recommended fields ("Abstract (EN) is not set yet."; stored value via `form.initial`), DOI preflight warnings (missing affiliation, publisher ROR: "ask the RDML administrators").
- Unrouted notices and non-field errors (e.g. a duplicate title) go into a page-level alert above the sections.
- The JS updates the open-item counters live from `data-recommended` fields while the researcher types; errors and warnings update on save.

## Edit page: layout and behaviour

### Desktop (≥ 992 px)

```
┌ site header (logged in: My resources, Docs, Log out; Backend only with admin permissions) ──┐
├──────────────────────────────────────────────────────────┬──────────────────────────────────┤
│ My resources › Survey of Youth Victimisation 2019        │  Status                          │
│ Survey of Youth Victimisation 2019        (Merriweather) │   Visibility   Not public        │
│ Last saved 3 Nov 2026 by A. Curator                      │   DOI          draft             │
│ [View public page]  [History]                            │   Curators     A. Curator        │
│                                                          │   Completeness 12 of 19          │
│ ┌──────────────────────────────────────────────────────┐ │                                  │
│ │ ▾ Basics                          1 error   2 open   │ │  Sections (sticky, scrollspy)    │
│ │   intro: what belongs here, who sees it, what is     │ │  ●  Basics             1   2     │
│ │   required                                           │ │  ◐  Creators           1         │
│ │   fields …                                           │ │  ○  Description            3     │
│ ├──────────────────────────────────────────────────────┤ │  ◐  Methods                      │
│ │ ▸ Creators                        1 warning          │ │  ○  Geographic coverage    1     │
│ ├──────────────────────────────────────────────────────┤ │  …                               │
│ │ ▸ Description                               3 open   │ │  [Expand all] [Collapse all]     │
│ └──────────────────────────────────────────────────────┘ │                                  │
│ ┌ sticky save bar ─────────────────────────────────────┐ │  Need help? Docs, contact        │
│ │ Unsaved changes in Basics, Methods    [Save changes] │ │                                  │
│ └──────────────────────────────────────────────────────┘ │                                  │
└──────────────────────────────────────────────────────────┴──────────────────────────────────┘
```

### Mobile (< 992 px)

The sidebar disappears. A sticky bar under the header holds *Sections* and a one-line status. *Sections* opens a modal `<dialog>` with the same TOC and counters, with no JS: `<button commandfor="toc-dialog" command="show-modal">`. It closes with Esc, a close button (`command="close"`) or picking a section. Sections fill the full width, field rows stack, and the save bar stays sticky at the bottom.

### Sections (ResearchResource)

Each section is a native `<details id="…">`. Its `<summary>` holds an `<h2>` title, a chevron and the counters (plain text, nothing interactive), then comes the intro text. Keyboard handling, `aria-expanded` and the open/closed state come for free. The intro says what belongs here, why it matters and **who sees it** (see *Field visibility*); fields carry *Public* / *DOI* markers. The new, longer help texts live in the section definitions (no migrations); the model `help_text` stays for the admin.

| id | Title | Fields (RO = read-only) | Recommended |
|---|---|---|---|
| `basics` | Basics | title_en, title_de, (date_start, date_completed), (organizational_unit, publisher), language, website | date_start |
| `creators` | Creators | inline CreatorPerson, stacked: person (local select with search), person_organization, contribution_position, datacite_contributor_type, (contribution_start_date, contribution_end_date). Hint: "Person missing? Ask the RDML administrators." | DOI: ≥ 1 creator, affiliations |
| `description` | Description | abstract_en, abstract_de, cv_subject_areas, keywords | abstract_en, cv_subject_areas, keywords |
| `methods` | Methods | cv_time_dimension, time_dimension_specified, (data_collection_start_at, data_collection_end_at), population_universe, cv_sampling_procedure, sampling_procedure_specified, sample_size, sample_size_specified, cv_mode_of_collection, mode_of_collection_specified | – |
| `geography` | Geographic coverage | cv_geographic_areas (remote lookup), geographic_area_specified | cv_geographic_areas |
| `files` | Data files | inline FileInfo, stacked, all fields | – |
| `legal` | Legal and ethics | data_protection_concept, sensitive_information, ethical_approval, (research_funding_agency, research_funding_grant_id), preregistration | data_protection_concept |
| `access` | Archiving and access | archiving_access_availability, archiving_access_embargo_until, archiving_access_license, archiving_access_remarks, archiving_access_publications, study_documentation | availability, license |
| `publication` | Publication and DOI | RO: is_public, slug, landing page link, DOI + state (safe without a DataCiteResource); (datacite_resource_type_general, datacite_resource_type); DOI readiness list; "To publish or register a DOI, ask the RDML administrators." | DOI: resource type |

The curators are shown read-only in the sidebar status block.

### Field visibility

Checked in `rdml/templates/doiresolver/`. Nothing is visible on a landing page until `is_public` is set (`Resource.public_objects`). Then three audiences:

| Audience | What they see | Fields |
|---|---|---|
| Everyone (anonymous landing page `/resource/<uuid>/`, list `/resource/`) | → marker *Public* | title_en, title_de, abstract_en, abstract_de, date_start, date_completed, organizational_unit, publisher, website, keywords, datacite_resource_type_general, datacite_resource_type; creators: person (name, **email**, ORCID/CONE/GND from the person record), person_organization, contribution_position |
| DataCite (public CC0 metadata once the DOI is registered or findable) | → marker *DOI* | title_en, title_de, abstract_en, abstract_de, publisher, language, datacite_resource_type_general, datacite_resource_type, archiving_access_embargo_until (publication year), creators: person, person_organization |
| Logged-in RDML users only (yellow block on the landing page, `{% if request.user.is_authenticated %}`, lines 243–428) | no marker | subject areas, all of Methods, Geographic coverage, Legal and ethics (incl. funding, preregistration), Archiving and access, Data files, contribution dates |

- **Correction**: an earlier draft of this plan claimed the legal and ethics texts are public. They are not: they sit in the logged-in-only block. The intros must say so accurately ("Visible to RDML colleagues who are logged in, not on the public page.").
- Marker wording follows the resource state: *Public* when `is_public`, *Public once published* otherwise; *DOI*. No tooltips: screen readers get the full meaning from a visually hidden span ("Shown on the public landing page", "Sent to DataCite with the DOI"), and a one-line legend sits in the sidebar status block.
- Marker style: small outlined label with an icon (globe / DOI), ink on white: never red or amber, so markers can't be mistaken for counters.
- Sections whose fields are all unmarked say so once in their intro instead of repeating it per field.
- Observation (unchanged behaviour, outside this plan): the public landing page shows the creators' **email addresses** from the person records. The Creators intro states this, so researchers know; whether emails should be public is a separate decision.

### Open state, anchors, `?open=`

- Every section id is its anchor.
- Opened on load: `?open=` entries, plus the `#hash` target, plus sections with errors. Without any of these: `basics`.
- The server renders the `open` attribute, so the page is right before any JS runs. Opening or closing a section (`toggle` event) updates the URL via `history.replaceState` (`?open=…`, hash kept), so a reload or a shared link restores the view. A hidden input `open` carries the state through the POST, and the redirect keeps it. The server only ever echoes whitelisted section ids.
- A TOC click opens the section, scrolls to it and sets the hash; `hashchange` opens the target.
- Dirty form: the save bar says "Unsaved changes in …", and `beforeunload` warns before leaving.

### Field types (reusable)

Text, textarea (grows with its content via CSS `field-sizing: content`, no JS), URL (`type="url"`, link checker on save), date (`<input type="date">`), integer, choice, FK/M2M local select (Tom Select enhanced), FK/M2M remote lookup, read-only value, field row (two side by side ≥ md). Inline formsets (stacked): *Add another* clones `empty_form` from a `<template>` (`__prefix__`, as admin `inlines.js`); *Remove* ticks DELETE and strikes the row through until saved. Native constraint validation stays on (`required`, `maxlength`, `type`); invalid fields are styled with `:user-invalid`, so untouched fields never turn red.

### My resources (`/workspace/`) and history

- `/workspace/`: a list (not a card grid) of the user's resources: title, organizational unit, visibility, DOI state, completeness, last updated. Each row links to its edit page, with a secondary link to the public page when the resource is public. A client-side filter (`<search>` + `<input type="search">`) appears with more than ~8 entries. Empty state: "You are not a curator of any research resource yet. The RDML administrators add curators: tell them which resources you work on."
- History: auditlog entries of the resource and of its inline rows: when, who (`get_full_name() or email`, never `remote_addr`), which fields changed (old → new, m2m via `changes_dict`).

## Visual design

Grounding: the subject is the metadata record of a social-science/legal study at a Max Planck institute. The users are researchers who open it a few times a year. The job: complete the record and keep it correct, so it can be published with a DOI. The vernacular is a library catalogue record or a study's documentation, so the edit page reads as **one document**, not a dashboard of cards.

| Token | Value | Use |
|---|---|---|
| `institute-green` | `#006C66` (existing `$mpg-green`) | primary actions, active TOC entry, focus ring, open-section marker |
| `sheet` | `#FFFFFF` | the document surface holding all sections |
| `desk` | `#EEF2F1` (cool green-grey, not cream) | page background |
| `ink` | `#1E2B2A` | body text |
| `pencil` | `#5A6766` | help and intro text (≥ 4.5:1 on white) |
| `open-item` | `#8A5A00` on `#FFF3D6` | open-item counters |
| `error` | `#B42318` on `#FEF3F2` | errors and warnings |

- **Type**: Merriweather (already bundled, as on the public pages) only for the resource title (≈ 1.95 rem) and section titles (1.25 rem), in sentence case: no more ALL-CAPS fieldset titles. UI and body text in the **system font stack**, as on the public pages today: no new font files. Scale 1.25, body 1 rem/1.5, help text 0.875 rem, intros max. 68 ch.
- **Saving**: one *Save changes* for the whole page (decided); per-section saving is out.
- **Language**: English, like the rest of RDML; new strings marked with `{% translate %}`/`gettext` (no locale exists yet). I draft the section intros and help texts from `docs/` and the model `help_text`s; they are reviewed as content in the diff.
- **Layout**: one white sheet, sections separated by hairlines. An open section gets a 4 px institute-green rule on its left edge, a margin marker for where you are. Radii by hierarchy: sheet 8 px, inputs 6 px, counters fully rounded. No shadows except the sticky save bar.
- **The one bold element**: the TOC spine, a thin vertical line with one status node per section (empty, half or full by recommended fields filled; red with errors) and scrollspy highlighting. Everything else stays quiet.
- **Avoided defaults**: SaaS card grid with identical shadows, all-caps eyebrows, "→" on links, middle-dot meta strings (the status block uses labelled lines), monospace data labels.
- **Copy**: plain verbs, sentence case; "Save changes" → "Changes saved."; errors say what to fix ("Methods has 2 errors. Fix them, then save again."); empty states say what to do next.
- **Quality floor**: works down to 360 px, visible keyboard focus, `prefers-reduced-motion` turns off smooth scroll and collapse animation, AA contrast. No inline `<script>` or `style=` in the new templates (CSP).
- **Tokens** live in `rdml/ui/static_src/scss/_tokens.scss`, imported by both bundles, so public pages and the workspace share one palette (`$mpg-green` becomes `institute-green` there).

## Frontend sources and bundles

All frontend sources move from `assets/` to `rdml/ui/static_src/` (`git mv`, history kept). `static_src`, not `static`, so `collectstatic` never publishes raw sources; it's the django-tailwind/Wagtail convention. The tooling stays at the repo root (`package.json`, `node_modules`, `biome.json`). The build output stays in `rdml/static/dist/`, so `_base.html` and the `Containerfile` runtime stage don't change.

- `package.json`: `config.srcdir` → `rdml/ui/static_src`; one `parcel build` with the four entries `js/app.js`, `js/edit.js`, `scss/app.scss`, `scss/edit.scss`.
- `Containerfile` assets stage: `COPY assets ./assets` → `COPY rdml/ui/static_src ./rdml/ui/static_src`.
- `assets/scss/django_admin.scss` isn't referenced by any build script or import: it's deleted in the move commit.
- Two bundles, so `ui` never names `workspace`, not even in a file name:
  - `app` (every page): Bootstrap CSS + the header's collapse, htmx, theme, tokens, fonts, `list-filter.js` (the *My resources* filter, also usable on public lists).
  - `edit` (pages with an edit form): the components below + Tom Select + `edit.scss`. Workspace edit pages load it in addition to `app`. Public landing pages never load Tom Select.
- `edit.js` imports the component modules and calls each `init(document)`; a module does nothing when its `data-*` hooks are missing:
  - `sections.js`: `toggle` → URL sync, open on `hashchange`, open the section of an invalid field (pitfall 7), expand/collapse all
  - `toc.js`: scrollspy with an `IntersectionObserver` (no Bootstrap ScrollSpy), close the TOC `<dialog>` when a section is picked
  - `inlines.js`: add rows from `<template>`, remove rows
  - `lookups.js`: Tom Select from `data-*` attributes, `loadThrottle` 300 ms
  - `dirty.js`: unsaved-changes state and `beforeunload` warning
  - `counters.js`: live open-item counts
- No Bootstrap JS components on the new pages (no collapse, offcanvas or scrollspy); Bootstrap stays for CSS and the existing header.

## Modern HTML, CSS and JavaScript

Target: current evergreen browsers. `browserslist: "baseline 2025"` in `package.json`, read by Parcel (Chrome/Edge, Firefox incl. ESR 153, Safari ≥ 26.2). Check with `npx browserslist` during implementation. No polyfills.

| Need | Native solution | Replaces |
|---|---|---|
| Collapsible sections | `<details>`/`<summary>`; open animation via `::details-content` only under `prefers-reduced-motion: no-preference` | Bootstrap collapse, `aria-expanded` bookkeeping |
| Mobile TOC | modal `<dialog>` + invoker commands (`commandfor`/`command="show-modal"`, `"close"`) | Bootstrap offcanvas |
| Inline row template | `<template>` | hidden `empty_form` div |
| Textarea auto-grow | CSS `field-sizing: content` + `max-block-size` | JS auto-grow |
| Validation styling | `:user-invalid`, native constraint validation | JS-driven `is-invalid` before save |
| *My resources* filter | `<search>` + `<input type="search">` | – |
| Scroll offset under sticky bars | `scroll-margin-top` on sections | JS offset math |
| Status nodes in the TOC | CSS `:has()` (e.g. a section with `[aria-invalid]` fields) | class toggling |

Not used: `closedby="any"` on the dialog (Safari lacks it; Esc and the close button suffice), `hidden="until-found"` (not needed with `<details>`).

**JavaScript conventions** (enforced by Biome where a rule exists):
- ES modules (`import`/`export`), one module per behaviour in `rdml/ui/static_src/js/`; each exports `init(root)`; the bundle entries call them. Loaded as `<script type="module">` (deferred, strict mode, so no `DOMContentLoaded` needed).
- `const`/`let`, arrow functions, `for…of`, optional chaining, `??`, template literals, `async`/`await` + `fetch` with `AbortController` (cancel stale lookups); no `var`, no `forEach`, no jQuery, no `window.*` globals.
- Event delegation on the form, `closest()`; behaviour hooked via `data-*` attributes, never via Bootstrap classes; no inline handlers (CSP).
- Progressive enhancement: without JS the page still saves correctly. Sections open via `?open=`/server state, inlines show their `extra` rows, selects work unenhanced.

**Tooling: Biome** (one fast binary for lint + format + import sorting, the counterpart of ruff):
- `biome.json` at the repo root: `files.includes` = `rdml/*/static_src/js/**`; recommended rules plus `style/useConst`, `style/useTemplate`, `style/noParameterAssign`, `complexity/useOptionalChain`, `complexity/noForEach`, `suspicious/noConsole` (warn); formatter: 2 spaces, line width 120 (like ruff), single quotes. Added to the CC0 annotation in `REUSE.toml` (JSON has no comments; like `package.json`).
- `@biomejs/biome` as an exact-pinned devDependency; `package-lock.json` is the **only** version pin. npm scripts `lint` (`biome check`) and `lint:fix` (`biome check --write`); the editor uses the same binary.
- Pre-commit, a local hook that runs that binary (fails clearly if `npm ci` hasn't run; the build needs it anyway):
  ```yaml
  - repo: local
    hooks:
      - id: biome-check
        name: biome check
        language: system
        entry: npx --no-install biome check --no-errors-on-unmatched
        types: [javascript]
  ```
- The existing `app.js` is brought in line in the same commit: unused `Popper`/`bootstrap`/`htmx` bindings become side-effect imports. Check by hand that the navbar toggle and htmx still work.
- SCSS stays outside Biome for now (its SCSS support is still maturing); revisit when it's stable.
- Developer docs (README setup): `npm ci` before the first commit; `npm run lint:fix` fixes most findings.

## Security checklist

1. Resources only through the `editable_resource` decorator (curators of the resource, or `research.change_researchresource`) → 404 for everyone else. It also applies `login_required` + `restrict_to_ip_range`; `home` gets these two directly. A test asserts that every URL in `workspace.urls` except `home` uses the decorator.
2. Mass assignment: explicit form field whitelist; `is_public`, `slug`, `curators`, `creators`, `contributors`, `child_resources`, `updated` and DOI are never form fields; no RelatedResource formset exists.
3. `Resource.clean()` (no unpublishing with a registered or findable DOI) still runs; its error shows as a message instead of crashing (pitfall 1).
4. FK/M2M ids are validated against the full field querysets (`limit_choices`), not against what the widget showed; the widget survives tampered ids (pitfall 4).
5. Inline pk tampering is safe in Django 6.1 (a foreign pk becomes a new row, foreign rows are never changed or deleted); `max_num=100`, `validate_max=True`. Never override `save_existing`/`save_new` without keeping that skip.
6. Lookup: whitelisted keys only (today just `cv_geographic_areas`, a public vocabulary), GET only, behind `editable_resource`, response `{id, text}` only, `q` ≤ 100 characters and ≤ 5 terms, 20 per page. Local person selects render `str(person)` ("Last, First"), never the email.
7. CSRF on every POST; logout POST only; the login `next` is checked by `LoginView` (`url_has_allowed_host_and_scheme`).
8. CSP **enforced** on the new pages (`enforce_csp`): no inline JS; data for JS goes through `data-*` attributes or `json_script`; no `style=` in new templates.
9. Link checker (SSRF-hardened, existing) runs only for changed URL fields in the edit form.
10. History never shows `remote_addr`; people appear as full name or email.

## Pitfalls found in Django/auditlog source (must be handled)

1. **Model error on a field outside the form**: a ValidationError for a field not in the form makes `ModelForm` raise `ValueError` ("has no field named 'is_public'") → 500. This happens with `is_public=False` + a registered/findable DOI state, a state the nightly DOI state refresh can produce. Fix: `EditForm._update_errors` moves such errors to non-field errors and remembers them in `excluded_field_errors`, so they can be shown in the right section.
2. **Auditlog sender is the proxy**: handlers are connected for `ResearchResource`; saving plain `Resource` instances would log nothing. The workspace always loads `ResearchResource`.
3. **Inline rows are not logged today**: register `CreatorPerson` and `FileInfo` with `get_additional_data()` → `{"resource": "<uuid>"}`; the history queries them.
4. **Tampered invalid UUID in a lookup field**: an admin-style `filter(pk__in=[…])` while rendering would raise → 500. The widget drops values that `pk.to_python` rejects.
5. **Form renderer**: use the module-level instance (a class would build a new template engine per form); templates must sit in an app's `templates/`; the global `FORM_RENDERER` is untouched.
6. **Expression constraints** (`Lower("title_en")`) raise non-field errors: a duplicate title appears in the page-level alert (decided: no mapping to the field, which would need a model and migration change).
7. **Invalid field inside a closed `<details>`**: native validation blocks the submit but can't reliably focus a hidden field, so the user sees nothing ("An invalid form control … is not focusable"). Fix: an `invalid` listener (capture phase, on the form) opens the field's section, so the browser can focus it and show its message.

## Changes outside the new code

- `rdml/templates/includes/header.html`: logged in → *My resources*, *Docs*, *Log out*; *Backend* and *Dashboard* only with `perms.research.change_researchresource`; login link → `accounts:login`. `includes/logout_link.html` → `accounts:logout`.
- `doiresolver/landing_page.html`: the GET link to `admin:logout` (already a 405) becomes the POST logout form, and its "edit" link points to `/workspace/resource/<uuid>/` for curators and admins.
- `dashboard/dashboard.html`: *N yours* → `/workspace/`.
- Side fix (separate commit): `ContributionPositionAdmin.search_fields = ["name"]`. It names a field that doesn't exist; position autocomplete in the admin returns a 500 today.
- Docs: `docs/onboarding.md` (new UI, URLs, sections, what curators can't do and whom to ask, e.g. related resources), `docs/administration.md` (curators no longer need the `rdml-editors` permissions for the new UI; they still need the LDAP staff group to log in; users with *change research resource* can open every resource in the new UI), README feature list.

## Implementation order (one commit each)

1. This plan → `PLANS/researcher-workspace.md`.
2. Move frontend sources: `git mv assets rdml/ui/static_src`, `config.srcdir`, `Containerfile` COPY, delete `django_admin.scss`. Pure move: `npm run build` produces the same `dist/app.{js,css}` as before (diff, ignoring source maps).
3. JS tooling: `biome.json`, local pre-commit hook, devDependency + npm scripts, `browserslist`, `REUSE.toml`; `app.js` cleaned up. All new JS is linted from day one.
4. Preparation: `LinkCheckMixin` (in `rdml/research/forms.py`), `check_metadata` + `Issue` (identical `preflight` strings), auditlog for inline models, admin search_fields fix.
5. `rdml/ui/` Python components + templates + `rdml/ui/tests/test_ui.py`.
6. `rdml/workspace/` (`resources.py`, forms, views, URLs, templates), URL wiring, settings + tests.
7. Login/logout, header, landing page and dashboard links + tests.
8. Frontend: `_tokens.scss`, `edit.js`/`edit.scss` + component modules, `list-filter.js`, Tom Select, `package.json` entries; `npm run build`.
9. Docs (incl. README developer setup), removal of the TODO item.

## Verification

- `pytest` (existing tests unchanged and green, which shows the admin is untouched) plus new tests. Shared fixtures go in a root `conftest.py`, so `research`, `workspace` and `accounts` tests can all use them: `allow_localhost`, `plain_static_storage`, publisher/OU/resource/curator/other user/person with email, `deny_all_ips`; `linkchecker` is monkeypatched. Test file names must be unique project-wide (no `__init__.py`).
  - `rdml/workspace/tests/test_resource_edit.py`:
    - Access matrix for edit and history: anonymous → 302, other user → 404, curator → 200, user with `change_researchresource` → 200 + admin note, superuser → 200, blocked IP → 403, unknown UUID → 404.
    - Every `workspace:` URL starts with `/workspace/`; the public `/resource/<uuid>/` still resolves to the landing page.
    - Save round trip (scalars, M2M, add a creator, delete a file), with auditlog actor and inline entries.
    - Read-only tampering ignored; a posted `relatedresource` formset is ignored.
    - Foreign inline pk unchanged; invalid UUID in `cv_geographic_areas` → 200 with a field error.
    - `is_public` + findable DOI → 200 with "must stay public" (pitfall 1); date order errors open basics.
    - Enforced `Content-Security-Policy` header (with nonce) on edit, history and `/workspace/` when DEBUG is off; none when DEBUG is on.
    - `?open=methods,legal,bogus` whitelisting and preservation through POST.
    - Notices: missing abstract, no creators, creator without affiliation, empty resource type.
    - Every editable `Resource` field is in exactly one section or explicitly excluded.
    - Markers: *Public* / *DOI* rendered on the right fields; wording switches with `is_public`.
  - `rdml/workspace/tests/test_resource_lookups.py`: unknown keys (also `person`, `child_resource`) 404, POST 405, only `{id, text}`, pagination 20/`more`, access matrix.
  - `rdml/workspace/tests/test_workspace_home.py` also: an admin's `/workspace/` lists only resources they curate.
  - `rdml/ui/tests/test_ui.py`: error remap, selected-only widget rendering + invalid ids, inline error counting ignores deleted forms, `EditForm` vs a plain form template, `parse_open_ids` whitelisting, `lookup_response` limits; **import rule**: no module in `rdml/ui/` imports from `rdml.*` (AST scan), and `ui` defines no models or URLs.
  - `rdml/doimanager/tests/test_metadata.py` (extend): `check_metadata` attributes; `preflight` strings unchanged; **drift test**: a resource with a unique sentinel value in every editable field (FK/M2M via sentinel-named objects); a sentinel appears in `build_datacite_attributes()` ⇔ its field is in `DATACITE_SOURCE_FIELDS`.
  - `rdml/workspace/tests/test_field_visibility.py`: **drift test**: the same sentinel resource, public, rendered anonymously at `/resource/<uuid>/` and `/resource/`: a sentinel appears ⇔ its field is in `PUBLIC_FIELDS`. A template change that shows or hides a field fails this test until the list (and so the marker) is updated.
  - `rdml/accounts/tests/test_login_logout.py`: template, IP 403, redirect to `/workspace/`, safe and unsafe `next`, logout GET 405 / POST, enforced CSP header on the login page.
  - `rdml/workspace/tests/test_workspace_home.py`: only own resources, anonymous redirect, blocked IP 403.
- `pre-commit run --all-files` (reuse, ruff, ruff-format, django-upgrade, biome-check); `./manage.py check`; `npm run build`.
- Manual: `./manage.py runserver`, log in as a curator-only user. Then check:
  - `/workspace/`; edit a resource, including adding and removing an inline row, lookups, a validation error, `?open=` links, TOC scrollspy, unsaved-changes warning, history.
  - At 1280 px and 375 px (screenshots via the browser).
  - With DEBUG off: no CSP violations in the console on the new pages (enforced there, so a violation breaks something visibly). Tom Select, htmx and the header must all work.
  - A non-curator gets a 404.

## Implementation log

Questions that came up during the implementation, decided on the way (question → decision), and findings. One block per implementation step.

### Step 2: frontend sources moved

- Build output before and after the move compared (ignoring source maps): identical.

### Step 3: JS tooling

- Biome 2.6.9: `linter.rules.recommended` is deprecated (Biome's default preset is already *recommended*), so `biome.json` only lists the extra rules. Added `useArrowFunction`, `noUnusedImports`, `noUnusedVariables` to the planned set (cheap, same spirit).
- `app.js`: `import 'bootstrap'` keeps Bootstrap's data API: Bootstrap's `package.json` declares no `sideEffects: false`, so Parcel does not drop it. Bundle checked: collapse data API and htmx are still in `dist/app.js`.

### Step 4: preparation

- Q: The admin form checks every URL field on each save; the workspace should check only changed ones. → `LinkCheckMixin.link_check_changed_only` (class attribute, default `False`), so the admin keeps its behaviour.
- Q: Which messages does `Issue` carry for missing attributes? → The attribute's name as `preflight()` used it ("Creators", "Title (English)"); `preflight()` joins them into the unchanged sentence. The workspace writes its own wording per attribute.
- Q: `DATACITE_SOURCE_FIELDS` also for contributors, which the workspace does not edit? → Yes (`contributors.*`): the list describes the builder, and the drift test compares the exact set.
- Q: Where do the shared fixtures live? → `rdml/conftest.py` (next to all test packages) instead of a repo-root `conftest.py`.
- Finding: the sentinel fixture relies on SQLite not enforcing `max_length` and `choices`: a two-letter `language` holds `sentinel:language:`. That makes one uniform needle per field possible (choice fields with two values could not be told apart otherwise). Fine while tests run on SQLite, as the settings do.
- Finding: `get_additional_data()` sits on `ContributionBase`, so `ContributorPerson` has it too, although it is not registered with auditlog (contributors stay out). Harmless; registering it later needs no further change.

### Step 5: `rdml/ui`

- Q: How does a section show read-only values? → No separate `readonly=()` parameter: a name in `Section.fields` that is not a form field is looked up in `readonly_values`. One list gives the order of editable and read-only values; a typo fails loudly (`KeyError`).
- Q: `EditInlineFormSet` class? → Replaced by `edit_inlineformset_factory()`: `inlineformset_factory()` sets `renderer`, `max_num` and `validate_max` as class attributes of the generated class, overriding a base class's values, so the defaults (EditForm, `extra=0`, `max_num=100`, `validate_max`, `EDIT_RENDERER`) have to go through the factory anyway.
- Q: Lookup URLs for inline forms? → Not built: no inline field uses a remote lookup (persons are a local select). `EditForm(lookup_urls=...)` covers the resource form.
- Q: What does an inline section need beyond the plan's `InlineSection(id, title, intro)`? → `fields` (row layout, as in `Section`), `row_title` (the field that titles an existing row: the person, the file name) and `add_label`.
- Q: Field help texts and labels for the workspace? → In the workspace form's `Meta.help_texts`/`Meta.labels` (Django's own place; the model texts stay for the admin). Section definitions hold only the intros.
- Q: Open items are computed from which value? → `bound_field.value()`: the stored value on GET, the submitted one when an invalid POST is shown again. The plan said `form.initial`; that would report "not set yet" for a value the page shows filled.
- Q: TOC node states? → Three, not four: `error`, `open` (warnings or open items left), `complete`. "Half filled" vs "empty" added no decision for the user; the counters carry the numbers.
- Q: Inline rows without JS? → Deviation: `extra=0`, rows are added only by the JS *Add* button (hidden without JS). Without JS existing rows can still be edited and removed. An always-visible empty extra row confused more than it helped ("must I fill this?").
- Q: How are rows removed? → The formset's DELETE checkbox, labelled *Remove*; CSS strikes the row through via `:has(:checked)`. No JS involved.
- `Marker` got an optional `icon` (Font Awesome name), so `ui` stays free of marker meanings.
- The import rule test skips `rdml/ui/tests/`: the tests use RDML models as examples.
- Finding: `{{ bound_field }}` renders only the widget (Django ≥ 5); templates use `{{ field.as_field_group }}` for label, help, errors and markers.
- Finding: new instances of RDML models have a pk before saving (`UUIDField(default=uuid4)`), so "is this row stored?" can't be `instance.pk`; the binder uses the formset's `initial_form_count()`.

### Step 6: `rdml/workspace`

- **Correction of *Field visibility***, measured with the sentinel drift test: the anonymous pages show `title_en`, `slug`, `abstract_en`, `date_start`, `date_completed`, `organizational_unit`, `publisher`, `website`, `keywords`, both resource type fields, and the creators' `person`, `person_organization`, `contribution_position`. **Not** public, contrary to the plan's table: `title_de` and `abstract_de` (commented out in `landing_page.html`) and `language`. They carry only the *DOI* marker. The slug is public (it is part of the landing page URL and shown as *ID*).
- Q: Where does `enforce_csp` live? → `rdml/core/decorators.py`, next to `restrict_to_ip_range`, not in `workspace/views.py`: the login view (accounts) uses it too, and `accounts` should not import from the workspace's views. It also drops the report-only header on these pages, which would only repeat the enforced policy.
- Q: Which queryset does a lookup search? → The form field's own queryset (`ResourceEditForm.base_fields[name].queryset`), so a lookup never offers what the form rejects. `LOOKUPS` maps a field name to its search fields only.
- Q: Where does the open state of a POST come from? → Only the hidden `open` input; the query string counts on GET. The redirect after saving also takes a hidden `anchor` input (set by the JS to the section in view), whitelisted against the section ids.
- Q: Section intros with HTML and translation? → `mark_safe(gettext_lazy(...))` stays lazy (Django's `mark_safe` is `keep_lazy`). The sentence for sections that stay off the public page is added once by `logged_in_only()`.
- Q: The positions in the creator rows read "PI (weight: 500)" (`ContributionPosition.__str__`). → `CreatorForm` labels them by name; the model stays as the admin wants it.
- Q: *My resources* completeness without binding a form per resource? → `count_recommended()` counts the stored values (many-to-many prefetched); on the edit page `bind_sections()` counts the bound values. Both agree on GET.
- The test for "no CSP header in DEBUG" patches only the `settings` the decorator reads: a request with `DEBUG=True` needs the debug toolbar's URLs, which exist only when DEBUG is set at import time.
- Finding: `CreatorPerson.__str__` (person, position with weight, resource) becomes the history's object name: "Added creator Example, Ada (PI (weight: 500)) → slug: title". Opportunity: a shorter `__str__` for the rows (affects the admin too, so not changed here).
- Finding: curators cannot add new keywords in the workspace (the admin allowed it with the *add keyword* permission); the help text says to ask the administrators. Opportunity: Tom Select's `create` option plus a small endpoint, if curators should add keywords.
- Finding: the DOI warning "Creator … has no affiliation" can't occur today: `Person.organization` is required and the builder falls back to it. Only "no affiliation with a ROR ID" shows up.
- The history lists the resource and its creator and file rows. DOI record changes (`DataCiteResource`) stay in the admin's DOI manager.

### Step 7: login, logout, links

- Consequence of the planned header (noted, not changed): users without `research.change_researchresource` (today's `rdml-editors`) no longer see *Dashboard* and *Backend* in the header. Both still work by URL for them.
- The landing page's *Edit resource* button now shows only to users who may edit the resource (curators, admins) and leads to the workspace. Before, every logged-in user saw it, pointing to the admin. `doiresolver` uses `workspace.views.editable_resources` for that, so the rule lives in one place.
- `includes/logout_link.html`: a POST form to `accounts:logout`; its inline `<style>` block moved to `_style.scss` (CSP), and its HTML-comment SPDX header went (it was rendered into every page; `REUSE.toml` covers the templates).
- Login tests use `ModelBackend` only: LDAP is the first backend and would reach for the directory.
- The admin keeps its own login page (`/admin/login/`); the header links `accounts:login`.

### Step 8: frontend

- Q: One `parcel build` with all four entries? → No, two runs (`parcel:js` with `app.js` + `edit.js`, `parcel:scss` with `app.scss` + `edit.scss`): with entries from two folders Parcel writes `dist/js/…` and `dist/scss/…` (their common root), which would break `_base.html`.
- Q: Where do the styles of *My resources*, history and login go? → Into the site bundle (`_page.scss`, ~3 kB): those pages have no edit form and so need only one stylesheet. `edit.css` (with Tom Select's theme) loads only on the edit page, through a new `extra_head` block in `_base.html`.
- Tom Select: only the base build and three plugins (`clear_button`, `remove_button`, `virtual_scroll`), imported by their `dist/esm/` paths because Parcel does not read a package's `exports` map. `edit.js` is 56 kB minified.
- `_style.scss` styled every `<header>` element (grey background, padding); scoped to the site header (`body > header`), so pages can use `<header>` for their own heads.
- `$mpg-green` is gone; `_tokens.scss` holds the palette (plus the older greys) and both bundles import it. Public pages look unchanged (checked in the browser).
- The status block's *Completeness* line is not updated live (the counters and TOC nodes are). Small; left as is.
- Manual check, done in headless Chromium driven through the DevTools protocol (`DEBUG=False`, so the CSP is enforced; a copy of the dev database): no CSP violations on the edit page, *My resources*, history and login. Working: local and remote Tom Select (remote search returns pages from the endpoint), adding a creator row, the unsaved-changes line, live open-item counters (section header and both TOCs), native validation inside a closed section (the section opens and the field gets focus: pitfall 7), the server-side error state, the TOC scrollspy, and at 375 px the sticky bar with the TOC `<dialog>` (invoker commands, no JS). Screenshots were reviewed at 1280 px and 375 px.
- Finding (existing, not changed): the public landing page throws `TypeError: Cannot read properties of null (reading 'addEventListener')` for resources without a DOI: its inline copy-DOI script expects the `#copy-doi` element. One `?.` fixes it.
- Finding (existing, not changed): `Resource.clean()` and `ContributionBase.clean()` say "The start date cannot be earlier than the end date." when the start date lies *after* the end date. The wording should read "cannot be later than".
- Opportunity: the screenshot tooling (a ~60-line Node script speaking the DevTools protocol) lived only in the scratchpad. Browser tests (e.g. Playwright) would make the JS behaviour above repeatable.
