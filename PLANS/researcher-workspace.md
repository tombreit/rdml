<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->
# Researcher workspace: a non-admin editing UI for curators

> | | |
> |---|---|
> | Status | IMPLEMENTED 2026-11-26 (steps 2–9). The plan above is as approved; deviations, decisions and findings are in *Summary of the implementation* at the end. |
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

## Summary of the implementation

Implemented on 2026-11-26 in the order planned, one commit per step, each reviewed before committing (against this plan, for code smells and for code out of proportion to its feature). Nothing is pushed.

| Step | Commit | Content |
|---|---|---|
| 1 | `8597f39` | this plan |
| 2 | `9e843a2` | `assets/` → `rdml/ui/static_src/` (build output identical) |
| 3 | `4ea1241` | Biome, pre-commit hook, browserslist `baseline 2025` |
| 4 | `72934b6` | `LinkCheckMixin`, `check_metadata`/`Issue`, `DATACITE_SOURCE_FIELDS` + drift test, inline audit log, admin `search_fields` fix |
| 5 | `c3e4384` | `rdml/ui`: forms, widgets, sections, lookups, templates, tests |
| 6 | `0df45ba` | `rdml/workspace`: home, edit, lookup, history; `enforce_csp`; tests incl. the `PUBLIC_FIELDS` drift test |
| 7 | `2ac61e9` | login/logout pages, header, landing page and dashboard links |
| 8 | `cfece68` | frontend: tokens, edit bundle, components, Tom Select |
| 9 | (this commit) | docs (onboarding, administration, README), final review, this summary |

Size: Python of the two apps ~1,300 lines (`ui` ~500, `workspace` ~800, of which about half are field lists, texts and section definitions), JS ~350 lines, SCSS ~900 lines, templates ~360 lines, tests and fixtures ~1,200 lines. 241 tests pass (166 on `main`).

### Corrections to this plan

- **Field visibility** (the table in *Field visibility* is wrong in three places), measured by the sentinel drift test: `title_de` and `abstract_de` are **not** on the public landing page (commented out in `landing_page.html`), and neither is `language`. They carry only the *DOI* marker. Publicly shown are: `title_en`, `slug` (as *ID*, and part of the URL), `abstract_en`, `date_start`, `date_completed`, `organizational_unit`, `publisher`, `website`, `keywords`, both resource type fields, and the creators' `person`, `person_organization`, `contribution_position`.

### Questions decided during the implementation

Question → decision (step).

1. Biome's `recommended` key is deprecated → `biome.json` lists only the extra rules; added `useArrowFunction`, `noUnusedImports`, `noUnusedVariables` (3).
2. The admin checks every URL on each save, the workspace only changed ones → `LinkCheckMixin.link_check_changed_only` (default `False`), the admin keeps its behaviour (4).
3. What does an `Issue` for a missing attribute say? → The attribute's name as `preflight()` used it; `preflight()` builds the same sentence as before. The workspace words its own notices (4).
4. `DATACITE_SOURCE_FIELDS` also for contributors, which the workspace does not edit? → Yes: the list describes the builder; the drift test compares the exact set (4).
5. Where do shared fixtures live? → `rdml/conftest.py` (not the repo root) (4).
6. Read-only values in a section? → No `readonly=()` parameter: names in `Section.fields` that are not form fields come from `readonly_values`; one list gives the order (5).
7. `EditInlineFormSet` class? → `edit_inlineformset_factory()` instead: the factory overrides a base class's `renderer`/`max_num`/`validate_max`, so the defaults must go through it anyway (5).
8. Lookup URLs for inline forms? → Not built: no inline field uses a remote lookup (5).
9. `InlineSection` needs more than `(id, title, intro)` → `fields` (row layout), `row_title`, `add_label` (5).
10. Field labels and help texts? → The workspace form's `Meta.labels`/`help_texts` (Django's own place; model texts stay for the admin). Section definitions hold the intros (5, 6).
11. Open items from which value? → `bound_field.value()`, not `form.initial`: after an invalid POST the page shows the submitted value, and the open item must agree with it (5).
12. TOC node states? → Three: `error`, `open` (warnings or open items), `complete` (5).
13. Inline rows without JS? → `extra=0`; *Add* needs JS (the button is hidden without it); editing and removing work without JS. An always-present empty row confused more than it helped (5).
14. Removing rows? → The DELETE checkbox labelled *Remove*, struck through by CSS `:has(:checked)`; no JS (5).
15. `Marker` icon? → Optional `icon` (Font Awesome name), so `ui` knows no meanings (5).
16. Where does `enforce_csp` live? → `rdml/core/decorators.py`, next to `restrict_to_ip_range`, since the login view uses it too. It also drops the report-only header on those pages (6).
17. Which queryset does a lookup search? → The form field's own queryset; `LOOKUPS` maps a field to its search fields only (6).
18. Open state and anchor of a POST? → The hidden inputs `open` and `anchor` (the JS keeps the anchor at the section in view); both whitelisted (6).
19. Translated HTML intros? → `mark_safe(gettext_lazy(…))` stays lazy; `logged_in_only()` adds the sentence for sections that stay off the public page (6).
20. Positions read "PI (weight: 500)" in the creator rows → `CreatorForm` labels them by name; the model is unchanged (6).
21. Completeness on *My resources* without binding a form per resource? → `count_recommended()` on stored values with prefetching; agrees with the edit page on GET (6).
22. Testing "no CSP header in DEBUG" → patches only the settings the decorator reads; a request with `DEBUG=True` needs the debug toolbar's URLs (6).
23. Landing page *Edit resource* button → shown only to those who may edit (curators, admins), via `workspace.views.editable_resources`; before, every logged-in user saw it, pointing to the admin (7).
24. Logout include's inline `<style>` → moved to `_style.scss` (CSP) (7).
25. One `parcel build` with four entries? → Two runs (js, scss): entries from two folders end up in `dist/js/` and `dist/scss/` (8).
26. Styles of *My resources*, history, login? → In the site bundle (`_page.scss`, ~3 kB); `edit.css` only on the edit page, via a new `extra_head` block in `_base.html` (8).
27. Tom Select bundle size → base build plus three plugins, imported by `dist/esm/` paths (Parcel ignores package `exports`); `edit.js` 56 kB (8).
28. The global `header {…}` rule in `_style.scss` styled every `<header>` → scoped to `body > header` (8).
29. **`datacite_contributor_type` in the creator rows** (the plan listed it) → left out of the workspace: DataCite creators have no type, so the field is neither public nor sent to DataCite (drift test), and `tmp/TODO.md` already plans to drop it. It stays in the admin; new rows get the model default (9).
30. `tmp/TODO.md` → the workspace item is removed, but the file is excluded from git (`.git/info/exclude`), so the change is local only (9).

