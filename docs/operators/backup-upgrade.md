<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Backup and upgrade

For operators: back up and restore the data, install a new release, go back to an older one.

## What to back up

| What | Bare metal | Rootless Podman |
|---|---|---|
| Database, task queue, uploaded media | `data/` | volume `rdml-data` |
| Settings and secrets | `.env` | `.env.podman` |

Both together are a complete backup. Everything else comes from the repository and can be built again.

## Backup

Write backups outside the project folder. git and `podman build .` would pick up files inside it.

### Bare metal

SQLite allows a consistent copy while RDML runs:

```bash
B=~/rdml-backups/$(date +%F)
mkdir -p "$B"
.venv/bin/python -c "import sqlite3, sys; sqlite3.connect('data/db.sqlite3').backup(sqlite3.connect(sys.argv[1]))" "$B/db.sqlite3"
cp -r data/media .env "$B/"
```

The task queue (`data/huey.sqlite3`) holds only waiting tasks. Copy it too, with the same command, if emails may be waiting.

### Rootless Podman

Stop the pod for a moment, then export the whole volume:

```bash
podman pod stop rdml
podman volume export rdml-data --output ~/rdml-backups/rdml-data-$(date +%F).tar
podman pod start rdml
```

Or without a stop: a consistent copy of the database, then copy it and the media out of the container:

```bash
B=~/rdml-backups/$(date +%F)
mkdir -p "$B"
podman exec rdml-app python3 -c "import sqlite3; sqlite3.connect('/app/data/db.sqlite3').backup(sqlite3.connect('/tmp/db.sqlite3'))"
podman cp rdml-app:/tmp/db.sqlite3 "$B/"
podman cp rdml-app:/app/data/media "$B/"
podman exec rdml-app rm /tmp/db.sqlite3
```

Keep `.env.podman` with the backup.

## Restore

Bare metal:

1. Stop the web application and the task consumer.
1. Copy `db.sqlite3` and `media/` back to `data/`.
1. Start both again.

Rootless Podman, from the volume export:

```bash
podman pod stop rdml
podman volume import rdml-data ~/rdml-backups/rdml-data-<date>.tar
podman pod start rdml
```

`podman volume import` adds and replaces files, but deletes none.

Rootless Podman, from the copy without a stop:

```bash
podman pod stop rdml
podman cp ~/rdml-backups/<date>/db.sqlite3 rdml-app:/app/data/db.sqlite3
podman cp ~/rdml-backups/<date>/media/. rdml-app:/app/data/media/
podman pod start rdml
```

## Upgrade

1. Read the changes since the last release: new settings in `env.template`? Changes to the DataCite metadata?
1. Back up.
1. Get the new code: `git pull`
1. Add new settings to the settings file.
1. Install, as follows.
1. Check: `/healthz/` answers `ok`.
1. Changed DataCite metadata? Ask the administrators for a [DataCite batch update](../administrators/dois.md#datacite-batch-update).

### Bare metal

```bash
.venv/bin/pip install -r requirements.txt               # with DEBUG=True: requirements-dev.txt
npm ci && npm run build
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput      # with DEBUG=False
.venv/bin/python -m sphinx -b html docs build/docs/html  # the docs
```

Then restart the web application and the task consumer.

### Rootless Podman

1. Build the new image, with the same build arguments as before (see [Rootless Podman](podman.md#1-build-the-image)). Tag it also with the commit, for a rollback:

   ```bash
   podman build --tag localhost/rdml:latest --tag localhost/rdml:$(git rev-parse --short HEAD) \
       --build-arg RDML_BASE_URL=https://rdml.example.org \
       --build-arg RDML_EDIT_ALLOWED_IP_RANGES=10.1,10.8 \
       .
   ```

1. Replace the two RDML containers. The pod, Caddy and the volume stay:

   ```bash
   podman rm --force rdml-app rdml-worker
   ```

   Then run `rdml-app` and `rdml-worker` again, with the commands from [Start the pod](podman.md#3-start-the-pod).

`rdml-app` migrates the database when it starts. `rdml-worker` waits for it.

## Rollback

- Bare metal: `git checkout <older commit>`, then install as above.
- Rootless Podman: run `rdml-app` and `rdml-worker` with the older image, e.g. `localhost/rdml:<older commit>`.

The data is **not** rolled back. Migrations of the newer release stay in the database. If the older code cannot use the newer schema:

- roll back the migrations **before** you switch the code: `manage.py migrate <app> <migration>`, or
- restore the backup from before the upgrade.
