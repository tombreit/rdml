<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Contributing

For developers: set up RDML locally, run the checks and tests, build the docs.

Installing RDML in production is in the [Operator guide](https://tombreit.github.io/rdml/operators/).

## Setup

Follow [Bare metal](https://tombreit.github.io/rdml/operators/bare-metal.html) in the Operator guide: requirements, venv with `requirements-dev.txt`, `.env` with `DEBUG=True`, JS and CSS, database, run. `requirements-dev.txt` also holds the test and lint tools.

- Call the tools of the venv directly: `.venv/bin/pytest`, `.venv/bin/python manage.py …`. Do not use `uv run`: it replaces the pip venv.
- `DEBUG=True` in `.env`: emails go to the console, the debug toolbar is on.
- The JS and CSS sources are in `rdml/ui/static_src/`. `npm run build` (or `make assets`) writes to `rdml/static/dist/`.

## Checks

Once: `pre-commit install`. Biome checks the JavaScript; its binary is pinned in `package-lock.json`, so run `npm ci` before the first commit.

```bash
.venv/bin/pre-commit run --all-files
npm run lint       # Biome only
npm run lint:fix   # fixes most findings
```

## Tests

```bash
.venv/bin/pytest
```

The tests live in `rdml/*/tests/`.

## Screenshots

The screenshots in `docs/_static/` (docs and README) come from fictional data in a throwaway test database, taken with Chromium through Playwright. `data/db.sqlite3` is not touched.

```bash
make screenshots
```

## Docs

```bash
make docs          # → build/docs/html/
```

- Sphinx with MyST Markdown and the PyData theme. Sources in `docs/`. Warnings fail the build.
- The curator and administrator pages show the address and the allowed networks of the installation. `docs/conf.py` reads them from the settings (`RDML_BASE_URL`, `RDML_EDIT_ALLOWED_IP_RANGES`).
- The image build renders them from its build arguments. GitHub Pages uses example values (`.github/workflows/docs.yml`).

### Structure

One guide per audience. **The topic decides the guide:**

| Guide | Folder | Topics |
|---|---|---|
| Curators | `docs/curators/` | editing research resources in *My resources* |
| Administrators | `docs/administrators/` | *My resources* and the backend: people, vocabularies, publishing, DOIs, notifications |
| Operators | `docs/operators/` | installation, settings, web server, LDAP, email, operations, backup, upgrade |
| Concepts | `docs/concepts/` | for everyone: interfaces, roles, DOIs, glossary |

- Operator pages use standard tooling: Django's `manage.py`, pip, Podman. depp has its own, last page (`docs/operators/depp.md`); no other page mentions it.
- Setting names (`AUTH_LDAP_*`, …) appear only in the operator guide. Other guides say what a setting does, and link there.
- One source per fact: link, do not copy.
- Instance values only on curator and administrator pages. Operator pages use `example.org`.

### Writing style

Most readers are not native English speakers.

- Simple English. Short sentences: one idea per sentence.
- Lists and tables rather than prose. Tasks as numbered steps.
- Each page starts with one line: who it is for, what it covers.
- One term for one thing. UI labels exactly as the app shows them: `{guilabel}` for buttons, `{menuselection}` for paths.
- No idioms. Explain abbreviations, or link them to the glossary.
- Every instruction says what it is for. Each guide starts with a short, welcoming introduction.
- No assumptions about the reader: not who they are, how they work, or which installation method suits them. State facts about RDML.
- Dates as YYYY-MM-DD. Times in UTC and in German local time: "03:00 UTC (04:00 CET, 05:00 CEST)".

## Requirements

```bash
make requirements     # upgrades and pins requirements.txt and requirements-dev.txt, with hashes
```

`requirements.txt` is what the container image installs.

## Container image

```bash
make image            # podman build, with the build args from [build.args] in depp/depp.toml
```

Or `podman build` with your own build args: see [Rootless Podman](https://tombreit.github.io/rdml/operators/podman.html).

## Code layout

| Path | What |
|---|---|
| `rdml/settings/` | Settings, read from the environment |
| `rdml/accounts/` | Users, login: local passwords (`passwords.py`) or LDAP (`backends.py`) |
| `rdml/research/` | Research resources, creators, data files |
| `rdml/organization/` | Organizations, units, persons, branding |
| `rdml/classification/` | Controlled vocabularies and their import commands |
| `rdml/workspace/` | *My resources*: the curators' interface |
| `rdml/ui/` | Reusable UI components of the workspace; JS and SCSS sources |
| `rdml/doimanager/` | DataCite client, DOI manager, batch updates |
| `rdml/doiresolver/` | Public listing and landing pages |
| `rdml/notifications/` | Notifications, emails, reminders, link checks |
| `rdml/core/` | Middleware (IP restriction), health check, helpers |
| `rdml/templates/` | Shared templates |
| `Containerfile`, `container/` | Container image, entrypoint, Caddyfile |
| `depp/` | Deployment with depp |
| `docs/` | These docs and the screenshot script |

A new DataCite schema version: see the docstring of `rdml/doimanager/datacite/vocabularies.py`.

## Licensing

RDML follows [REUSE](https://reuse.software/). Every new file needs an SPDX header, or an entry in `REUSE.toml`. The pre-commit hooks check this.
