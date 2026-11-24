# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Huey tasks; executed by the consumer started with ``./manage.py run_huey``.

The consumer runs a single worker (``HUEY["consumer"]["workers"]``), so batch
runs never overlap; :py:func:`services.check_can_start` refuses to queue a
second one while one is active.
"""

from huey.contrib.djhuey import db_task, on_startup

from . import services


@db_task()
def run_datacite_batch(run_id):
    """Re-send the metadata of every DOI, see :py:func:`services.run_batch`."""
    services.run_batch(run_id)


@on_startup()
def fail_interrupted_runs():
    """A run still marked running when the consumer starts was cut off by its stop."""
    services.fail_interrupted_runs()


def enqueue_batch(run):
    """Queue ``run`` for the consumer and remember the task ID."""
    task = run_datacite_batch(str(run.pk))
    run.task_id = str(getattr(task, "id", "") or "")
    run.save(update_fields=["task_id", "updated"])
    return task
