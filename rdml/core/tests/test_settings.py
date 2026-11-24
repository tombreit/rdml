# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

import warnings

from django.core import mail


def test_admins_are_plain_email_addresses(settings, mailoutbox):
    """Django 6 deprecates (name, address) pairs in ADMINS."""
    settings.ADMINS = ["it@example.org", "doe@example.org"]

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        mail.mail_admins("subject", "message")

    assert not [warning for warning in caught if "ADMINS" in str(warning.message)]
    assert mailoutbox[0].to == ["it@example.org", "doe@example.org"]
