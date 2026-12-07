# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

# RDML image, built by `depp deploy` (or `make image`). Three stages, as in lotse:
# Node only for the JS/CSS bundle, a build stage for the venv (python-ldap is
# compiled), and a slim runtime image without compilers or npm.

######################################################################
### JS, CSS, fonts (Parcel)
FROM docker.io/library/node:24-trixie-slim AS assets

WORKDIR /build
COPY package.json package-lock.json ./
# `ci`: the lockfile decides, image builds must be reproducible.
RUN npm ci
COPY rdml/ui/static_src ./rdml/ui/static_src
# Writes rdml/static/dist (package.json: config.distdir).
RUN npm run build

######################################################################
### Python virtual environment
# Same base as the runtime image: the venv is copied over as it is.
FROM docker.io/library/debian:trixie-slim AS venv

ARG DEBIAN_FRONTEND=noninteractive
# gcc and the LDAP/SASL headers compile python-ldap.
RUN apt-get update --yes --quiet \
    && apt-get install --yes --quiet --no-install-recommends \
      python3 python3-venv python3-dev gcc libldap2-dev libsasl2-dev \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
# requirements.txt: `make requirements` (Django, LDAP, Sphinx, gunicorn; pinned, with hashes).
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

######################################################################
### Runtime
FROM docker.io/library/debian:trixie-slim

ARG DEBIAN_FRONTEND=noninteractive

# libldap2/libsasl2-2: python-ldap links against them. ca-certificates: the trust
# store (the pod mounts the host's bundle over it for the institute's LDAPS CA).
RUN apt-get update --yes --quiet \
    && apt-get install --yes --quiet --no-install-recommends \
      python3 libldap2 libsasl2-2 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app
COPY --from=venv /opt/venv /opt/venv
COPY . .
COPY --from=assets /build/rdml/static/dist ./rdml/static/dist

# The docs show these two (docs/conf.py reads them from the Django settings,
# which read the environment). Passed by depp from [build.args] in
# depp/depp.toml; without them the settings' defaults apply.
ARG RDML_BASE_URL
ARG RDML_EDIT_ALLOWED_IP_RANGES

# Static files and the docs go into the image at build time (WhiteNoise serves
# both), so a pod start does neither collectstatic nor a docs build. The
# settings need values to load; container/build.env holds placeholders for this
# step only. Loading them creates data/ (and huey its queue file): /app/data is
# the volume, so nothing of that may stay in the image, or podman copies it
# into a new volume.
RUN set -a && . ./container/build.env && set +a \
    && python3 manage.py collectstatic --noinput --verbosity 0 \
    && python3 -m sphinx -b html -q -E -d build/docs/doctrees docs build/docs/html \
    && rm -r data

# Passed by depp: the image tag and the commit it was built from. They change
# with every commit, and every step after them is built again: so they come
# last, and the apt and venv layers stay cached (and are not sent again).
ARG VERSION=dev
ARG COMMIT=unknown
LABEL org.opencontainers.image.title="RDML" \
      org.opencontainers.image.version="$VERSION" \
      org.opencontainers.image.revision="$COMMIT" \
      org.opencontainers.image.licenses="EUPL-1.2"

# Caddy (depp/kube.yaml) listens on :80 and proxies to gunicorn on 127.0.0.1:8000.
# Data lives in /app/data (a volume).
ENTRYPOINT ["/app/container/entrypoint.sh"]
CMD ["serve"]
