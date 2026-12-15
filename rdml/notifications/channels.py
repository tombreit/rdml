# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Channels deliver notifications: email for now. A new channel is one class and one entry in CHANNELS.

The list in the app (*My resources*, the admin) is not a channel: the
:py:class:`~rdml.notifications.models.Notification` row is the inbox.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Sent:
    """What a channel sent: kept on the delivery, for the administrators.

    :param redirected_to: The test drive addresses it went to instead of the
        recipient (D20); empty if it went to the recipient.
    """

    subject: str
    body: str
    redirected_to: list = field(default_factory=list)


class Channel:
    key = ""
    label = ""

    def skip_reason(self, notification):
        """Why ``notification`` cannot go out through this channel; empty if it can."""
        return ""

    def send(self, notification):
        """Send ``notification``; raises on failure (see ``services.classify``).

        :return: A :py:class:`Sent`.
        """
        raise NotImplementedError


class EmailChannel(Channel):
    key = "email"
    label = "Email"
    # settings.MAILERS: its own alias, errors raise (PLANS/notifications.md, §9.2).
    mailer = "notifications"

    def skip_reason(self, notification):
        if notification.recipient_email:
            return ""
        if notification.recipient_user_id is None:
            return "No data steward email address: set it under Organization › Branding."
        return "The user has no email address."

    def send(self, notification):
        from .emails import build_message
        from .models import NotificationSettings

        # Read when sending: a test drive started or ended applies to queued emails too.
        redirect_to = NotificationSettings.load().test_drive_recipients()
        message = build_message(notification, redirect_to=redirect_to)
        message.send(using=self.mailer)
        return Sent(subject=message.subject, body=message.body, redirected_to=redirect_to)


CHANNELS = {channel.key: channel for channel in (EmailChannel(),)}


def channel_choices():
    """Model field choices; a callable, so a new channel needs no migration."""
    return [(channel.key, channel.label) for channel in CHANNELS.values()]
