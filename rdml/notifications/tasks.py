# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Huey tasks of the notifications; executed by the consumer (``./manage.py run_huey``)."""

from huey import crontab
from huey.contrib.djhuey import db_periodic_task, db_task, on_startup

from . import jobs, linkchecks, reminders, services

# Transient errors (mail server down, greylisting): three more attempts, 15 minutes apart.
RETRIES = 3
RETRY_DELAY = 15 * 60


@db_task(retries=RETRIES, retry_delay=RETRY_DELAY, context=True)
def deliver_notification(delivery_id, task=None):
    """Send one delivery, see :py:func:`services.deliver`."""
    services.deliver(delivery_id, final_attempt=task is None or task.retries == 0)


@db_task(retries=RETRIES, retry_delay=RETRY_DELAY, context=True)
def deliver_account_email(account_email_id, task=None):
    """Send one account email, see :py:func:`services.deliver_account_email`."""
    services.deliver_account_email(account_email_id, final_attempt=task is None or task.retries == 0)


@on_startup()
def requeue_pending_deliveries():
    """Deliveries and account emails still pending when the consumer starts were cut off or never queued."""
    services.requeue_pending()


@db_periodic_task(crontab(day_of_week="0", hour="5", minute="0"))
def purge_notifications():
    """Weekly (Sunday 05:00 UTC): delete notifications and account emails older than a year, see
    :py:func:`services.purge`."""
    services.purge()


@db_periodic_task(crontab(hour="6", minute="0"))
def send_due_reminders():
    """Daily (06:00 UTC, 07:00 in Berlin): reminders to complete a record, see :py:mod:`.reminders`."""
    reminders.send_due_reminders()


@db_periodic_task(crontab(hour="4", minute="0"))
def check_urls():
    """Daily (04:00 UTC): are the URLs of every resource reachable? See :py:mod:`.linkchecks`."""
    linkchecks.check_urls()


@db_periodic_task(crontab(hour="6", minute="0"))
def send_embargo_notices():
    """Daily (06:00 UTC): embargoes ending within 30 days, see :py:func:`.jobs.send_embargo_notices`."""
    jobs.send_embargo_notices()


@db_periodic_task(crontab(day_of_week="1", hour="6", minute="0"))
def send_no_curators():
    """Weekly (Monday 06:00 UTC): the resources without curators, see :py:func:`.jobs.send_no_curators`."""
    jobs.send_no_curators()
