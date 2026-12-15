<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Rootless Podman

For operators: run RDML as a rootless Podman pod, with plain `podman` commands. One image, three containers, one volume. Tested with Podman 5.

## The pod

| Container | Image | Argument | What |
|---|---|---|---|
| `rdml-app` | `localhost/rdml` | `serve` | Migrates the database, then starts gunicorn on `127.0.0.1:8000` inside the pod. Serves static files and the docs. |
| `rdml-worker` | `localhost/rdml` | `worker` | The task consumer. Waits until `rdml-app` has migrated the database. |
| `rdml-caddy` | `caddy:2-alpine` | – | Port 80 of the pod. Serves `/media/` from the volume, proxies everything else to gunicorn. Configuration: `container/Caddyfile`. |

- Volume `rdml-data`, mounted at `/app/data`: database, task queue, media.
- The image contains the JS, CSS, static files and docs. Nothing is built when a container starts.
- Any other argument runs as a command, e.g. `python3 manage.py check`.

## 1. Build the image

From the project root:

```bash
podman build --tag localhost/rdml:latest \
    --build-arg RDML_BASE_URL=https://rdml.example.org \
    --build-arg RDML_EDIT_ALLOWED_IP_RANGES=10.1,10.8 \
    .
```

- The two build arguments only go into the docs: see [Build arguments](configuration.md#build-arguments).
- The build takes some minutes: Node builds the assets, pip compiles python-ldap.
- `.env` files are not part of the image (`.containerignore`).

## 2. Create the settings file

```bash
cp env.template .env.podman
chmod 600 .env.podman
```

Fill it in: see [Configuration](configuration.md). Two differences to `.env`:

- **No quotes.** Podman takes every value literally, quotes included. Write `AUTH_LDAP_SERVER_URI=ldaps://dc.example.org`, not `AUTH_LDAP_SERVER_URI="ldaps://dc.example.org"`. `env.template` uses quotes: remove them.
- Over plain HTTP, without TLS, e.g. at `http://127.0.0.1:8080`:

  ```bash
  ALLOWED_HOSTS=127.0.0.1,localhost
  CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8080
  SECURE_SSL_REDIRECT=False
  CSRF_COOKIE_SECURE=False
  SESSION_COOKIE_SECURE=False
  ```

- With restricted networks (`RDML_EDIT_ALLOWED_IP_RANGES`): `RDML_PROXY_COUNT=2` with a web server on the host in front, `1` if clients reach the pod directly. See [X-Forwarded-For](reverse-proxy.md#x-forwarded-for).

git ignores `.env.podman` (`.env*` in `.gitignore`).

## 3. Start the pod

```bash
podman volume create rdml-data
podman pod create --name rdml --publish 127.0.0.1:8080:80

podman run --detach --pod rdml --name rdml-app \
    --env-file .env.podman --volume rdml-data:/app/data \
    localhost/rdml:latest serve

podman run --detach --pod rdml --name rdml-worker \
    --env-file .env.podman --volume rdml-data:/app/data \
    localhost/rdml:latest worker

podman run --detach --pod rdml --name rdml-caddy \
    --volume rdml-data:/srv/data:ro \
    --volume ./container/Caddyfile:/etc/caddy/Caddyfile:ro \
    docker.io/library/caddy:2-alpine
```

- The pod listens on `127.0.0.1:8080` only. A web server on the host makes it public, with TLS: see [Reverse proxy](reverse-proxy.md).
- With SELinux (Fedora, RHEL): add `,Z` to the Caddyfile volume, i.e. `:ro,Z`.

Check:

```bash
curl -fsS http://127.0.0.1:8080/healthz/    # "ok" once the database answers
podman ps --pod --filter pod=rdml
```

## 4. Create the first superuser

```bash
podman exec -it rdml-app python3 manage.py createsuperuser
```

Then open <http://127.0.0.1:8080/accounts/login/>, and [hand over to the administrators](index.md#hand-over-to-the-administrators).

## LDAPS with an institute CA

Only with LDAP (`AUTH_LDAP=True`). The image trusts the usual public CAs (Mozilla bundle). Is the LDAP server's certificate from another CA, e.g. the institute's? Then mount a CA bundle that contains it, into `rdml-app` and `rdml-worker`:

```bash
--volume /etc/ssl/certs/ca-certificates.crt:/etc/ssl/certs/ca-certificates.crt:ro
```

## Daily use

```bash
podman pod stop rdml
podman pod start rdml
podman pod restart rdml
podman logs --follow rdml-app                # also rdml-worker, rdml-caddy
podman exec rdml-app python3 manage.py <command>
podman exec -it rdml-app sh                  # a shell in the container
```

A changed `.env.podman` takes effect only in new containers: remove and run `rdml-app` and `rdml-worker` again, as in [Upgrade](backup-upgrade.md#upgrade).

More: [Operations](operations.md).

## Start at boot

- A rootless pod belongs to its user. Without a login session it stops, unless the user may linger: `loginctl enable-linger <user>`.
- To start the pod at boot and restart it on failure, use systemd, e.g. with a Quadlet unit: `man podman-systemd.unit`.
