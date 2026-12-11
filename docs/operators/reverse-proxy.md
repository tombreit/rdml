<!--
SPDX-FileCopyrightText: Thomas Breitner

SPDX-License-Identifier: EUPL-1.2
-->

# Reverse proxy

For operators: put a web server with TLS in front of RDML, without opening a hole in the IP restriction.

RDML itself speaks plain HTTP: gunicorn on `127.0.0.1:8000` (bare metal), or the pod on `127.0.0.1:8080` (Podman). A web server in front terminates TLS.

```text
client --https--> web server (TLS), e.g. rdml.example.org
       --http---> RDML on 127.0.0.1
```

## Two headers

### X-Forwarded-Proto

- Django takes the scheme of the client's connection from this header (`SECURE_PROXY_SSL_HEADER`).
- The web server must always **set** it to `https`. It must never pass on a value the client sent.
- Missing: every request looks like plain HTTP, and `SECURE_SSL_REDIRECT` redirects in an endless loop.

### X-Forwarded-For

This header needs care. It carries the client's IP address. RDML checks this address against `RDML_EDIT_ALLOWED_IP_RANGES` for the login, *My resources*, the backend and the DOI manager.

- RDML takes the **first** entry.
- Apache's `mod_proxy` **appends** to a value the client sent. So the first web server must remove the client's value. Otherwise a client can put an allowed address in front and pass the restriction.
- Proxies further back must only append. Caddy in the Podman pod does this for requests from private addresses (`trusted_proxies` in `container/Caddyfile`).
- A client that reaches RDML directly, past the web server, can choose the first entry. Publish RDML on `127.0.0.1` only, as above.

## Apache

Needs `mod_proxy`, `mod_proxy_http`, `mod_headers`, `mod_ssl`.

```apache
<VirtualHost *:80>
    ServerName rdml.example.org
    RedirectPermanent / https://rdml.example.org/
</VirtualHost>

<VirtualHost *:443>
    ServerName rdml.example.org
    SSLEngine on
    # ... certificate directives ...

    # Remove what the client sent. mod_proxy then sets X-Forwarded-For
    # to the real client address.
    RequestHeader unset X-Forwarded-For
    RequestHeader unset X-Forwarded-Host
    RequestHeader set X-Forwarded-Proto "https"

    ProxyPreserveHost On
    ProxyPass        / http://127.0.0.1:8080/
    ProxyPassReverse / http://127.0.0.1:8080/
</VirtualHost>
```

- Bare metal: proxy to gunicorn (`http://127.0.0.1:8000/`), and serve the media yourself:

  ```apache
  ProxyPass /media/ !
  Alias /media/ /srv/rdml/data/media/
  <Directory /srv/rdml/data/media/>
      Require all granted
  </Directory>
  ```

- With `ProxyPreserveHost On`, Django sees the public name: `ALLOWED_HOSTS=rdml.example.org`, `CSRF_TRUSTED_ORIGINS=https://rdml.example.org`.

## Two proxies in a row

Some networks have a public reverse proxy in front of the app server, with TLS on both legs:

```text
client --https--> rd.example.org      (public reverse proxy)
       --https--> app.example.org     (app server: web server with TLS)
       --http---> RDML on 127.0.0.1
```

- The **public** proxy removes the client's `X-Forwarded-For` and `X-Forwarded-Host`, as above.
- The **app server** sets `X-Forwarded-Proto: https`. It does not remove `X-Forwarded-For`: mod_proxy appends, the first entry stays the one the public proxy set.
- On the public proxy, leave `ProxyPreserveHost` at `Off`. With `On`, Apache uses the public name for the TLS connection to the app server. It does not match the app server's certificate: `Proxy Error / Error during SSL Handshake with remote server`.
- So Django sees the app server's name. Both names belong in the settings:

  ```bash
  ALLOWED_HOSTS=app.example.org,rd.example.org
  CSRF_TRUSTED_ORIGINS=https://rd.example.org,https://app.example.org
  ```

Public proxy (needs `mod_ssl`, `mod_proxy`, `mod_proxy_http`, `mod_headers`):

```apache
<VirtualHost *:443>
    ServerName rd.example.org
    SSLEngine on
    # ... certificate directives ...

    RequestHeader unset X-Forwarded-For
    RequestHeader unset X-Forwarded-Host

    SSLProxyEngine on
    ProxyPass        / https://app.example.org/
    ProxyPassReverse / https://app.example.org/
</VirtualHost>
```

## The public name

The administrators set the public name in {menuselection}`Backend --> Sites`. The landing page addresses of all DOIs are built from it.
