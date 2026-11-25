# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.apps import AppConfig


class WorkspaceConfig(AppConfig):
    """The researcher frontend: curators maintain their research resources here."""

    name = "rdml.workspace"
    verbose_name = "Workspace"
