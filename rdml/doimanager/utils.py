# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging
import re

import requests

logger = logging.getLogger(__name__)


def normalize_doi(doi):
    """
    See http://en.wikipedia.org/wiki/Digital_object_identifier.
    """
    if not doi:
        raise ValueError("DOI must be given")
    doi_regexp = re.compile(r"(doi:\s*|(?:https?://)?(?:dx\.)?doi\.org/)?(10\.\d+(\.\d+)*/.+)$", flags=re.IGNORECASE)
    m = doi_regexp.match(doi)
    if not m:
        raise ValueError(f"Invalid DOI format: {doi}")
    return m.group(2)


def get_citation_snippet(doi):
    """
    !Citation Snippet only available for DataCite production endpoint!
    DataCite services that contain citation data rely on an external service, Crossref Event Data. Because of this dependency, citation data is not available in DataCite test environments, doi.test.datacite.org (Fabrica test), api.test.datacite.org (API test).
    Source: https://support.datacite.org/docs/eventdata-guide

    Further info:
    * 3rd party service: https://citation.crosscite.org/docs.html
    * https://blog.datacite.org/citation-formatting-service-upgrade/

    Returns an empty string if no snippet can be fetched.
    """

    from .models import DataCiteConfiguration

    try:
        datacite_configuration = DataCiteConfiguration.objects.get(is_active=True)
    except DataCiteConfiguration.DoesNotExist:
        logger.warning("get_citation_snippet: no active DataCiteConfiguration found")
        return ""

    env = datacite_configuration.get_datacite_env()
    url = f"{env.doi_base_url}{doi}"
    headers = {"Accept": "text/x-bibliography", "style": "apa"}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
    except requests.exceptions.RequestException:
        logger.warning("get_citation_snippet: could not fetch %s", url, exc_info=True)
        return ""
    return response.content.decode("utf-8")
