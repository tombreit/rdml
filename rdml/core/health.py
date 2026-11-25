# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""
``/healthz/`` for depp's health gate and the pod's liveness probe.

depp polls ``http://127.0.0.1:<loopback_port>/healthz/`` on the host after every
deploy: plain HTTP, with the loopback address as Host. So the check answers
before host validation and the HTTPS redirect, as the first middleware. It says
200 only when the database answers; 503 makes depp keep polling, and fail the
deploy when the app never gets there.
"""

from django.db import DatabaseError, connection
from django.http import HttpResponse

PATH = "/healthz/"


class HealthCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != PATH:
            return self.get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM django_site LIMIT 1")
        except DatabaseError:  # no database file, no table yet, locked: not ready
            return HttpResponse("database not ready\n", status=503, content_type="text/plain")
        return HttpResponse("ok\n", content_type="text/plain")