### Findings: problems in existing code

1. **Landing page JS error** for resources without a DOI: `TypeError: Cannot read properties of null (reading 'addEventListener')` from its inline copy-DOI script (expects `#copy-doi`). **Fixed afterwards** (own commit): `?.`; checked in the browser with and without a DOI.
2. **Reversed date message**: `Resource.clean()` and `ContributionBase.clean()` said "The start date cannot be earlier than the end date." when the start lies *after* the end. **Fixed afterwards** (own commit): "cannot be later than", plus the comments above both checks; a workspace test asserts the message.
3. `CreatorPerson.__str__` (person, position with sort weight, resource) becomes the history's object name: "Added creator Example, Ada (PI (weight: 500)) → slug: title". A shorter `__str__` would also tidy the admin.
4. The DOI warning "Creator … has no affiliation" cannot occur: `Person.organization` is required and the builder falls back to it; only "… with a ROR ID" appears.
5. The public landing page shows creators' email addresses (known from the plan; the Creators intro now says so).
6. Fixed on the way (own commit in step 4): `ContributionPositionAdmin.search_fields` named a missing field, so the position autocomplete in the admin returned a 500.

### Opportunities

1. **Keywords**: curators can't add new ones in the workspace (the admin allowed it with *add keyword*). Tom Select's `create` option and a small endpoint would allow it, if wanted.
2. **Browser tests**: the manual checks below ran in headless Chromium through a ~60-line DevTools-protocol script kept only in the scratchpad. Playwright tests would make the JS behaviour repeatable in CI.
3. **Site-wide CSP**: the new pages enforce `CSP_DIRECTIVES` without violations. Moving the landing page's inline script into the bundle and removing its `style=` attributes would let the whole site switch `SECURE_CSP_REPORT_ONLY` to `SECURE_CSP`, and `enforce_csp` could go.
4. **Live completeness**: the status block's *Completeness* line updates on save only; the counters and TOC nodes update live.
5. **A second module** (e.g. contributors or related resources) is the moment to check whether a viewset abstraction pays off (see *Context*).
6. `ContributorPerson` already has `get_additional_data()` (inherited); registering it with auditlog would need no further change.

### Verification done

