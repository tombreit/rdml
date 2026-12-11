# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Channels deliver notifications: email for now. A new channel is one class and one entry in CHANNELS.

The list in the app (*My resources*, the admin) is not a channel: the
:py:class:`~rdml.notifications.models.Notification` row is the inbox.
"""


class Channel:
    key = ""
    label = ""

    def skip_reason(self, notification):
        """Why ``notification`` cannot go out through this channel; empty if it can."""
        return ""

    def send(self, notification):
        """Send ``notification``; raises on failure (see ``services.classify``)."""
        raise NotImplementedError


class EmailChannel(Channel):
    key = "email"
    label = "Email"
    # settings.MAILERS: its own alias, with a timeout (PLANS/notifications.md, §9.2).
    mailer = "notifications"

    def skip_reason(self, notification):
        if notification.recipient_email:
            return ""
        if notification.recipient_user_id is None:
            return "No data steward email address: set it under Organization › Branding."
        return "The user has no email address."

    def send(self, notification):
        from .emails import build_message

        build_message(notification).send(using=self.mailer)


CHANNELS = {channel.key: channel for channel in (EmailChannel(),)}


def channel_choices():
    """Model field choices; a callable, so a new channel needs no migration."""
    return [(channel.key, channel.label) for channel in CHANNELS.values()]
