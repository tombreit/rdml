# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The citation snippet keeps its inline markup and nothing else."""

import pytest
from django.urls import reverse

from rdml.doimanager.models import DataCiteResource
from rdml.doimanager.utils import citation_snippet_html

SNIPPET = (
    "Oberwittler, D., Wössner, G., Gehringer, N., &amp; Hasitzka, C. (2021). "
    "<i>The Consequences of the Covid-19 Pandemic for Crime in Southwest Germany</i> [Dataset]. "
    "Max Planck Institute for the Study of Crime, Security and Law. https://doi.org/10.57801/17FR-ZA05\n"
)


@pytest.fixture(autouse=True)
def plain_static_storage(settings):
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


def test_markup_and_entities_are_kept():
    html = citation_snippet_html(SNIPPET)

    assert html == SNIPPET.strip()


@pytest.mark.parametrize(
    ("snippet", "expected"),
    [
        ("a <script>alert(1)</script>b", "a b"),
        ("a <style>body {}</style>b", "a b"),
        ('<i onclick="alert(1)">t</i>', "<i>t</i>"),
        ('<a href="javascript:alert(1)">x</a>', "x"),
        ('a<img src="x" onerror="alert(1)">b', "ab"),
        ('<span style="font-variant:small-caps;">Sc</span>', "Sc"),
        ("&lt;b&gt;x&lt;/b&gt;", "&lt;b&gt;x&lt;/b&gt;"),
        ("a < b", "a &lt; b"),
        ("<i>open", "<i>open</i>"),
        ("<i><b>x</i>y</b>", "<i><b>x</b></i>y"),
        ("x</b>", "x"),
        ("H<sub>2</sub>O", "H<sub>2</sub>O"),
        ("<!-- c -->x", "x"),
        ("", ""),
    ],
)
def test_everything_else_is_escaped_or_dropped(snippet, expected):
    assert citation_snippet_html(snippet) == expected


@pytest.mark.django_db
def test_landing_page_renders_the_markup(client, registrable_resource):
    registrable_resource.is_public = True
    registrable_resource.save()
    DataCiteResource.objects.create(resource=registrable_resource, doi="10.12345/abc", citation_snippet=SNIPPET)

    response = client.get(reverse("doiresolver:landing-page", args=[registrable_resource.pk]))

    content = response.content.decode()
    assert "<i>The Consequences of the Covid-19 Pandemic" in content
    assert "Gehringer, N., &amp; Hasitzka" in content
    assert "&amp;amp;" not in content
    assert "&lt;i&gt;" not in content
