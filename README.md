<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# rdml

- Web based research metadata managment tool & DOI manager & DOI landing pages generator
- Project slug/internal identifier for this project: **`rdml`** (**R**esearch**D**ata**M**anagement**L**ight)

## Goals & Features

- **Manage research projects**
   1. Collect metadata for projects
   1. Assign valid, unique and "speaking" identifiers to projects
   1. Provide web based admin interface for research meta data
   1. *My resources* (`/workspace/`): a dedicated interface for researchers (curators) to maintain the data of their projects, without admin permissions. Built from reusable UI components (`rdml/ui`).
   1. Provide workflow for research data managers to verify/validate/publish dirty data from researchers
- **Manage research-related metadata** (Django admin interface)
    - Persons
    - Organizational units
    - Controlled vocabularies
    - ...
- **Provide interface to register and update DOIs and metadata**
    - Builtin web based interface to register and update DOI (via Datacite API)
    - Manage DOIs for projects
        - Register DOI and set metadata for resources without a DOI
        - Update DOI metadata for existing DOI resources
    - Manage DOIs for other "DOI eligible" data (datasets etc.)
    - Logs DataCite operations
- **Provide public landing page for a DOI**
   1. Ensure DOIs resolve to a persistent landing page
   1. Landing page must provide metadata, not the project/data itself
   1. Resolve DOIs to tombstone landing page if project gets cancelled
- (Institutional) Branding (eg. Institut name, logo files) configurable
- Project language: English
- **[upcoming]**
    - Tombstone pages
    - Mobile friendlier public views
    - Citation snippet (Bibtex)
    - Basic reporting facilities (MS Excel or CSV export)
    - Scheduled verification that current DOIs resolve to current project IDs
    - Versioning

