# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import socket
import urllib.error
import urllib.request
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit

from django.conf import settings

# ISO 639-1 codes of the languages a resource or a data file may have.
LANGUAGE_CHOICES = [("de", "de - German"), ("en", "en - English")]


def get_orderable_representation(code):
    """
    Expects a version like code string, eg '1.2.35' and converts that
    to an orderable string representation '000100020035.
    """
    orderable_parts = code.split(".")
    orderable_code = [str(item).zfill(4) for item in orderable_parts]
    return "".join(orderable_code)


def _convert_partial_ip_to_cidr(ip_range):
    """
    "10"       → "10.0.0.0/8"
    "10.1"     → "10.1.0.0/16"
    "10.1.2"   → "10.1.2.0/24"
    "10.1.2.3" → "10.1.2.3/32"
    """

    if "/" in ip_range:
        return ip_range

    parts = ip_range.split(".")
    if len(parts) == 1:
        return f"{ip_range}.0.0.0/8"
    if len(parts) == 2:
        return f"{ip_range}.0.0/16"
    if len(parts) == 3:
        return f"{ip_range}.0/24"
    if len(parts) == 4:
        return f"{ip_range}/32"

    raise ValueError(f"Invalid IP range: {ip_range}")


def get_ips_from_ranges(ip_ranges):
    """
    Convert a list of IP ranges to a list of IP addresses.
    """
    ips = set()
    for ip_range in ip_ranges:
        try:
            cidr = _convert_partial_ip_to_cidr(ip_range)
            net = ip_network(cidr)
            ips.update([str(ip) for ip in net])
        except ValueError:
            continue

    return ips


def get_client_ip(request):
    """The client's IP address, as the outermost of the trusted proxies saw it.

    ``RDML_PROXY_COUNT`` proxies stand in front of RDML. Each appends the
    address it got the request from to ``X-Forwarded-For``, so the client is
    the N-th entry from the right. A client can put any value in front: it is
    never read. With 0 proxies the header is ignored: ``REMOTE_ADDR``.

    Fewer entries than proxies (a proxy was bypassed, or the count is wrong):
    ``None``, which no IP range allows.
    """
    count = settings.RDML_PROXY_COUNT
    if count == 0:
        return request.META.get("REMOTE_ADDR")

    entries = [entry.strip() for entry in request.headers.get("x-forwarded-for", "").split(",")]
    entries = [entry for entry in entries if entry]
    if len(entries) < count:
        return None
    return entries[-count]


def _is_allowed_hostname(hostname):
    """
    Resolve `hostname` and return True only if none of its addresses points at
    the application server itself (loopback), at link-local addresses (e.g.
    cloud metadata endpoints) or at unusable ranges.

    This keeps `linkchecker` from being used to probe the server and the
    services next to it (SSRF) via a URL entered in the admin.

    Private network addresses are allowed: inside the institute network, its
    own web servers resolve to them (split-horizon DNS), and their URLs must be
    checked like the browser reaches them.
    """
    if not hostname:
        return False

    try:
        addrinfo = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False

    for *_, sockaddr in addrinfo:
        try:
            address = ip_address(sockaddr[0])
        except ValueError:
            return False
        if (
            address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_unspecified
            or address.is_multicast
        ):
            return False

    return True


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    Refuse to follow redirects.

    Returning None makes urllib raise `HTTPError` with the original 3xx code
    instead of following the hop. Without this, any URL could redirect the
    reachability probe to the server itself, bypassing `_is_allowed_hostname`.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def linkchecker(url, timeout=5):
    """
    Checks if a fully qualified URL is reachable (HTTP status 200-399).
    Returns True if the request succeeds, False otherwise.

    URLs that are not HTTP(S), or that point at the server itself or at
    link-local addresses, are reported as unreachable rather than fetched.
    """
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https"):
            return False
        if not _is_allowed_hostname(parsed.hostname):
            return False

        # `_NoRedirectHandler` keeps a URL from redirecting us to the server
        # itself.
        # Note: the address checked above is resolved again for the request
        # itself, leaving a small DNS rebinding window. Closing it would require
        # pinning the connection to the resolved address, which is not worth the
        # complexity for a reachability probe.
        opener = urllib.request.build_opener(_NoRedirectHandler)
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "RDML Link Checker")
        with opener.open(req, timeout=timeout) as response:
            return 200 <= response.status < 400
    except urllib.error.HTTPError as error:
        # Any non-2xx response arrives here, including the redirects we refuse
        # to follow. A 3xx still counts as reachable, 4xx/5xx do not.
        return 200 <= error.code < 400
    except Exception:  # noqa: BLE001 - timeouts, TLS and DNS errors alike mean unreachable
        return False