- `pytest`: 241 passed; existing tests unchanged. New: `rdml/ui/tests/test_ui.py` (17), `rdml/workspace/tests/` (47: access matrix, URLs, CSP, save round trip with audit log, tampering, pitfalls 1 and 4, `?open=`/anchor whitelisting, notices, section coverage of every field, markers, lookups, home, links, field-visibility drift), `rdml/accounts/tests/test_login_logout.py` (8), `test_metadata.py` (+3 incl. the DataCite drift test).
- `pre-commit run --all-files` (reuse, ruff, ruff-format, django-upgrade, biome), `./manage.py check`, `makemigrations --check` (no migrations), `npm run build`, `make docs`.
- Manual, in headless Chromium with `DEBUG=False` (CSP enforced) on a copy of the dev database, logged in as a curator: no CSP violations on edit page, *My resources*, history, login. Checked: Tom Select local and remote lookups, adding a creator row, the unsaved-changes line, live open-item counters (section header and both TOCs), native validation inside a closed section (pitfall 7: the section opens, the field gets focus), server-side errors, scrollspy, *My resources* filter, and at 375 px the sticky bar with the TOC `<dialog>` (invoker commands). Screenshots reviewed at 1280 px and 375 px. The public landing page looks unchanged.

### Follow-up changes after review (2026-11-26)

Requested after the first review of the running pages:

1. *Completeness* in the sidebar is a thin progress bar (native `<progress>`, `ui/progress.html`) with "N of N recommended fields"; it updates live while typing (`counters.js`), as does the count in the small-screen bar.
2. *Visibility: Public* in the sidebar links to the public landing page; the *View public page* button under the title is gone.
3. *History of changes* moved from under the title into the sidebar's *Status* block.
4. *Expand all* / *Collapse all* are two small icon buttons (Bootstrap `btn-group btn-group-sm`, native `title` tooltips, `aria-label`) at the top right of the sections (`ui/sections_actions.html`), in the bar above the sheet; on small screens that bar also holds *Sections* and the status, and sticks to the top.
5. *Save changes* is disabled until something changes (`dirty.js`). Without JS it stays enabled; an invalid form shown again (`data-unsaved`) starts enabled, says "Not saved yet" and warns before leaving.
6. The breadcrumb above the title is gone (edit and history page); the history page links its resource in the lead sentence instead.
7. *Backend* in the header shows only for `is_staff` users (*Dashboard* still needs the change permission). Note: curators get staff status from LDAP, so most logged-in users see it.
8. The logged-in user appears in the header as a Bootstrap dropdown: name (or email), the menu shows "Signed in as <email>" and *Log out* (POST form). The header items are now proper `<li class="nav-item">` elements.

Second round:

9. Inline rows collapse (`<details>` per row). Stored rows start collapsed, new rows and rows with errors open (with an error badge). The header shows the row's required field (`InlineSection.row_title`: the person, the file name), live while it is filled in (`inlines.js`); rows without a value show `new_row_title` ("New creator", "New data file"). *Remove* stays visible in the header's corner, outside the `<summary>` (controls inside a summary toggle it).
10. Dates are `YYYY-MM-DD` everywhere in the workspace: inputs are text inputs with `placeholder`/`pattern` YYYY-MM-DD (a native `<input type="date">` always shows the browser's locale format, e.g. 01/01/2023, so it can't do this; the trade-off is the lost date picker), and *Last saved*, *Last updated*, the history's times and date changes (auditlog's display gave "Jan. 1, 2023") use the same format.
11. The *DOI* marker shows the project's DOI logo (`img/doi-logo.svg`): `Marker` got an optional `image` (static path) next to `icon`.
12. **Pitfall 7, corrected**: the open animation of sections transitioned `content-visibility`; while that runs, fields of a just opened section are not focusable, so for a section closed since page load the browser logged "An invalid form control … is not focusable" and showed nothing. The earlier check passed only because that section had just been closed and was still mid-transition. Now only the opacity fades in; checked for a field in a closed section, a collapsed row, and a collapsed row in a closed section.

Third round: Bootstrap 5 form rendering, reviewed:

13. **Tom Select selects had no border**: Tom Select's Bootstrap 5 theme keeps the border on the wrapper (`.ts-wrapper.form-select`, the select's classes) and removes it from the inner `.ts-control`; an override of mine (`border: 0` on the wrapper) then removed both. Override gone.
14. The theme is now compiled from Tom Select's **SCSS** with our Bootstrap settings instead of using its prebuilt CSS, which hard-coded Bootstrap's default blue for focus rings and active chips. A new `_bootstrap_config.scss` (functions, tokens, `$primary`, variables, maps, mixins; no CSS output) is shared by `app.scss` and `edit.scss`; `app.css` is byte-identical to before. The wrapper's border follows the focus and invalid states (the theme puts the ring on the inner control).
15. **Empty option**: with `allowEmptyOption: true`, "- Select an option -" was a choice in the dropdown and the clear button (×) selected it as an item, so a cleared field looked like it had a value. Now Tom Select's default: the empty option is the placeholder, clearing shows the placeholder and posts `""` (checked).
16. The edit form has `autocomplete="off"`: browsers (Firefox) restore form values on reload, which showed stale values next to a disabled *Save changes* and confused Tom Select.
17. Field errors use Bootstrap's `.invalid-feedback` (with the `<id>_error` id that Django puts into the widget's `aria-describedby`), read-only values `.form-control-plaintext` (aligned with the inputs next to them). Remaining Django error lists (non-field errors of a form or row) are styled in Bootstrap's invalid colour. Already Bootstrap before: `.form-label`, `.form-text`, `.form-control`, `.form-select`, `.form-check(-input)`, `.is-invalid`.
18. Checked in the browser: single and multi Tom Selects with borders like the native selects, the green focus ring, and a server-side error on a Tom Select (red border, invalid icon, row opened with its error badge).

