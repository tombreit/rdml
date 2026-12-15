<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# RDML – Research Data Management Light

[![Documentation](https://img.shields.io/badge/docs-tombreit.github.io%2Frdml-006c66)](https://tombreit.github.io/rdml/)
[![License: EUPL-1.2](https://img.shields.io/badge/license-EUPL--1.2-blue)](LICENSE)

A web application for the metadata of research projects. Researchers maintain their records. Administrators publish them and register DOIs with DataCite. Every DOI gets a public landing page.

**Documentation: <https://tombreit.github.io/rdml/>**

## What it does

- **My resources** for researchers (curators): edit the records of their projects, without administrator rights. Open items, reminders, history of changes.
- **Backend** for administrators: people, permissions, vocabularies, publishing.
- **DOIs** through the DataCite REST API, in [DataCite Metadata Schema 4.7](https://datacite-metadata-schema.readthedocs.io/en/4.7/): register, change the state, update the metadata, batch updates.
- **Landing pages**: a public page for every published research resource. Its DOI points there.
- **Notifications** by email and in the app: new curators, DOI registered, reminders, unreachable links, embargo ending.
- **Login** with local accounts, or against LDAP / Active Directory. Editing works only from allowed networks.
- **Branding**: name, logos and contact address of the institution.

## Screenshots

Made from fictional data by `make screenshots`.

<details>
<summary>Public landing page</summary>

<img src="./docs/_static/rdml-public-detail.png" alt="Public landing page of a research resource" width="600" />
</details>

<details>
<summary>My resources</summary>

<img src="./docs/_static/rdml-workspace-home.png" alt="My resources of an administrator" width="600" />
</details>

<details>
<summary>Edit a research resource</summary>

<img src="./docs/_static/rdml-workspace-edit.png" alt="Edit page of a research resource" width="600" />
</details>

<details>
<summary>DOI manager</summary>

<img src="./docs/_static/rdml-backend-doi.png" alt="DOI manager in the backend" width="600" />
</details>

## How it fits together

```mermaid
flowchart LR
    browser([Browser]) --> proxy["Reverse proxy, Apache (TLS)"]
    proxy --> caddy["Caddy: /media/"]
    caddy --> app["Django + gunicorn<br/>frontend · My resources · backend · docs"]
    app --- db[("SQLite<br/>data + task queue")]
    worker["Huey worker<br/>emails · batch runs · scheduled jobs"] --- db
    app -.-> ldap[("LDAP / AD<br/>optional")]
    app --> datacite["DataCite REST API"]
    worker --> datacite
    worker --> smtp["SMTP"]
```

- **Stack:** Python, Django, SQLite, Huey, django-auth-ldap, Bootstrap, Parcel, Sphinx.
- **Installation:** a standard Django project. The [Operator guide](https://tombreit.github.io/rdml/operators/) describes three methods: bare metal (venv and pip), rootless Podman, and [depp](https://github.com/tombreit/depp).
- **Code:** one Django app per area in `rdml/`, see [CONTRIBUTING.md](CONTRIBUTING.md#code-layout).

## Documentation

| Guide | For |
|---|---|
| [Curators](https://tombreit.github.io/rdml/curators/) | researchers who maintain the records of their projects |
| [Administrators](https://tombreit.github.io/rdml/administrators/) | people, vocabularies, publishing and DOIs, in the browser |
| [Operators](https://tombreit.github.io/rdml/operators/) | install, configure, run, back up |
| [Concepts](https://tombreit.github.io/rdml/concepts/) | how RDML works, DOIs, glossary |

Each installation also serves the docs at `/docs/`, with its own address and networks.

## Development

```bash
git clone https://github.com/tombreit/rdml.git && cd rdml
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp env.template .env        # DEBUG=True and more: see the Operator guide, Bare metal
.venv/bin/python manage.py migrate
npm ci && npm run build
.venv/bin/python manage.py runserver
```

Tests, checks, docs and screenshots: [CONTRIBUTING.md](CONTRIBUTING.md).

## Roadmap

Planned features and ideas: [GitHub issues](https://github.com/tombreit/rdml/issues).

## License and credits

- [EUPL-1.2](LICENSE). Every file has its license in an SPDX header or in `REUSE.toml` ([REUSE](https://reuse.software/)).
- Built with [Django](https://www.djangoproject.com/), [SQLite](https://www.sqlite.org/) and [Bootstrap](https://getbootstrap.com/).
- The DataCite REST client code (BSD) comes from [inveniosoftware/datacite](https://github.com/inveniosoftware/datacite).
- And many other open source components: see `requirements.txt` and `package-lock.json`.
