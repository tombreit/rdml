# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.apps import AppConfig


class UiConfig(AppConfig):
    """Reusable UI components and the design system: no models, views or URLs.

    Installed so the form renderer and the pages find ``templates/ui/``.
    Imports nothing from other ``rdml`` apps (tests/test_ui.py checks it).
    """

    name = "rdml.ui"
    verbose_name = "UI components"