19. Login page: no *Log in* link in the header there; it names the site, not the project: "Log in" with "Research Metadata Management at <host>" (`request.get_host`, the host the visitor reached, e.g. rd.csl.mpg.de; the Sites framework's domain is for DOI URLs and may be a placeholder in development). Then, as decided: user-facing texts say "Research Data Management" instead of "RDML" (workspace pages, login page, user docs, the docs' title; in `administration.md` the people, not the software: "the RDML pod" stays). Code identifiers (`RDML_BASE_URL`, `rdml-editors`) are unchanged.
20. Log in and out: the login column is centred. *Log out* (header menu, landing page) is a link to a confirmation page now, not a POST form: "Are you sure you want to log out?" with *Yes, I’m sure* (the POST) and *No, take me back*. After logging out, "Logged out" with *Log in again*. Questions decided:
    - The admin has no logout confirmation (its *Log out* posts directly). So the wording comes from the admin's confirmation pages (*Yes, I’m sure*, *No, take me back*) and its stock `registration/logged_out.html` ("Thanks for spending some quality time with the web site today."); Django's catalogs translate these strings once a locale is active (all but the question itself).
    - *No, take me back*: the admin uses `history.back()` (JS). Here it is the Referer, if it is a page of this site, else *My resources*: no JS, no `?next=` on every header link, and the edit page's current `?open=` comes along (the JS keeps it in the URL). Checked in the browser.
    - `LOGOUT_REDIRECT_URL = "/"` stays, for the admin's own logout; the new view always shows "Logged out". A GET while logged out shows "Logged out" too (e.g. *Back* after logging out).
21. One page shell for all pages: grey header band (`$mpg-bg-gray`), white content, green footer, as on the public pages. The workspace's greenish-grey desk (`desk` in *Visual design*) is gone: header and desk had nearly the same tone, so header and content merged (worst on the login page). The sheet, list and history panels keep their hairline border, so they still read as panels on white; the body text colour is `$ink` site-wide (`$body-color`). The content is a `<main>` that grows, so the footer sits at the bottom of the window on short pages too.
22. The dashboard (`rdml.dashboard`, two tiles of numbers) is dropped. Its numbers are a side column on *My resources* for users with *change research resource*: *Backend* (resources, with DOI, without DOI) and *Public pages* (public, not public), each number a link to its list (the admin list with its own filter parameters, the public list). Researchers' *My resources* is unchanged; the old tile's *yours* is the page's lead. `/dashboard/` redirects to *My resources*; the header's *Dashboard* item is gone. The side column styles (`.ui-aside__block`, `.ui-status`) moved to the site bundle, so both the edit page and *My resources* use them.
23. Public landing page on narrow screens: it was 656 px wide at a 375 px viewport (nothing wrapped). Now it fits at every width (checked at 375, 768 and 1280 px, logged in and out). Publisher › unit is a wrapping list with the separator in CSS, and a long name wraps inside its box. People are a grid (one per row on phones, side by side when there is room) with name, position, organization and the identifier links in their own row. The logged-in tables put the label above its value below md. Labels are wider at md (`col-md-3`), long values wrap (`overflow-wrap: anywhere`), and the nested `container-fluid` is gone. The page's CSS moved from the inline `extra_css` and `style=""` attributes to `_landing.scss`. Fixed on the way: a second `h1`, a `div` inside `tbody`, a missing `</tr>`, an unclosed `div`, `rounded""`.
24. *Basics*: *Publisher* before *Organizational unit*, both full width (the names are long). The sidebar legend is a list, one marker per line with its meaning, instead of a sentence where the markers touched the text.

### For you to check

- The texts: section intros (`rdml/workspace/resources.py`), labels and help texts (`rdml/workspace/forms.py`), docs (`docs/onboarding.md`, `docs/administration.md`).
- The look in a real browser, especially Safari (not available here); the design follows *Visual design*.
- Decision 29 (contributor type left out of the workspace) and decision 13 (adding rows needs JS).
- `npm ci` before the next commit, so the Biome hook finds its binary.