- Stakeholders:
   1. Data managers (Backend, authorized)
   1. Data editors (Backend, authorized)
   1. Users (Frontend, anonymous)
   1. DOI registration agency (<https://datacite.org/>)

## User stories

- **New project**

  Researcher is to start a new project, opens RDML and add a new project with appropriate metadata.

- **Assign DOI to a project**

  A DOI could be assigned to a project. The DOI links to the project ID. Researcher triggers DOI registration/update process. From now on, the DOI resolves to a automatically generated landing page for this project metadata.

- **Orphaned projects/identifiers**

  *A project with an attached DOI will be discontinued:* The project metadata landing page should be unpublished and instead a placeholder page (*tombstone page*) should be accessible for the given DOI. These projects must be marked in some way by a researcher.

## Screenshots

Generated from fictional data by `make screenshots` (see [Development](#development)).

<details>
<summary>
Public resource listing
</summary>

<img src="./docs/_static/rdml-public-listing.png" alt="Public resource listing" width="300" />
</details>

<details>
<summary>
Public resource landing page
</summary>

<img src="./docs/_static/rdml-public-detail.png" alt="Public resource landing page" width="300" />
</details>

<details>
<summary>
Backend DOI manager
</summary>

<img src="./docs/_static/rdml-backend-doi.png" alt="Backend: DOI" width="300" />
</details>

<details>
<summary>
My resources (administrator)
</summary>

<img src="./docs/_static/rdml-workspace-home.png" alt="My resources of an administrator" width="300" />
</details>

<details>
<summary>
Edit a research resource
</summary>

<img src="./docs/_static/rdml-workspace-edit.png" alt="Edit page of a research resource" width="300" />
</details>

<details>
<summary>
Open items and warnings
</summary>

<img src="./docs/_static/rdml-workspace-open-items.png" alt="Edit page: open items and warnings" width="300" />
</details>

<details>
<summary>
History of changes
</summary>

<img src="./docs/_static/rdml-workspace-history.png" alt="History of changes of a research resource" width="300" />
</details>

## DOIs

### Goals

**F** INDABLE  
**A** CCESSIBLE  
**I** NTERPOPERABLE  
**R** EUSABLE

- A once registered DOI should resolve to a landing page, even when the project/metadata is not available any more.
- One resource can have 0 to n related resources (datasets etc)
- A resource can have 0 or one related DOI objects
- A DOI object must have a DOI number
- A DOI object can have zero or one related resource
- A DOI object could not be deleted
- A DOI object without a related resource should resolve to a tombstone webpage

### DOI transitions

```mermaid
stateDiagram-v2
    Unset --> Draft
    Draft --> Registered
    Draft --> Findable
    Registered --> Findable
```

Every transition sends the current metadata along. In the draft, registered and findable states the metadata can be updated without changing the state: one DOI on its DOI manager page, all DOIs with a [DataCite batch update](docs/administration.md#datacite-batch-update).

### DataCite

RDML sends metadata following the [DataCite Metadata Schema 4.7](https://datacite-metadata-schema.readthedocs.io/en/4.7/) via the DataCite REST API (`rdml/doimanager/metadata.py`):

| ID | Property | Obligation | RDML source |
|---|---|---|---|
| 1 | Identifier | M | DOI, suffix assigned by DataCite |
| 2 | Creator | M | Creators: name, ORCID, PuRe CoNE ID, GND ID; affiliation with ROR ID |
| 3 | Title | M | Title (EN); Title (DE) as `TranslatedTitle` |
| 4 | Publisher | M | Publisher organization, with ROR ID |
| 5 | PublicationYear | M | Year the DOI became registered/findable (embargo end if later); fixed afterwards |
| 7 | Contributor | R | Contributors with their contributor type and affiliation |
| 9 | Language | O | Language |
| 10 | ResourceType | M | DataCite ResourceType / ResourceTypeGeneral |
| 17 | Description | R | Abstract (EN, DE) as `Abstract` |

The controlled vocabularies live in `rdml/doimanager/datacite/vocabularies.py`; its docstring describes the upgrade to a new schema version.

## Project IDs

Implement/Think of a meaningful, speaking scheme to name projects and/or research resources and keep it as an persistent identifier/slug. Like a set of blocks you stick together; eg.:

```sh
org: myorg
department: crim
suffix: covid19
->
project_id: myorg-crim-covid19
```

## Setup

- A [DataCite](https://datacite.org/) account is required to use the built-in functionality for registering and updating DOIs.
- RDML runs on Debian GNU/Linux 13 (the container image and the production host).
- Production runs in a container, deployed with depp, see [Deployment (depp)](#deployment-depp).
- The following steps describe a development setup.

### Installation

Prepare project:

```bash
git clone git@github.com:tombreit/rdml.git
cd rdml
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
./manage.py migrate
./manage.py createsuperuser
```

Generate static assets (sources in `rdml/ui/static_src/`, output in `rdml/static/dist/`):

```bash
npm ci
npm run build
# or
make assets
```

Checks before each commit (`pre-commit install` once). The JavaScript is checked by Biome, the binary pinned in `package-lock.json`, so run `npm ci` before the first commit:

```bash
pre-commit run --all-files
npm run lint       # Biome only
npm run lint:fix   # fixes most findings
```

### Operation

Run RDML:

```bash
./manage.py runserver
```

Run the task consumer (DataCite batch updates; in production the pod's `worker` container), see [docs/administration.md](docs/administration.md#task-consumer):

```bash
./manage.py run_huey
```

### Configuration

- Deployment specific configuration
    - Copy `env.template` to `.env` and set your environment variables
    - Set the LDAP groups you'd like to use in RDML in your `.env` file: `AUTH_LDAP_MIRROR_GROUPS_LIST`
    - `AUTH_LDAP_GROUP_STAFF` and `AUTH_LDAP_GROUP_SUPERUSERS` are required: the administrators. They are created at their first login.
- Authentification
    - RDML authenticates users against the local Django user database and a configured LDAP instance (see `env.template`)
    - Curators need no LDAP group: administrators add them by institute email address in *My resources* (looked up in LDAP), then they can log in. Other LDAP users cannot log in (`rdml/accounts/backends.py`).
- Runtime specific configuration (Login with your created superuser account)
    - Site: *Home > Sites*
        - Set a Django sites instance that fits your environment
    - Branding: *Home > Organization > Branding*
        - Set the organization name, logo etc., and the data steward's email (shown in the footer). Without logo files, header and footer show the default logo (`rdml/static/img/rdml-logo.svg`).
    - Permissions: *Home > Accounts > Groups*
        - See [docs/administration.md](docs/administration.md): access layers, roles, group permissions, onboarding of users

### Deployment (depp)

RDML runs as a rootless Podman pod, deployed with [depp](https://github.com/tombreit/depp) to the
host in `depp/depp.toml`. Apache on that host terminates TLS and proxies to the pod on a loopback
port; see [Reverse proxy](#reverse-proxy) for the whole chain. depp builds the image locally, on the
machine you deploy from, and needs the version pinned below: config dir `depp/`, `[build.args]`, and
the pod's own network address, so it reaches other sites on the same host.

`depp/` is depp's config dir: run depp from the project root, it reads `./depp/depp.toml` and the
files next to it.

| File | What |
|---|---|
| `Containerfile` | Three stages: Node builds JS, CSS and fonts (Parcel); Debian 13 builds the venv (python-ldap is compiled) from `requirements.txt`; a slim runtime image. Static files and the docs are built into it; depp's `VERSION`/`COMMIT` build args come last, so the layers before them stay cached |
| `container/entrypoint.sh` | `serve`: migrate, then gunicorn. `worker`: the Huey task consumer, waits for the migrations. Anything else runs as a command |
| `depp/kube.yaml` | The pod: `caddy` (serves `/media/`, proxies the rest to gunicorn), `app`, `worker`; volume `rdml-data` (`/app/data`: SQLite, Huey queue, media); the host's CA bundle for LDAPS |
| `depp/depp.toml` | Build context (`project_root = ".."`), host, loopback port, account `rdml`, health check on `/healthz/`; `[build.args]`: the values rendered into the docs |
| `depp/env.template` | All production settings; copy to `depp/.env` (gitignored, `chmod 600`) and fill in |

```bash
# depp after 26.9.12; replace the commit with the next release tag once there is one.
# Python 3.12 to 3.14: depp does not install on 3.15
python3 -m venv ~/.venvs/depp && ~/.venvs/depp/bin/python -m pip install "git+https://github.com/tombreit/depp.git@9442cb5c7506d78892c9cf3a31ba1d5d44f30e55"
cp depp/env.template depp/.env && chmod 600 depp/.env   # then fill in
depp provision          # once per host, needs sudo there: podman, account, Apache vhost, certificate
depp doctor             # checks without changing anything
depp deploy             # needs a clean, committed tree: builds, transfers, restarts, waits for /healthz/
```

- **Migrations** run when the pod starts (container `app`, before gunicorn); the worker waits for them.
- **Releases**: depp keeps the last five. `depp rollback` puts back the previous one (`--to VERSION` an
  older one), and a deploy that never answers on `/healthz/` is rolled back by itself. The volume is
  not rolled back: migrations the new release applied stay, so roll back the schema first (or
  `depp restore` a backup) when the older code cannot use it.
- **Docs** (`/docs/`) are built into the image. They show `RDML_BASE_URL` and
  `RDML_EDIT_ALLOWED_IP_RANGES`, which depp passes as build args from `[build.args]` in
  `depp/depp.toml` (not secret: they stay in the image's history). The allowed IP ranges are
  enforced from `depp/.env` at runtime: change both together.
- **Task consumer**: the container `worker`, see [docs/administration.md](docs/administration.md#task-consumer).
- Build the image locally, with the same build args: `make image`.

#### Operating the deployment (depp)

Run everything from the project root on the machine you deploy from; depp reads
`./depp/depp.toml`. `depp exec` runs a command in the `app` container, `depp exec --host`
on the host as the deploy account `rdml`, which owns the pod. Put `--` before the command.

Deploy:

```bash
depp doctor                                              # checks project, SSH and host, changes nothing
depp deploy                                              # every release; needs a clean, committed tree
depp rollback                                            # the release before the current one
depp restart                                             # restart the pod, wait for /healthz/
```

Status:

```bash
depp status                                              # systemd unit, containers, releases, deploy history
curl -fsS https://rdml.apps.csl.mpg.de/healthz/          # 200 when Django and the database answer
```

Logs:

```bash
depp logs -n 200                                         # app: migrate, gunicorn, Django
depp logs -n 200 --container worker                      # Huey
depp logs -n 200 --container caddy                       # Caddy: /media/, errors reaching gunicorn
depp logs -f                                             # follow the app (Ctrl-C ends)
depp exec --host -- podman pod logs -f --tail 100 rdml   # all containers, follow
depp exec --host -- journalctl --user -u rdml -n 100     # starts and stops of the pod
```

Management commands run in the `app` container. depp allocates a TTY when your terminal has
one, so prompts work:

```bash
depp exec -- python3 manage.py createsuperuser           # asks for username, email, password
depp exec -- python3 manage.py migrate --check           # exit 0: the schema is current
depp exec -- python3 manage.py shell
depp exec                                                # interactive shell in the container
```

Backups of the volume `rdml-data` (database, Huey queue, media):

```bash
depp backup                                              # → depp/backups/<fqdn>/<timestamp>/
depp restore depp/backups/rdml.apps.csl.mpg.de/<timestamp>/
```

`depp restore` backs up the volume first, stops the pod, copies the files in, starts the pod
again and waits until it answers on `/healthz/`. It adds and replaces files but never deletes any;
`depp reset` empties the volume first.

**A deploy fails at the health check with 502**: Caddy runs, gunicorn does not, because `app`
does not start. depp then puts the previous release back, and the failed containers and their logs
go with it. `depp deploy --no-rollback` keeps the failed release running: `depp logs` tells why,
then `depp rollback`. A variable missing from `depp/.env` reads `ImproperlyConfigured: Set the …
environment variable`: compare with `depp/env.template`, fix `depp/.env`, and `depp deploy` again.
The worker then only logs "waiting for migrations", because it waits for `app`.

#### Moving from the former mod_wsgi installation

A one-time import of the database and the media, after the first `depp deploy`. `<old-data-dir>` is the
`data/` directory of the old installation.

```bash
OLD=u-prx-rd_csl_mpg_de@rd.apps.csl.mpg.de
mkdir -p depp/import/rdml-data
# A consistent copy of the database, also while the old app is running
ssh $OLD "python3 -c 'import sqlite3,sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' <old-data-dir>/db.sqlite3 /tmp/rdml-import.sqlite3"
rsync -a $OLD:/tmp/rdml-import.sqlite3 depp/import/rdml-data/db.sqlite3
rsync -a $OLD:<old-data-dir>/media depp/import/rdml-data/
depp restore depp/import
```

`depp restore` backs up the volume first, stops the pod, copies `depp/import/rdml-data/` into the
volume `rdml-data` and starts the pod again; `serve` then migrates the imported database to the
current schema. The copy is additive: running the import again replaces `db.sqlite3` and adds new
media. Then check `depp exec -- python3 manage.py migrate --check`, an LDAP login, the branding logo,
*Backend › Sites*, the DataCite configuration and `/docs/`.

Cutover: stop changes on the old installation, repeat the import (do not start batch runs on the
new one before: the import replaces its database), point the reverse proxy to the depp host,
disable the old vhost, `git remote remove production`. Then:

- `curl -fsS https://rd.csl.mpg.de/healthz/` answers 200 (the old installation has no `/healthz/`).
- Redo what was changed only in the new database before the final import, it is gone now: the
  permission `run_datacite_batch` for `rdml-admins` (the old database has no such permission),
  local superusers made with `createsuperuser`, data fixes.
- *Backend › Sites* is `rd.csl.mpg.de`: the landing page URLs of all DOIs are built from it.

### Reverse proxy

In production a public reverse proxy forwards to the depp host, HTTPS on both legs; the pod itself
speaks plain HTTP on the host's loopback:

```
client --https--> rd.example.org        (reverse proxy)
       --https--> app.example.org       (depp host: Apache, TLS via mod_md)
       --http---> 127.0.0.1:<loopback_port> → pod: Caddy :80 (/media/) → gunicorn (RDML)
```

The depp host's Apache always *sets* `X-Forwarded-Proto: https` and Caddy passes it on, so Django
trusts that header (`SECURE_PROXY_SSL_HEADER`) for the scheme of the client's connection.

The one header that does need care is `X-Forwarded-For`: it carries the real
client IP, which `RDML_EDIT_ALLOWED_IP_RANGES` checks for the backend, the login,
the workspace and the DOI manager.
RDML takes its *first* entry. `mod_proxy` *appends* to a client-supplied value,
so the public reverse proxy must discard it first — otherwise a client can
prepend an allowed IP and bypass the restriction. Behind it, the depp host's
Apache and Caddy only append (Caddy because it trusts private addresses,
`depp/kube.yaml`), so the first entry stays the one the reverse proxy set.
A client that talks to the depp host directly, bypassing the reverse proxy,
can still choose that first entry, just as it could with the old mod_wsgi server.

Reverse proxy vhost (requires `mod_proxy`, `mod_proxy_http`, `mod_headers`,
`mod_ssl`):

```apache
<VirtualHost *:80>
    ServerName rd.example.org
    RedirectPermanent / https://rd.example.org/
</VirtualHost>

<VirtualHost *:443>
    ServerName rd.example.org
    SSLEngine on
    # ... certificate directives ...

    # Drop anything the client sent; mod_proxy then sets X-Forwarded-For
    # to the real client address.
    RequestHeader unset X-Forwarded-For
    RequestHeader unset X-Forwarded-Host

    SSLProxyEngine on
    ProxyPass        / https://app.example.org/
    ProxyPassReverse / https://app.example.org/
</VirtualHost>
```

Leave `ProxyPreserveHost` at its default (`Off`). Turning it on makes Apache use
the public hostname for the backend TLS connection, which no longer matches the
app server's certificate — the result is `Proxy Error / Error during SSL
Handshake with remote server`. Consequently Django sees the *app server's*
hostname, so both names belong in `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

### Classification

Some classification models could be populated via a CSV/JSON import:

- Subject areas:

    ```csv
    CODE;NAME_DE;NAME_EN
    10000;Sozialwissenschaften;Social Sciences
    10100;Grundlagen der Sozialwissenschaften;Basic Research in the Social Sciences
    ```

    ```bash
    ./manage.py import_subject_areas path/to/subject_areas.csv
    ```

- ISO 3166-1 (Country code, JSON formatted) and 3166-2 (Country subdivision code, CSV formatted)

    ```json
    [
        {
            "Code": "SZ",
            "Name": "Swaziland"
        },
        {
            "Code": "SE",
            "Name": "Sweden"
        }
    ]
    ```

    ```csv
    "SZ","HH","Hhohho","Region"
    "SZ","LU","Lubombo","Region"
    "SE","AB","Stockholms län","County"
    "SE","AC","Västerbottens län","County"
    "SE","BD","Norrbottens län","County"
    "SE","C","Uppsala län","County"
    ```

    ```bash
    ./manage.py import_iso3166 path/to/iso31661.json path/to/iso31662.csv
    ```

- GESIS controlled vocalularies

    ```csv
    "Code List";"in American English";
    "Code";"Term";"Definition"
    "Interview";"Interview";"A pre-planned communication between two (or more) people..."
    "Interview.FaceToFace";"Face-to-face interview";"Data collection method in which a live interviewer conducts a personal interview..."
    "Interview.FaceToFace.CAPIorCAMI";"Face-to-face interview: Computer-assisted (CAPI/CAMI)";"Computer-assisted personal interviewing (CAPI), or..."
    ```

    ```bash
    ./manage.py import_gesis_cv CVModeOfCollection path/to/gesis-mode-of-collection.csv
    ```

- DDI (Data Documentation Initiative Alliance) compliant classifications

    ```bash
    ./manage.py import_ddi_cv TargetModelName path/to/ddi.csv
    ```

### Backup

In production `depp backup` copies the volume `rdml-data` (SQLite database, task queue, uploaded
media) to `depp/backups/`; together with `depp/.env` that is a complete backup. In a local
installation the same lives in:

```bash
├── data/   ← sqlite database, task queue and user uploaded content
└── .env    ← your environment variables
```

### Development

Update Python requirements:

```bash
make requirements
```

Run tests:

```bash
pip install .[test]
pytest
```

Regenerate the screenshots in `docs/_static/` (README.md, docs): fictional data in a throwaway test database, Chromium via Playwright. Needs the `test` extra and npm; `data/db.sqlite3` is not touched.

```bash
make screenshots
```

## Links

<details>
<summary>References</summary>

### References

- https://www.crossref.org/documentation/member-setup/constructing-your-dois/
- https://support.datacite.org/docs/landing-pages
- https://blog.datacite.org/cool-dois/
- https://support.datacite.org/docs/what-characters-should-i-use-in-the-suffix-of-my-doi
- https://mpdl.zendesk.com/hc/en-us/articles/360010502479-Digital-Object-Identifier-DOI
- https://www.da-ra.de/media/pages/downloads/best-practice/guide/55a6047c79-1610971972/TechnicalReport_2014-18.pdf
- `curl -s --head https://doi.org/10.1000/182`
- https://support.datacite.org/docs/api-error-codes

</details>
<details>
<summary>Landing pages</summary>

### Landing pages

- https://support.datacite.org/docs/landing-pages
- https://www.nature.com/articles/s41597-019-0031-8
- https://documentation.library.ethz.ch/display/DOID/Landing+pages
- https://peerj.com/articles/cs-1/
- https://www.ssoar.info/ssoar/handle/document/54975
- https://cera-www.dkrz.de/WDCC/ui/cerasearch/entry?acronym=CCSRNIES_SRES_B2
- https://www.re3data.org/repository/r3d100010249
- https://data.gesis.org/sharing/#!Detail/10.7802/2371
- https://dare.uva.nl/search?identifier=d8d1a8f7-8ab9-4a2b-9576-a3a7a9ba78c6

</details>
<details>
<summary>Metadata</summary>

### Metadata

- https://www.ssoar.info/ssoar/bitstream/handle/document/54975/ssoar-2017-jensen_et_al-SowiDataNet_-_Metadatenschema_Version_1-0.pdf?sequence=3&isAllowed=y&lnkname=ssoar-2017-jensen_et_al-SowiDataNet_-_Metadatenschema_Version_1-0.pdf
- Klassifikation Fachgebiete: https://www.bonn.iz-soz.de/information/databases/classification/klass2.html
- Get bibtex from DataCite, generate formatted citation via pybtex (https://bitbucket.org/pybtex-devs/pybtex/src/master/)
- Citation snippets
    - https://citation.crosscite.org/
    - https://citation.crosscite.org/docs.html

</details>
<details>
<summary>Existing platforms</summary>

### Existing platforms

- SowiDataNet|datorium: https://data.gesis.org/sharing/
- DataCite: https://datacite.org/
- re3data.org: https://www.re3data.org/search?query=&subjects%5B%5D=11305%20Criminology
- RDMO: https://rdmorganiser.github.io/

</details>

## Credits

- Build with the [Django](https://www.djangoproject.com/) webframework
- Database: [SQlite](https://www.sqlite.org/)
- UI: [Bootstrap](https://getbootstrap.com/)
- The Datacite Python rest client code (BSD licensed) is taken from https://github.com/inveniosoftware/datacite
- …and countless other Open Source and Free Software components: see `requirements.txt` and `package-lock.json`
