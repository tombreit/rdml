# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import logging
import re
from html import escape
from html.parser import HTMLParser

import requests
from django.utils.safestring import mark_safe

logger = logging.getLogger(__name__)

# The inline markup citation styles use (citeproc). Kept without attributes.
CITATION_TAGS = {"i", "em", "b", "strong", "sup", "sub"}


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


class _CitationHTMLParser(HTMLParser):
    """Rebuilds the HTML from escaped text and bare :py:data:`CITATION_TAGS` only."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.open_tags = []
        self.skipping = None  # inside <script> or <style>: drop the content

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skipping = tag
        elif tag in CITATION_TAGS:
            self.parts.append(f"<{tag}>")
            self.open_tags.append(tag)

    def handle_endtag(self, tag):
        if tag == self.skipping:
            self.skipping = None
        elif tag in self.open_tags:
            # Also closes tags opened inside it; a stray end tag is dropped.
            while (open_tag := self.open_tags.pop()) != tag:
                self.parts.append(f"</{open_tag}>")
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(escape(data))


def citation_snippet_html(snippet):
    """Safe HTML for a citation snippet from :py:func:`get_citation_snippet`.

    The snippet is the verbatim response of a third party service: HTML with
    inline markup such as ``<i>Title</i>`` and entities such as ``&amp;``.
    The result is rebuilt, not filtered: escaped text plus the tags in
    :py:data:`CITATION_TAGS`, without attributes and all closed. Other tags
    are dropped but keep their text; scripts and styles are dropped entirely.
    """
    parser = _CitationHTMLParser()
    parser.feed(snippet or "")
    parser.close()
    parts = parser.parts + [f"</{tag}>" for tag in reversed(parser.open_tags)]
    return mark_safe("".join(parts).strip())
