#!/bin/sh

# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

# One image, two roles in the pod (deploy/kube.yaml):
#   serve   migrate, then gunicorn on 127.0.0.1:8000 (behind Caddy)
#   worker  huey: DataCite batch runs and the nightly DOI state sync
# Anything else runs as a command: `depp exec -- python3 manage.py createsuperuser`.

set -o errexit

# This shell is PID 1 until it execs gunicorn or huey, and PID 1 ignores
# SIGTERM unless it handles it: without the trap, stopping the pod (every
# deploy) during the migrations or the worker's wait would hang until podman
# kills the container after terminationGracePeriodSeconds. exec resets it.
trap 'exit 143' TERM INT

GUNICORN_WORKERS="${GUNICORN_WORKERS:-3}"

case "$1" in
    serve)
        # SQLite has one writer; only this container migrates.
        python3 manage.py migrate --noinput
        # Only Caddy (same pod) talks to gunicorn. --timeout as Apache's proxy timeout:
        # DOI manager actions call DataCite within the request.
        exec gunicorn rdml.wsgi:application \
            --bind 127.0.0.1:8000 \
            --workers "${GUNICORN_WORKERS}" \
            --timeout 60 \
            --access-logfile - \
            --error-logfile -
        ;;
    worker)
        # New code must not run against the old schema: wait for `serve` to migrate.
        until python3 manage.py migrate --check >/dev/null 2>&1; do
            echo "worker: waiting for migrations ..."
            # In the background, so the trap above fires at once, not after 5 s.
            sleep 5 &
            wait $!
        done
        exec python3 manage.py run_huey
        ;;
    *)
        exec "$@"
        ;;
esac
