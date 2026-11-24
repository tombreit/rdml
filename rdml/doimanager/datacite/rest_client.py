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


"""Python API client wrapper for the DataCite Rest API.

API documentation is available at
https://support.datacite.org/reference/introduction.
"""

import json
from datetime import UTC, datetime

import requests

from ..utils import normalize_doi
from .errors import DataCiteError, HttpError
from .request import DataCiteRequest

HTTP_OK = requests.codes["ok"]
HTTP_CREATED = requests.codes["created"]
HTTP_NO_CONTENT = requests.codes["no_content"]
HTTP_NOT_FOUND = requests.codes["not_found"]

UNSET_STATE = "unset"

API_HEADERS = {
    "accept": "application/vnd.api+json",
    "content-type": "application/vnd.api+json",
}

# Without these parameters DataCite returns publisher and affiliations as
# plain names and drops their identifiers (e.g. ROR) from the response.
DETAIL_PARAMS = {"affiliation": "true", "publisher": "true"}

# Attributes that must not be part of a metadata-only update: they would
# create a DOI, move it to another prefix or change its state.
NON_METADATA_ATTRIBUTES = frozenset({"doi", "prefix", "event"})


class DataCiteRESTClient:
    """DataCite REST API client wrapper."""

    def __init__(self, timeout=15):
        from django.core.exceptions import ImproperlyConfigured

        from ..models import DataCiteConfiguration

        try:
            datacite_configuration = DataCiteConfiguration.objects.get(is_active=True)
        except DataCiteConfiguration.DoesNotExist:
            raise ImproperlyConfigured(
                "No active DataCiteConfiguration found. Create one via the admin interface."
            ) from None
        except DataCiteConfiguration.MultipleObjectsReturned:
            raise ImproperlyConfigured(
                "Multiple active DataCiteConfiguration instances found; ensure only one is active."
            ) from None

        datacite_env = datacite_configuration.get_datacite_env()

        self.username = datacite_configuration.repo_id
        self.password = datacite_configuration.backend_password
        self.prefix = datacite_configuration.doi_prefix
        self.url = datacite_env.backend_url
        self.api_url = datacite_env.api_url
        self.timeout = timeout
        self._request = None

    def __repr__(self):
        """Create string representation of object."""
        return f"<DataCiteRESTClient: {self.username}>"

    def _create_request(self):
        """Return the Request object, shared by all calls of this client."""
        if self._request is None:
            self._request = DataCiteRequest(
                base_url=self.api_url,
                username=self.username,
                password=self.password,
                timeout=self.timeout,
            )
        return self._request

    def _log_history(self, datacite_resource, method, url, request_data=None, response=None, error=None, context=None):
        """Log API communication to datacite_history field of DataCiteResource, but skip GET requests."""
        if datacite_resource is None:
            return
        if method.upper() == "GET":
            return  # Skip logging for GET requests
        entry = {
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "method": method,
            "url": url,
        }
        if context:
            entry.update(context)
        if request_data is not None:
            entry["request_data"] = request_data
        if response is not None:
            entry["response_status"] = response.status_code
            try:
                entry["response_body"] = response.json()
            except ValueError:
                entry["response_body"] = response.text
        if error is not None:
            entry["error"] = str(error)
        # Append to history
        history = datacite_resource.datacite_history or []
        history.append(entry)
        datacite_resource.datacite_history = history
        datacite_resource.save(update_fields=["datacite_history"])

    def _send(self, method, url, body=None, params=None, datacite_resource=None, context=None):
        """Send a request, log it to the DataCiteResource and return the response.

        Connection problems raise :py:exc:`HttpError`; HTTP error statuses are
        returned for the caller to interpret.
        """
        request = self._create_request()
        body_json = json.dumps(body) if body is not None else None
        try:
            resp = request.request(url, method=method, body=body_json, params=params, headers=dict(API_HEADERS))
        except HttpError as e:
            self._log_history(datacite_resource, method, url, request_data=body, error=e, context=context)
            raise
        self._log_history(datacite_resource, method, url, request_data=body, response=resp, context=context)
        return resp

    def get_doi(self, doi, datacite_resource=None):
        """Get the URL where the resource pointed by the DOI is located.

        :param doi: DOI name of the resource.
        """
        resp = self._send("GET", "dois/" + doi, datacite_resource=datacite_resource)
        if resp.status_code == HTTP_OK:
            return resp.json()["data"]["attributes"]["url"]
        raise DataCiteError.from_response(resp)

    def check_doi(self, doi):
        """Check doi structure.

        Check that the doi has a form
        12.12345/123 with the prefix defined
        """
        # If prefix is in doi
        if "/" in doi:
            prefix = doi.split("/")[0]
            if prefix != self.prefix:
                # Provided a DOI with the wrong prefix
                raise ValueError(
                    f"Wrong DOI {prefix} prefix provided, it should be {self.prefix} as defined in the rest client"
                )
        else:
            doi = f"{self.prefix}/{doi}"
        return normalize_doi(doi)

    def post_doi(self, data, datacite_resource=None, context=None):
        """Post a new JSON payload to DataCite."""
        data["type"] = "dois"
        resp = self._send("POST", "dois", body={"data": data}, datacite_resource=datacite_resource, context=context)
        if resp.status_code == HTTP_CREATED:
            return resp.json()["data"]["id"]
        raise DataCiteError.from_response(resp)

    def put_doi(self, doi, data, datacite_resource=None, context=None):
        """Put a JSON payload to DataCite for an existing DOI."""
        data["type"] = "dois"
        resp = self._send(
            "PUT", "dois/" + doi, body={"data": data}, datacite_resource=datacite_resource, context=context
        )
        if resp.status_code == HTTP_OK:
            return resp.json()["data"]["attributes"]
        raise DataCiteError.from_response(resp)

    def draft_doi(self, metadata=None, doi=None, datacite_resource=None):
        """Create a draft doi.

        A draft DOI can be deleted

        If doi is not provided, DataCite
        will automatically create a DOI with a random,
        recommended DOI suffix

        :param metadata: metadata for the DOI
        :param doi: DOI (e.g. 10.123/456)
        :return:
        """
        data = {"type": "dois", "attributes": {}}
        data["attributes"]["prefix"] = self.prefix

        if metadata:
            data["attributes"].update(metadata)

        if doi:
            doi = self.check_doi(doi)
            data["attributes"]["doi"] = doi

        return self.post_doi(data, datacite_resource)

    def update_url(self, doi, url, datacite_resource=None):
        """Update the url of a doi.

        :param url: URL where the doi will resolve.
        :param doi: DOI (e.g. 10.123/456)
        :return:
        """
        doi = self.check_doi(doi)
        data = {"attributes": {"url": url}}

        result = self.put_doi(doi, data, datacite_resource)
        return result["url"]

    def delete_doi(self, doi, datacite_resource=None):
        """Delete a doi.

        This will only work for draft dois

        :param doi: DOI (e.g. 10.123/456)
        :return:
        """
        resp = self._send("DELETE", "dois/" + doi, datacite_resource=datacite_resource)
        if resp.status_code != HTTP_NO_CONTENT:
            raise DataCiteError.from_response(resp)

    def public_doi(self, metadata, url, doi=None, datacite_resource=None):
        """Create a public doi.

        This DOI will be public and cannot be deleted

        If doi is not provided, DataCite
        will automatically create a DOI with a random,
        recommended DOI suffix

        Metadata should follow the DataCite Metadata Schema:
        http://schema.datacite.org/

        :param metadata: JSON format of the metadata.
        :param doi: DOI (e.g. 10.123/456)
        :param url: URL where the doi will resolve.
        :return:
        """
        data = {"type": "dois", "attributes": {}}
        data["attributes"].update(metadata)
        data["attributes"]["prefix"] = self.prefix
        data["attributes"]["event"] = "publish"
        data["attributes"]["url"] = url
        if doi:
            doi = self.check_doi(doi)
            data["attributes"]["doi"] = doi

        return self.post_doi(data, datacite_resource)

    def update_doi(self, doi, metadata=None, url=None, datacite_resource=None):
        """Update the metadata or url for a DOI.

        :param url: URL where the doi will resolve.
        :param metadata: JSON format of the metadata.
        :return:
        """
        data = {"type": "dois", "attributes": {}}

        doi = self.check_doi(doi)
        data["attributes"]["doi"] = doi
        if metadata:
            data["attributes"].update(metadata)
        if url:
            data["attributes"]["url"] = url

        return self.put_doi(doi, data, datacite_resource)

    def update_metadata(self, doi, attributes, datacite_resource=None, context=None):
        """Replace the metadata of an existing DOI without changing its state.

        ``doi``, ``prefix`` and ``event`` are stripped from ``attributes``.
        DataCite replaces every list attribute that is sent (e.g. creators)
        as a whole, so always send complete lists.

        :param doi: DOI (e.g. 10.123/456)
        :param attributes: DataCite JSON attributes, e.g. from
            :py:func:`rdml.doimanager.metadata.get_rdml_metadata`.
        :param context: Extra keys stored with the datacite_history entry.
        :return: The attributes DataCite stored.
        """
        doi = self.check_doi(doi)
        attributes = {key: value for key, value in attributes.items() if key not in NON_METADATA_ATTRIBUTES}
        return self.put_doi(doi, {"attributes": attributes}, datacite_resource, context=context)

    def private_doi(self, metadata, url, doi=None, datacite_resource=None):
        """Publish a doi in a registered state.

        A DOI generated by this method will
        not be found in DataCite Search

        This DOI cannot be deleted

        If doi is not provided, DataCite
        will automatically create a DOI with a random,
        recommended DOI suffix

        Metadata should follow the DataCite Metadata Schema:
        http://schema.datacite.org/

        :param metadata: JSON format of the metadata.
        :return:
        """
        data = {"type": "dois", "attributes": {}}
        data["attributes"].update(metadata)
        data["attributes"]["prefix"] = self.prefix
        data["attributes"]["event"] = "register"
        data["attributes"]["url"] = url
        if doi:
            doi = self.check_doi(doi)
            data["attributes"]["doi"] = doi

        return self.post_doi(data, datacite_resource)

    def hide_doi(self, doi, datacite_resource=None):
        """Hide a previously registered DOI.

        This DOI will no
        longer be found in DataCite Search

        :param doi: DOI to hide e.g. 10.12345/1.
        :return:
        """
        data = {"type": "dois", "attributes": {"event": "hide"}}

        if doi:
            doi = self.check_doi(doi)
            data["attributes"]["doi"] = doi

        return self.put_doi(doi, data, datacite_resource)

    def show_doi(self, doi, datacite_resource=None):
        """Show a previously registered DOI.

        This DOI will be found in DataCite Search

        :param doi: DOI to hide e.g. 10.12345/1.
        :return:
        """
        data = {"type": "dois", "attributes": {"event": "publish"}}

        if doi:
            doi = self.check_doi(doi)
            data["attributes"]["doi"] = doi

        return self.put_doi(doi, data, datacite_resource)

    def change_doi_state(self, doi, state, metadata, datacite_resource=None):
        doi = self.check_doi(doi)
        data = {"type": "dois", "attributes": {}}
        data["attributes"].update(metadata)
        data["attributes"]["event"] = state
        return self.put_doi(doi, data, datacite_resource)

    def get_metadata(self, doi, datacite_resource=None):
        """Get the JSON metadata associated to a DOI name.

        Publisher and affiliation identifiers (e.g. ROR) are included.

        :param doi: DOI name of the resource.
        """
        record = self.get_doi_record(doi, datacite_resource=datacite_resource)
        if record is None:
            raise DataCiteError.factory(HTTP_NOT_FOUND, f"HTTP 404: DOI {doi} not found")
        return record

    def get_doi_record(self, doi, datacite_resource=None):
        """Return the DataCite attributes of a DOI, or None if DataCite does not know it.

        Publisher and affiliation identifiers (e.g. ROR) are included. Any
        other failure (connection problems, server errors, wrong credentials)
        raises, so an outage is never mistaken for an unregistered DOI.
        """
        resp = self._send("GET", "dois/" + doi, params=dict(DETAIL_PARAMS), datacite_resource=datacite_resource)
        if resp.status_code == HTTP_OK:
            return resp.json()["data"]["attributes"]
        if resp.status_code == HTTP_NOT_FOUND:
            return None
        raise DataCiteError.from_response(resp)

    def get_datacite_doi_state(self, doi=None, datacite_resource=None):
        """Return ``(state, found)`` for a DOI; ``("unset", False)`` if DataCite does not know it.

        Raises on any other failure, see :py:meth:`get_doi_record`.
        """
        if not doi:
            return (UNSET_STATE, False)
        record = self.get_doi_record(doi, datacite_resource=datacite_resource)
        if record is None:
            return (UNSET_STATE, False)
        return (record["state"], True)
