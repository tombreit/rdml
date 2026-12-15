<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Bare metal

For operators: install and run RDML with Python's standard tools: venv, pip and Django's `manage.py`. No containers.

## Requirements

- Python 3.12 or later, with `venv`
- a C compiler and the LDAP/SASL headers: pip compiles python-ldap during the install, also when you do not use LDAP. Debian, Ubuntu:

  ```bash
  sudo apt install python3-venv python3-dev gcc libldap2-dev libsasl2-dev
  ```

- Node.js with npm: builds the JS and CSS
- git

## Install

1. Get the code:

   ```bash
   git clone https://github.com/tombreit/rdml.git
   cd rdml
   ```

1. Install the Python packages into a virtual environment:

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

   With `DEBUG=True`, install `requirements-dev.txt` instead: `DEBUG=True` needs the debug toolbar, which is only in this file.

1. Build the JS and CSS:

   ```bash
   npm ci
   npm run build
   ```

1. Create the settings file, and fill it in (see [Configuration](configuration.md)):

   ```bash
   cp env.template .env
   ```

   Over plain HTTP, without TLS, e.g. at `http://127.0.0.1:8000`, also set:

   ```bash
   ALLOWED_HOSTS=127.0.0.1,localhost
   CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000
   SECURE_SSL_REDIRECT=False
   CSRF_COOKIE_SECURE=False
   SESSION_COOKIE_SECURE=False
   ```

1. Create the database and the first superuser:

   ```bash
   .venv/bin/python manage.py migrate
   .venv/bin/python manage.py createsuperuser
   ```

1. With `DEBUG=False`: collect the static files. RDML serves them from there (WhiteNoise).

   ```bash
   .venv/bin/python manage.py collectstatic --noinput
   ```

1. Build these docs. RDML serves them at `/docs/`, and its help links lead there.

   ```bash
   .venv/bin/python -m sphinx -b html docs build/docs/html
   ```

## Run

RDML runs as two processes: the web application, and the task consumer for emails and scheduled jobs.

Web application, one of:

```bash
.venv/bin/python manage.py runserver 127.0.0.1:8000     # Django's development server
.venv/bin/gunicorn rdml.wsgi:application --bind 127.0.0.1:8000 --workers 3 --timeout 60
```

Task consumer, exactly one:

```bash
.venv/bin/python manage.py run_huey
```

Then log in at `/accounts/login/` with the superuser's email address.

- With `AUTH_LDAP=True`, RDML asks LDAP first, also for local users. An LDAP server that cannot be reached delays every login by a few seconds.
- With `DEBUG=True`, emails appear in the console of the task consumer.
- Without a task consumer: `HUEY_IMMEDIATE=True` runs the tasks in the web process. Scheduled jobs then do not run, and long DataCite batch runs hit request timeouts.

To start both at boot and restart them on failure, use your service manager, e.g. two systemd units.

A web server in front adds TLS and serves `/media/` from `data/media/`: see [Reverse proxy](reverse-proxy.md). With restricted networks, also set `RDML_PROXY_COUNT=1`: RDML then reads the client address that the web server passes on.

## Where the data is

| Path | What |
|---|---|
| `.env` | Settings and secrets |
| `data/db.sqlite3` | The database |
| `data/huey.sqlite3` | The task queue |
| `data/media/` | Uploaded files: branding logos |
| `rdml/static/dist/`, `build/` | Built files. They can always be built again. |

Back up `data/` and `.env`: see [Backup and upgrade](backup-upgrade.md).
