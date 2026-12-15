<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Operator guide

Welcome! This guide covers installing, configuring and running Research Data Management.

RDML is a standard Django project. It needs no database server and no message broker: SQLite holds all data in one directory.

Topics: installation, settings, web server, LDAP, email, operations, backups and upgrades. People, vocabularies, publishing and DOIs: see the [Administrator guide](../administrators/index.md).

**New here?** Read [The moving parts](#the-moving-parts) below, then choose an [installation method](#installation-methods).

## The moving parts

Two processes, one directory of data, one settings file:

| Part | What | Where |
|---|---|---|
| Web application | Django: public frontend, *My resources*, backend, DOI manager. Serves its static files and these docs itself (WhiteNoise). | `manage.py runserver`, or gunicorn |
| Task consumer | [Huey](https://huey.readthedocs.io/): emails, DataCite batch runs, scheduled jobs | `manage.py run_huey` |
| Database | SQLite: one file, no database server | `data/db.sqlite3` |
| Task queue | SQLite as well | `data/huey.sqlite3` |
| Media | Uploaded files: the branding logos. A web server serves them at `/media/`. | `data/media/` |
| Settings | Environment variables, or a `.env` file | `.env` |
| Built files | JS and CSS (npm), collected static files, these docs. Built again at every upgrade. | `rdml/static/dist/`, `build/` |

```text
browser ──▶ web server: TLS, /media/ ──▶ web application (Django)
                                          │
                              data/ ──────┤  db.sqlite3, huey.sqlite3, media/
                                          │
                                         task consumer (Huey) ──▶ SMTP, DataCite
```

External services:

| Service | Used for | Needed |
|---|---|---|
| LDAP / Active Directory | Login with the institute password; names and groups | optional, with `AUTH_LDAP=True`. Without it, every account is local, with a password of its own. See [LDAP](configuration.md#ldap). |
| SMTP server | Notification emails, error reports to `ADMINS` | yes; the console with `DEBUG=True` |
| DataCite REST API | Register DOIs, send metadata | for DOIs |
| Project websites | The daily link check fetches them | – |

## Installation methods

These docs describe three installation methods:

- [Bare metal](bare-metal.md): venv, pip and `manage.py`
- [Rootless Podman](podman.md): the container image, in one pod with web application, task consumer and Caddy
- [depp](depp.md): the container image, deployed with depp to a Debian host with Apache and TLS

RDML is a standard Django project: any other way to run a Django application works as well. It needs the [moving parts](#the-moving-parts) above.

The other pages apply to every installation method:

- [Configuration](configuration.md): every setting
- [Reverse proxy](reverse-proxy.md): TLS, client addresses
- [Operations](operations.md): commands, logs, scheduled jobs
- [Backup and upgrade](backup-upgrade.md)
- [Troubleshooting](troubleshooting.md)

## Requirements

- Python 3.12 or later, or Podman for the container image
- an SMTP server that accepts mail from RDML
- a DataCite repository account, for the TEST or the PROD instance
- optional: the IP address ranges that may use the login, *My resources* and the backend. Without them, all addresses may.
- optional: an LDAP server, a read-only bind account, and the LDAP groups for administrators. Without LDAP, people log in with local accounts: see [Without LDAP](configuration.md#without-ldap).

## Hand over to the administrators

After the installation, give the administrators:

- the address of the installation
- the superuser login (`createsuperuser`), or their membership in the LDAP superuser group
- with LDAP: the names of the mirrored LDAP groups (`AUTH_LDAP_MIRROR_GROUPS_LIST`)
- the DataCite repository account

Then they follow [First setup](../administrators/first-setup.md). **The test drive comes first**: until it is on, RDML sends emails to real recipients.

```{toctree}
:hidden:

bare-metal
podman
configuration
reverse-proxy
operations
backup-upgrade
troubleshooting
depp
```
