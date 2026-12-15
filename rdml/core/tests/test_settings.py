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


def test_email_is_configured_with_mailers():
    """Django 6.1 replaces EMAIL_BACKEND, EMAIL_HOST, ... with MAILERS."""
    from django.conf import DEPRECATED_EMAIL_SETTINGS, settings

    assert not [name for name in DEPRECATED_EMAIL_SETTINGS if settings.is_overridden(name)]
    assert {"default", "admin-logging", "notifications"} <= set(settings.MAILERS)
    assert settings.LOGGING["handlers"]["mail_admins"]["using"] == "admin-logging"


def test_every_smtp_mailer_has_a_timeout(settings):
    """A mail server that stops answering must not block a worker for good.

    With DEBUG=True the mailers print to the console instead: then only the
    shared SMTP options are checked.
    """
    from rdml.settings.base import SMTP_OPTIONS

    assert SMTP_OPTIONS["timeout"] == 30
    for alias, mailer in settings.MAILERS.items():
        if mailer["BACKEND"] == "django.core.mail.backends.smtp.EmailBackend":
            assert mailer["OPTIONS"]["timeout"] == 30, alias


def test_logged_errors_are_mailed_to_admins(settings, mailoutbox):
    import logging

    settings.ADMINS = ["it@example.org"]

    logging.getLogger("rdml.doimanager").error("Something went wrong")

    (message,) = mailoutbox
    assert message.to == ["it@example.org"]
    assert "Something went wrong" in message.subject
