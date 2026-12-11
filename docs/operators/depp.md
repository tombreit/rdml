<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# depp

For operators: install and run RDML with [depp](https://github.com/tombreit/depp). One tool sets up the host, builds and ships the image, and runs the pod.

## What depp does

- **On the machine you deploy from:** builds the container image with Podman, from the committed working tree.
- **On the host** (Debian 13):
  - installs Podman and a deploy account
  - sets up an Apache vhost with a TLS certificate (mod_md)
  - copies the image there and runs the pod as a rootless Podman pod, as a systemd unit
  - waits for `/healthz/` after every deploy, and rolls back a release that does not answer
- **Releases:** keeps the last five releases. Rollback with one command.
- **Backups:** copies the volume to the machine you deploy from.

The pod is the same as in [Rootless Podman](podman.md): `caddy`, `app`, `worker`, volume `rdml-data`. depp names the containers `rdml-caddy`, `rdml-app`, `rdml-worker`.

```text
client --https--> depp host: Apache, TLS via mod_md
       --http---> 127.0.0.1:<loopback_port> → pod: Caddy :80 (/media/) → gunicorn (RDML)
```

- Apache on the depp host always sets `X-Forwarded-Proto: https`. Caddy passes it on.
- Apache and Caddy append to `X-Forwarded-For`. Set `RDML_PROXY_COUNT=2` in `depp/.env`, or `3` with a public reverse proxy in front. See [X-Forwarded-For](reverse-proxy.md#x-forwarded-for).
- With a public reverse proxy in front, the depp host must accept connections only from that proxy. A client that reaches the depp host directly can choose its address. See [Two proxies in a row](reverse-proxy.md#two-proxies-in-a-row).

## Files

depp's configuration directory is `depp/`. Run depp from the project root: it reads `./depp/depp.toml` and the files next to it.

| File | What |
|---|---|
| `depp/depp.toml` | Host, loopback port, deploy account, health check on `/healthz/`, `[build.args]` |
| `depp/kube.yaml` | The pod: `caddy` (with its Caddyfile as a ConfigMap), `app`, `worker`; volume `rdml-data`; the host's CA bundle for LDAPS |
| `depp/env.template` | All production settings. Copy to `depp/.env` and fill in. |
| `depp/.env` | The settings. depp renders them into the ConfigMap `rdml-config`. Format: one `KEY=value` per line, at most one layer of quotes. Gitignored. |
| `Containerfile`, `container/entrypoint.sh` | The image, the same as for [Rootless Podman](podman.md) |

## Install

1. Install depp on the machine you deploy from (Python 3.12 to 3.14):

   ```bash
   python3 -m venv ~/.venvs/depp
   ~/.venvs/depp/bin/python -m pip install "git+https://github.com/tombreit/depp.git@9442cb5c7506d78892c9cf3a31ba1d5d44f30e55"
   ```

   Use this commit, or a later release tag.

1. Adapt `depp/depp.toml` to your host:
   - `[host] fqdn`: the name of the depp host
   - `[host] loopback_port`: a free port. Check with `ss -ltnp | grep 127.0.0.1`.
   - `[host] user`: the deploy account. Decide before the first `depp provision`: depp cannot switch accounts later.
   - `[acme] contact_email`
   - `[build.args]`: `RDML_BASE_URL` and `RDML_EDIT_ALLOWED_IP_RANGES`, for the docs. See [Build arguments](configuration.md#build-arguments).

1. Create the settings file and fill it in: see [Configuration](configuration.md).

   ```bash
   cp depp/env.template depp/.env
   chmod 600 depp/.env
   ```

1. Provision the host, once. Needs sudo on the host:

   ```bash
   depp provision    # Podman, account, Apache vhost, certificate
   depp doctor       # checks project, SSH and host; changes nothing
   ```

1. Deploy. Needs a clean, committed working tree:

   ```bash
   depp deploy       # build, copy, restart, wait for /healthz/
   ```

   The first start migrates the empty database.

1. Create the first superuser:

   ```bash
   depp exec -- python3 manage.py createsuperuser
   ```

1. Check: `curl -fsS https://rdml.example.org/healthz/` answers `ok`.

Then [hand over to the administrators](index.md#hand-over-to-the-administrators).

The host's CA bundle (`/etc/ssl/certs/ca-certificates.crt`) is mounted into the pod. It must trust the LDAP server's certificate.

## Daily use

Run every command from the project root on the machine you deploy from.

- `depp exec -- <command>` runs a command in the container `app`. depp opens a terminal when yours has one, so prompts work.
- `depp exec --host -- <command>` runs it on the host, as the deploy account. This account owns the pod.
- Put `--` before the command.

```bash
depp status                                   # systemd unit, containers, releases, deploy history
depp logs -n 200                              # app: migrate, gunicorn, Django
depp logs -n 200 --container worker           # task consumer
depp logs -n 200 --container caddy            # Caddy: /media/, errors reaching gunicorn
depp logs -f                                  # follow the app (Ctrl-C ends)
depp exec --host -- podman pod logs -f --tail 100 rdml   # all containers, follow
depp exec --host -- journalctl --user -u rdml -n 100     # starts and stops of the pod
depp exec -- python3 manage.py <command>      # Django commands, see Operations
depp exec                                     # interactive shell in the container
depp restart                                  # restart the pod, wait for /healthz/
```

[Operations](operations.md) lists the Django commands and the scheduled jobs.

## Upgrade and rollback

```bash
git pull
depp backup
depp deploy                       # needs a clean, committed working tree
depp rollback                     # the release before the current one
depp rollback --to <VERSION>      # an older one
```

- `app` migrates the database when the pod starts. The worker waits for it.
- A release that does not answer on `/healthz/` is rolled back automatically.
- The volume is **not** rolled back: see [Rollback](backup-upgrade.md#rollback).

## Backup and restore

```bash
depp backup                                            # → depp/backups/<fqdn>/<timestamp>/
depp restore depp/backups/rdml.example.org/<timestamp>/
```

`depp restore`:

1. backs up the volume first
1. stops the pod
1. copies the files in
1. starts the pod again, and waits until it answers on `/healthz/`

It adds and replaces files, but never deletes any. `depp reset` empties the volume first.

A complete backup: `depp backup` plus `depp/.env`.

## Troubleshooting

### A deploy fails at the health check with 502

Caddy runs, gunicorn does not: the container `app` does not start. depp then puts the previous release back, and the failed containers and their logs are gone.

1. `depp deploy --no-rollback`: keeps the failed release running.
1. `depp logs`: tells why. Often a setting missing from `depp/.env`: compare it with `depp/env.template`.
1. Fix it, then `depp deploy` again. Or `depp rollback`.

### The docs show the wrong address or networks

Fix `[build.args]` in `depp/depp.toml`, then `depp deploy`. At runtime, RDML enforces the IP ranges from `depp/.env`: change both together.

More: [Troubleshooting](troubleshooting.md).
