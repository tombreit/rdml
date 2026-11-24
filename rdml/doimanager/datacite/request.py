# DataCite is free software; you can redistribute it and/or modify
# it under the terms of the Revised BSD License quoted below.

# Copyright (C) 2015-2018 CERN.
# Copyright (C) 2018 Center for Open Science.
# Copyright (C) 2019-2024 Caltech.
# Copyright (C) 2024 Institute of Biotechnology of the Czech Academy of Sciences.
#
# SPDX-License-Identifier: BSD-3-Clause

# All rights reserved.

# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are
# met:

# * Redistributions of source code must retain the above copyright
#   notice, this list of conditions and the following disclaimer.

# * Redistributions in binary form must reproduce the above copyright
#   notice, this list of conditions and the following disclaimer in the
#   documentation and/or other materials provided with the distribution.

# * Neither the name of the copyright holder nor the names of its
#   contributors may be used to endorse or promote products derived from
#   this software without specific prior written permission.

# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
# "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
# LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
# A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
# HOLDERS OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
# INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
# BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS
# OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
# ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR
# TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE
# USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH
# DAMAGE.


"""Module for making requests to the DataCite API."""

import ssl

import requests
from requests.adapters import HTTPAdapter
from requests.auth import HTTPBasicAuth
from requests.exceptions import RequestException
from urllib3.util.retry import Retry

from .errors import HttpError

# Rate limits and transient server errors are retried with exponential backoff,
# honouring a Retry-After header. POST is deliberately not retried: creating a
# DOI twice would register two records.
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)
RETRY_METHODS = frozenset({"GET", "HEAD", "PUT", "DELETE"})


class DataCiteRequest:
    """Helper class for making requests.

    :param base_url: Base URL for all requests.
    :param username: HTTP Basic Authentication Username
    :param password: HTTP Basic Authentication Password
    :param default_params: A key/value-mapping which will be converted into a
        query string on all requests.
    :param timeout: Connect and read timeout in seconds. Specify a tuple
        (connect, read) to specify each timeout individually.
    :param retries: How often a failed idempotent request is retried.
    """

    def __init__(
        self,
        base_url=None,
        username=None,
        password=None,
        default_params=None,
        timeout=None,
        retries=3,
    ):
        """Initialize request object."""
        self.base_url = base_url
        self.username = username
        self.password = password.encode("utf8")
        self.default_params = default_params or {}
        self.timeout = timeout

        retry = Retry(
            total=retries,
            backoff_factor=1,
            status_forcelist=RETRY_STATUS_CODES,
            allowed_methods=RETRY_METHODS,
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(self.username, self.password)
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def request(self, url, method="GET", body=None, params=None, headers=None):
        """Make a request and return the response.

        :param url: Request URL (relative to base_url if set)
        :param method: Request method (GET, POST, PUT, DELETE) supported
        :param body: Request body
        :param params: Request parameters
        :param headers: Request headers
        """
        params = params or {}
        headers = headers or {}

        if self.default_params:
            params.update(self.default_params)

        if self.base_url:
            url = self.base_url + url

        if body and isinstance(body, str):
            body = body.encode("utf-8")

        kwargs = {"params": params, "headers": headers}
        if method in ("POST", "PUT"):
            kwargs["data"] = body
        if self.timeout is not None:
            kwargs["timeout"] = self.timeout

        try:
            return self.session.request(method, url, **kwargs)
        except (RequestException, ssl.SSLError) as e:
            raise HttpError(e) from e

    def get(self, url, params=None, headers=None):
        """Make a GET request."""
        return self.request(url, params=params, headers=headers)

    def post(self, url, body=None, params=None, headers=None):
        """Make a POST request."""
        return self.request(url, method="POST", body=body, params=params, headers=headers)

    def put(self, url, body=None, params=None, headers=None):
        """Make a PUT request."""
        return self.request(url, method="PUT", body=body, params=params, headers=headers)

    def delete(self, url, params=None, headers=None):
        """Make a DELETE request."""
        return self.request(url, method="DELETE", params=params, headers=headers)
