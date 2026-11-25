# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging
from functools import wraps

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.views.decorators.csp import csp_override, csp_report_only_override

from .helpers import get_client_ip

logger = logging.getLogger(__name__)


def restrict_to_ip_range(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.ip_allowed:
            # Never interpolate the client IP (or the request repr) into the
            # exception message: it is client-controlled and ends up in the 403
            # template, the logs and the admin mails.
            logger.warning("Access denied for IP %s on path %s", get_client_ip(request), request.path)
            raise PermissionDenied("Access denied: your IP address is not in the allowed range.")

        return view_func(request, *args, **kwargs)

    return wrapper


def enforce_csp(view_func):
    """Enforce the site's Content-Security-Policy on this view, outside DEBUG.

    The rest of the site only reports violations (SECURE_CSP_REPORT_ONLY).
    Read per request, so tests can switch DEBUG. Goes away once the whole
    site enforces SECURE_CSP.
    """

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        policy = {} if settings.DEBUG else settings.CSP_DIRECTIVES
        view = csp_override(policy)(csp_report_only_override({})(view_func))
        return view(request, *args, **kwargs)

    return wrapper
