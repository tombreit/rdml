<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Operations

For operators: commands, logs, health, scheduled jobs, vocabulary imports.

## Commands

On this page, `manage.py <command>` means:

| Way to run | Command |
|---|---|
| Bare metal | `.venv/bin/python manage.py <command>`, in the project root |
| Rootless Podman | `podman exec -it rdml-app python3 manage.py <command>` |

Useful Django commands:

```bash
manage.py createsuperuser     # asks for email and password
manage.py migrate --check     # exit code 0: the database schema is current
manage.py check --deploy      # Django's checks for production settings
manage.py shell               # a Python shell with RDML loaded
```

## Health

```bash
curl -fsS https://rdml.example.org/healthz/    # "ok" when Django and the database answer
```

`/healthz/` answers before host validation and the HTTPS redirect: also `curl http://127.0.0.1:8000/healthz/` works. `503`: the database does not answer yet, e.g. during the migrations.

## Logs

RDML logs to the console (stderr). Errors also go by email to `ADMINS`.

| | Bare metal | Rootless Podman |
|---|---|---|
| Web application | the terminal, or the journal of its service | `podman logs rdml-app` |
| Task consumer | the terminal, or the journal of its service | `podman logs rdml-worker` |
| Web server (media, errors reaching gunicorn) | your web server's log | `podman logs rdml-caddy` |

Add `--follow` to `podman logs` to follow, `--tail 100` for the last lines.

## Restart

Restart the web application and the task consumer:

- after a change of the settings
- after an upgrade: see [Backup and upgrade](backup-upgrade.md)

Rootless Podman: `podman pod restart rdml`. A changed settings file needs new containers: see [Upgrade](backup-upgrade.md#upgrade).

## Management commands

| Command | What |
|---|---|
| `datacite_push_metadata --user <email>` | DataCite batch update, as a dry run. Add `--live` to send. Same as in the backend, see [DataCite batch update](../administrators/dois.md#datacite-batch-update). |
| `notifications_due` | Lists the reminders due now, and the resources without curators. |
| `notifications_due --send` | Sends the due reminders now, not at 06:00 UTC. |
| `import_subject_areas <file>` | Imports subject areas. See [Import vocabularies](#import-vocabularies). |
| `import_iso3166 <json> <csv>` | Imports countries and their subdivisions. |
| `import_gesis_cv <model> <file>` | Imports a GESIS controlled vocabulary. |
| `import_ddi_cv <model> <file>` | Imports a DDI controlled vocabulary. |

Run them as `manage.py <command>`, see [Commands](#commands).

## Task consumer

Long and scheduled jobs run in the task consumer ([Huey](https://huey.readthedocs.io/)): `manage.py run_huey`. Its queue is `data/huey.sqlite3`.

- Run exactly one task consumer, with the same settings and the same `data/` as the web application.
- It sends the notification emails. At its start it queues again every email still waiting.
- A DataCite batch run interrupted by a restart is marked *Failed* when the consumer starts again.
- Rootless Podman: the container `rdml-worker`. It waits until `rdml-app` has migrated the database.
- Without a task consumer: `HUEY_IMMEDIATE=True` runs the tasks in the web process. Scheduled jobs then do not run.

### Scheduled jobs

| When (UTC) | CET / CEST | Job |
|---|---|---|
| daily 03:00 | 04:00 / 05:00 | Store the DataCite state of every DOI. Landing pages show this state. |
| daily 04:00 | 05:00 / 06:00 | Check the links (*Project website*, *Preregistration*) of every research resource. |
| daily 06:00 | 07:00 / 08:00 | Send due reminders. Send notices of embargoes ending within 30 days. |
| Monday 06:00 | 07:00 / 08:00 | Email the list of resources without curators to the data steward. |
| Sunday 05:00 | 06:00 / 07:00 | Delete notifications older than a year. |

## Import vocabularies

Some vocabularies are imported from files: `manage.py <import command> <file>`.

With Podman, copy the file into the container first:

```bash
podman cp subject_areas.csv rdml-app:/tmp/
podman exec rdml-app python3 manage.py import_subject_areas /tmp/subject_areas.csv
```

The formats:

Subject areas (CSV, `;`-separated):

```text
CODE;NAME_DE;NAME_EN
10000;Sozialwissenschaften;Social Sciences
10100;Grundlagen der Sozialwissenschaften;Basic Research in the Social Sciences
```

```bash
manage.py import_subject_areas path/to/subject_areas.csv
```

Countries (ISO 3166-1, JSON) and their subdivisions (ISO 3166-2, CSV):

```json
[
    {"Code": "SZ", "Name": "Swaziland"},
    {"Code": "SE", "Name": "Sweden"}
]
```

```text
"SZ","HH","Hhohho","Region"
"SE","AB","Stockholms län","County"
"SE","C","Uppsala län","County"
```

```bash
manage.py import_iso3166 path/to/iso31661.json path/to/iso31662.csv
```

GESIS controlled vocabularies (CSV, `;`-separated):

```text
"Code List";"in American English";
"Code";"Term";"Definition"
"Interview";"Interview";"A pre-planned communication between two (or more) people..."
"Interview.FaceToFace";"Face-to-face interview";"Data collection method in which a live interviewer..."
```

```bash
manage.py import_gesis_cv CVModeOfCollection path/to/gesis-mode-of-collection.csv
```

DDI (Data Documentation Initiative) controlled vocabularies:

```bash
manage.py import_ddi_cv TargetModelName path/to/ddi.csv
```
