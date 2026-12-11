# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Who gets a notification: curators (users) and the data steward (an address in Branding)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Recipient:
    """A user (curators), or only an address (the data steward)."""

    user: object = None
    email: str = ""

    @property
    def address(self):
        return self.user.email if self.user is not None else self.email


def curators(resource):
    """The active curators of ``resource``."""
    return [Recipient(user=user) for user in resource.curators.filter(is_active=True).order_by("email")]


def data_steward():
    """The data steward address (Branding); empty if unset, so the delivery is recorded as skipped."""
    from .emails import data_steward_email

    return Recipient(email=data_steward_email())
