# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """Keeps curators and the data steward informed: events, channels (email), deliveries.

    See PLANS/notifications.md.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "rdml.notifications"
    verbose_name = "Notifications"
