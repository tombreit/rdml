<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Configuration

For operators: reference of all settings.

RDML reads its settings from environment variables. Template for all of them: `env.template`. You set most of them once, at the installation: fill in the required ones; the defaults suit the rest.

Some settings live in the database instead, and the administrators change them in the browser: see [Settings in the database](#settings-in-the-database).

| Way to run | Settings file |
|---|---|
| [Bare metal](bare-metal.md) | `.env` in the project root. Environment variables win over it. |
| [Rootless Podman](podman.md) | an env file for `podman run --env-file`, e.g. `.env.podman`. **No quotes**: Podman takes values literally. |

- Format: one `KEY=value` per line, `#` for comments. A list is comma-separated, without spaces.
- The file holds secrets: `chmod 600`, never commit it.
- After a change: restart the web application and the task consumer. Containers: create them again.

## Settings

### Django

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `SECRET_KEY` | yes | – | Django's secret key. Create one: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `ALLOWED_HOSTS` | yes | – | Host names RDML answers to, e.g. `rdml.example.org`. Behind two proxies: also the name of the app server, see [Reverse proxy](reverse-proxy.md). |
| `CSRF_TRUSTED_ORIGINS` | yes | – | Origins with scheme, e.g. `https://rdml.example.org`. Same names as `ALLOWED_HOSTS`. |
| `ADMINS` | yes | – | Email addresses that receive error reports, e.g. `it@example.org,doe@example.org`. |
| `DEBUG` | no | `False` | Development only. See [DEBUG](#debug). |

### Access

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `RDML_EDIT_ALLOWED_IP_RANGES` | no | all | Networks that may use the login, *My resources*, the backend and the DOI manager. IP addresses or prefixes, e.g. `10.1,192.168.1,192.0.2.11`. A prefix stands for all addresses that start with it: `10.1` is `10.1.0.0/16`. Empty or unset: all addresses. |
| `RDML_PROXY_COUNT` | with a proxy | `0` | The number of reverse proxies in front of RDML, e.g. `1` for one web server, `2` for a web server and the Caddy of the Podman pod. RDML reads the client's address from `X-Forwarded-For`, counted from the right. `0`: RDML ignores the header. See [X-Forwarded-For](reverse-proxy.md#x-forwarded-for). |

- With restricted networks, `RDML_PROXY_COUNT` must be exact. Too high, and a client can choose its address. See [Reverse proxy](reverse-proxy.md#x-forwarded-for).
- Use prefixes with two or more parts. RDML expands each prefix into single addresses in memory: `10` alone would be 16.7 million addresses.
- The docs show the ranges from the build argument: change both together. See [Build arguments](#build-arguments).

### Email

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `EMAIL_HOST` | yes | – | SMTP server. RDML sends without authentication and without TLS. |
| `EMAIL_PORT` | no | `25` | SMTP port |
| `DEFAULT_FROM_EMAIL` | yes | – | Sender of all emails, also of error reports. Bounces go there. |
| `EMAIL_SUBJECT_PREFIX` | yes | – | Starts every subject, e.g. `"[rdml.example.org]: "` |

### LDAP

| Variable | Required | Meaning |
|---|---|---|
| `AUTH_LDAP_SERVER_URI` | yes | e.g. `ldaps://dc.example.org` |
| `AUTH_LDAP_BIND_DN` | yes | The read-only account RDML binds with |
| `AUTH_LDAP_BIND_PASSWORD` | yes | Its password |
| `AUTH_LDAP_USERS_DN` | yes | Search base for users and groups, e.g. `cn=Users,dc=example,dc=org` |
| `AUTH_LDAP_GROUP_STAFF` | yes | DN of the group whose members get *Staff status*: the administrators' group, e.g. `cn=rdml-admins,cn=Users,dc=example,dc=org` |
| `AUTH_LDAP_GROUP_SUPERUSERS` | yes | DN of the group whose members get *Staff status* and *Superuser status* |
| `AUTH_LDAP_MIRROR_GROUPS_LIST` | yes | Names (CN) of LDAP groups that RDML mirrors as groups in the backend, e.g. `rdml-admins`. Mirror the administrators' group: its group in the backend carries their permissions. |

How RDML uses LDAP:

- The directory is Active Directory: groups are `objectClass=group`, members in `member`.
- User name at login: the email address. RDML searches `(mail=<email address>)` under `AUTH_LDAP_USERS_DN`.
- Names and email address come from `givenName`, `sn`, `mail`.
- Unknown users are created at their first login only if they are in the staff or superuser group. Curators are added by the administrators first, in *My resources*. LDAP only checks the password. Code: `rdml/accounts/backends.py`.
- *Staff status*, *Superuser status* and the mirrored groups are set again at every login.
- Group membership counts only if it is direct. RDML does not follow groups inside groups.
- One login for everybody, also for the backend: `/accounts/login/`. Users without *Staff status* who open a backend address land on *My resources*.
- A mirrored group is created in the backend at the first login of one of its members. The administrators assign its permissions: see [Group permissions](../administrators/permissions.md#group-permissions).
- LDAPS: Python checks the LDAP server's certificate against the system's CA bundle. It must contain the CA of the LDAP server. In a container: see [LDAPS with an institute CA](podman.md#ldaps-with-an-institute-ca).

### Development and special cases

| Variable | Default | Meaning |
|---|---|---|
| `HUEY_IMMEDIATE` | `False` | `True`: tasks run in the web process; no task consumer needed. Development only: long DataCite batch runs then hit request timeouts. |
| `SECURE_SSL_REDIRECT` | `True` (`False` with `DEBUG`) | Redirect HTTP to HTTPS. The scheme comes from `X-Forwarded-Proto`. |
| `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_SECURE` | `True` | Set `False` only for plain HTTP, without TLS. |
| `GUNICORN_WORKERS` | `3` | Container image only (`serve`): number of gunicorn workers. |
| `RDML_BASE_URL` | `http://127.0.0.1:8000` | Used by the docs only. In production a build argument. |

### DEBUG

`DEBUG=True` is for development only. It:

- prints emails to the console (of the task consumer, or of the web process with `HUEY_IMMEDIATE=True`) instead of sending them
- adds the Django debug toolbar
- logs every LDAP lookup
- switches off the HTTPS redirect by default

## Build arguments

The docs show two values of the installation. They are rendered when the docs are built:

- bare metal: from the settings, i.e. from `.env`
- container image: from the build arguments, `podman build --build-arg …`. See [Rootless Podman](podman.md#1-build-the-image).

| Argument | Example | Shown in the docs as |
|---|---|---|
| `RDML_BASE_URL` | `https://rdml.example.org` | the address of the installation |
| `RDML_EDIT_ALLOWED_IP_RANGES` | `10.1,10.8` | the allowed networks |

- Not secret: build arguments stay in the image's history.
- At runtime, RDML enforces the IP ranges from the settings file. Change both together.
- Two more build arguments, `VERSION` and `COMMIT`, label the image.

## Settings in the database

Some settings live in the database. The administrators manage them in the backend:

- the domain of the installation (*Sites*)
- the branding and the data steward address
- the DataCite account (*DataCite Configurations*)
- notifications, reminders, test drive

See [First setup](../administrators/first-setup.md).
