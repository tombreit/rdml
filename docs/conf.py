# SPDX-FileCopyrightText: 2025 Thomas Breitner
#
# SPDX-License-Identifier: CC0-1.0

import os
import sys

import django
from django.conf import settings

sys.path.insert(0, os.path.abspath(".."))

# The docs show values of the deployment (RDML_BASE_URL, the allowed IP ranges),
# read from the Django settings, which read the environment: locally `make docs`
# takes them from .env, the image build from the build args that depp passes
# from [build.args] in deploy/depp.toml (Containerfile).
os.environ["DJANGO_SETTINGS_MODULE"] = "rdml.settings.base"
django.setup()


# -- General configuration ------------------------------------------------

# Add any Sphinx extension module names here, as strings. They can be
# extensions coming with Sphinx (named 'sphinx.ext.*') or your custom
# ones.
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.todo",
    "sphinx.ext.coverage",
    "sphinx.ext.viewcode",
    "myst_parser",
    "sphinx_design",
]

templates_path = ["_templates"]

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# The suffix(es) of source filenames.
# You can specify multiple suffix as a list of string:
#
source_suffix = [".rst", ".md"]

# The master toctree document.
master_doc = "index"

# General information about the project.
project = "Research Data Management"
copyright = "2025, Thomas Breitner"
author = "Thomas Breitner"

language = "en"

# The name of the Pygments (syntax highlighting) style to use.
pygments_style = "sphinx"

# If true, `todo` and `todoList` produce output, else they produce nothing.
todo_include_todos = True

# -- Options for HTML output ----------------------------------------------

html_theme = "sphinx_book_theme"
html_static_path = ["_static"]


html_theme_options = {
    "repository_url": "https://gitlab.gwdg.de/t.breitner/rdml",
    "use_repository_button": True,
    "show_toc_level": 3,
    "navigation_with_keys": True,
    "extra_footer": '<p>Questions? <a href="mailto:t.breitner@csl.mpg.de">📧 Thomas Breitner</a></p>',
}

html_title = "Research Data Management Docs"

base_url = settings.RDML_BASE_URL

_ip_ranges_allowed = settings.RDML_EDIT_ALLOWED_IP_RANGES
print(f"IP ranges allowed: {_ip_ranges_allowed}")
_ip_ranges_allowed_all = _ip_ranges_allowed == ["*"]

if _ip_ranges_allowed_all:
    ip_ranges_allowed = "All granted"
elif _ip_ranges_allowed:
    ip_ranges_allowed = ", ".join(_ip_ranges_allowed)

myst_substitutions = {
    "base_url": base_url,
    "ip_ranges_allowed": ip_ranges_allowed,
}


myst_enable_extensions = ["colon_fence", "substitution", "attrs_inline", "html_image"]
myst_heading_anchors = 6
