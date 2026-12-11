# SPDX-FileCopyrightText: 2025 Thomas Breitner
#
# SPDX-License-Identifier: CC0-1.0

import os
import sys

import django
from django.conf import settings

sys.path.insert(0, os.path.abspath(".."))

# The curator and administrator pages show two values of the installation:
# RDML_BASE_URL and the allowed IP ranges. They come from the Django settings,
# which read the environment:
# - `make docs`: from .env
# - the image build: from its build arguments (Containerfile)
# - GitHub Pages: example values (.github/workflows/docs.yml)
os.environ["DJANGO_SETTINGS_MODULE"] = "rdml.settings.base"
django.setup()


# -- General configuration ------------------------------------------------

extensions = [
    "myst_parser",
    "sphinx_design",
]

source_suffix = {".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

project = "Research Data Management"
author = "Thomas Breitner"
copyright = "2025, Thomas Breitner"
language = "en"


# -- HTML output ----------------------------------------------------------

html_theme = "pydata_sphinx_theme"
html_title = "Research Data Management"
html_logo = "../rdml/static/img/rdml-logo.svg"
html_favicon = "../rdml/static/img/rdml-logo.svg"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_show_sourcelink = False
html_copy_source = False

html_theme_options = {
    "logo": {"text": "Research Data Management"},
    "navbar_align": "left",
    "header_links_before_dropdown": 5,
    "navbar_persistent": ["search-button-field"],
    "navbar_end": ["theme-switcher", "navbar-icon-links"],
    "icon_links": [
        {
            "name": "Source code",
            "url": "https://github.com/tombreit/rdml",
            "icon": "fa-brands fa-github",
        },
    ],
    "secondary_sidebar_items": ["page-toc"],
    "show_toc_level": 2,
    "navigation_with_keys": True,
    "show_prev_next": True,
    "footer_start": ["copyright"],
    "footer_center": [],
    "footer_end": [],
}
# No "Show source" or "Edit on GitHub" in the left sidebar either.
html_sidebars = {"**": ["sidebar-nav-bs"]}


# -- MyST -----------------------------------------------------------------

_ip_ranges = settings.RDML_EDIT_ALLOWED_IP_RANGES
if _ip_ranges == ["*"]:
    ip_ranges_allowed = "all IP addresses"
else:
    ip_ranges_allowed = ", ".join(f"`{ip_range}`" for ip_range in _ip_ranges)

myst_enable_extensions = ["colon_fence", "substitution", "attrs_inline", "deflist", "tasklist"]
myst_heading_anchors = 3
myst_substitutions = {
    "base_url": settings.RDML_BASE_URL,
    "ip_ranges_allowed": ip_ranges_allowed,
}
