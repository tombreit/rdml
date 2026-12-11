# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""The kinds of notifications RDML sends: what happened, in one line, and by which channels.

Each kind has two email templates, ``notifications/email/<key>_subject.txt``
and ``notifications/email/<key>.txt``.
"""

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Kind:
    """
    :param summary: One line for lists (*My resources*, the admin), filled
        from the notification's ``context`` (``%(name)s``).
    :param channels: Keys of :py:data:`rdml.notifications.channels.CHANNELS`.
    """

    key: str
    label: str
    summary: str
    channels: tuple = ("email",)


KINDS = {
    kind.key: kind
    for kind in (
        Kind(
            "resource_created",
            _("Resource created"),
            _("Research resource “%(title)s” was created by %(actor)s."),
        ),
        Kind(
            "curator_added",
            _("Curator added"),
            _("You are now a curator of “%(title)s”."),
        ),
        Kind(
            "doi_registered",
            _("DOI registered"),
            _("The DOI %(doi)s of “%(title)s” is now %(state)s."),
        ),
        Kind(
            "fields_reminder",
            _("Reminder: recommended fields"),
            _("Reminder: “%(title)s” has %(open_items)s."),
        ),
        Kind(
            "url_unreachable",
            _("Unreachable link"),
            _("%(field_label)s of “%(title)s” unreachable since %(since)s: %(url)s"),
        ),
        Kind(
            "resource_published",
            _("Resource published"),
            _("“%(title)s” is now public."),
        ),
        Kind(
            "embargo_ending",
            _("Embargo ending"),
            _("The embargo of “%(title)s” ends on %(until)s."),
        ),
        Kind(
            "doi_metadata_outdated",
            _("DOI metadata outdated"),
            _("DataCite has outdated metadata of “%(title)s” (%(doi)s): send it again."),
        ),
        Kind(
            "no_curators",
            _("Resources without curators"),
            _("Research resources without a curator: %(count)s."),
        ),
    )
}


def kind_choices():
    """Model field choices; a callable, so a new kind needs no migration."""
    return [(kind.key, kind.label) for kind in KINDS.values()]
