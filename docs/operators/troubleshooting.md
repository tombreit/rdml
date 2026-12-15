<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Troubleshooting

For operators: common problems, their causes and fixes. Logs: see [Operations](operations.md#logs).

## RDML does not start

### `ImproperlyConfigured: Set the … environment variable`

A required setting is missing.

1. Compare your settings file with `env.template`.
1. Add the variable. See [Configuration](configuration.md).
1. Start again. Containers: create them again.

With Podman, the worker meanwhile only logs `waiting for migrations`: it waits for `rdml-app`.

### The worker logs "waiting for migrations" for a long time

The worker starts only when the database schema is current. `rdml-app` migrates it at its start. Check `podman logs rdml-app`: the container does not start, or a migration fails.

## Errors in the browser

| Symptom | Cause | Fix |
|---|---|---|
| *502 Bad Gateway* | The web server runs, gunicorn does not. | Logs of the web application. |
| *400 Bad Request* | The host name is not in `ALLOWED_HOSTS`. | Add it. Behind a proxy: see [Reverse proxy](reverse-proxy.md). |
| *Too many redirects* | The web server does not set `X-Forwarded-Proto: https`. RDML redirects to HTTPS again and again. | Set the header. On plain HTTP: `SECURE_SSL_REDIRECT=False`. |
| *CSRF verification failed* at the login | The address is not in `CSRF_TRUSTED_ORIGINS`, or Secure cookies on plain HTTP | Add the address with scheme. On plain HTTP: `CSRF_COOKIE_SECURE=False`, `SESSION_COOKIE_SECURE=False`. |
| Pages without styles (404 for `/static/…`) | Bare metal, `DEBUG=False`: static files not collected | `npm run build`, then `manage.py collectstatic --noinput` |
| *403* for the backend | The client address is not in `RDML_EDIT_ALLOWED_IP_RANGES`, or `RDML_PROXY_COUNT` does not match the proxies in front | The log says `Access denied for IP <address>`. A proxy's address, or `None`: fix `RDML_PROXY_COUNT`. See [X-Forwarded-For](reverse-proxy.md#x-forwarded-for). |
| Values with quotes, e.g. `"ldaps://…"` in errors | Podman env file with quotes | Remove the quotes. |

## A user cannot log in

| Cause | Check |
|---|---|
| Not in an allowed network | `RDML_EDIT_ALLOWED_IP_RANGES` and `RDML_PROXY_COUNT`, see [X-Forwarded-For](reverse-proxy.md#x-forwarded-for) |
| A curator not added yet | Curators must be added in *My resources* first. With LDAP, only administrators are created at their first login. |
| Without LDAP: no password set yet | The person uses the link in their email, or *Forgot your password, or never set one?* on the login page. See [Without LDAP](configuration.md#without-ldap). |
| *Active* unchecked | *Backend › Accounts › Users* |
| Wrong user name | The email address, not the account name |
| With LDAP: LDAP not reachable, or its certificate not trusted | The logs: django-auth-ldap logs warnings. The CA bundle must trust the LDAP server's CA, see [LDAPS with an institute CA](podman.md#ldaps-with-an-institute-ca). |

The login takes several seconds? With LDAP, RDML asks LDAP first. A slow or unreachable LDAP server delays every login, also of local users.

## Emails are not sent

| Cause | Check |
|---|---|
| The task consumer does not run | Its log; see [Task consumer](operations.md#task-consumer) |
| `DEBUG=True` | Emails go to the console of the task consumer |
| Test drive is on | *Backend › Notifications › Notification settings*: the backend warns |
| No data steward address | *Backend › Organization › Branding* |
| The mail server refuses | *Backend › Notifications › Deliveries*, and *Account emails*: the error of each attempt |

The same causes hold for account emails: the links to set a password, without LDAP.

After a fix, the administrators queue failed emails again: *Send failed deliveries again*, *Send failed account emails again*.

## A DataCite batch run stays *Pending*

The task consumer does not run, or not yet. Check its log. A run interrupted by a restart is marked *Failed*: start a new one.

## The docs show the wrong address or networks

They are rendered when the docs are built: bare metal from `.env`, the image from its build arguments. Build again. See [Build arguments](configuration.md#build-arguments).
