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

This header carries the client's IP address. RDML checks this address against `RDML_EDIT_ALLOWED_IP_RANGES` for the login, *My resources*, the backend and the DOI manager.

- Every proxy **appends** the address it got the request from. A client can send its own value: it stays in front.
- So RDML counts from the right. `RDML_PROXY_COUNT` is the number of proxies in front of RDML. The entry that the outermost proxy appended is the client's address. RDML never reads what the client sent.

| Setup | `RDML_PROXY_COUNT` |
|---|---|
| No proxy, e.g. `runserver` | `0`, the default: RDML ignores the header and uses the address of the connection |
| Bare metal, one web server in front | `1` |
| Rootless Podman pod, one web server in front | `2`: the web server and Caddy |
| Rootless Podman pod, clients reach Caddy directly | `1` |
| One more proxy in front, see [Two proxies in a row](#two-proxies-in-a-row) | one more |

- **Too high:** RDML reads a value the client sent. The IP restriction can be bypassed.
- **Too low:** RDML takes the address of a proxy. Clients get *403 Forbidden*, or all pass if that address is allowed. Do not put the addresses of the proxies into `RDML_EDIT_ALLOWED_IP_RANGES`.
- **Fewer entries than proxies:** RDML allows nothing. This happens if a client bypasses a proxy, or if Caddy does not trust the proxy in front of it: Caddy appends only for requests from private addresses (`trusted_proxies` in `container/Caddyfile`), otherwise it starts the header anew.
- Only the outermost proxy may accept connections from clients. A client that reaches a proxy further back adds no entry for the bypassed proxy, and so chooses its address. RDML itself listens on `127.0.0.1` only, as above.

Check: open the backend from an address that is not allowed. The log of the web application says `Access denied for IP <address>`. This must be your real address, not a proxy's.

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

    # Optional: RDML ignores what the client sent (RDML_PROXY_COUNT).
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

- Both proxies append to `X-Forwarded-For`. `RDML_PROXY_COUNT` is one more than for the app server alone, e.g. `3`: public proxy, web server on the app server, Caddy in the Podman pod.
- The **app server** must accept connections only from the public proxy, e.g. with a firewall. A client that reaches the app server directly bypasses the public proxy, and can choose its address.
- The **app server** sets `X-Forwarded-Proto: https`. It must not remove `X-Forwarded-For`: that would drop the client's address, which the public proxy appended.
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

    # Optional: RDML ignores what the client sent (RDML_PROXY_COUNT).
    RequestHeader unset X-Forwarded-For
    RequestHeader unset X-Forwarded-Host

    SSLProxyEngine on
    ProxyPass        / https://app.example.org/
    ProxyPassReverse / https://app.example.org/
</VirtualHost>
```

## The public name

The administrators set the public name in {menuselection}`Backend --> Sites`. The landing page addresses of all DOIs are built from it.
