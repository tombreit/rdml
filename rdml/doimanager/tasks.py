# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

"""Huey tasks; executed by the consumer started with ``./manage.py run_huey``."""

from huey.contrib.djhuey import db_task, lock_task

from . import services


@db_task()
@lock_task("datacite-batch-run")
def run_datacite_batch(run_id):
    """Re-send the metadata of every DOI, see :py:func:`services.run_batch`."""
    services.run_batch(run_id)


def enqueue_batch(run):
    """Queue ``run`` for the consumer and remember the task ID."""
    task = run_datacite_batch(str(run.pk))
    run.task_id = str(getattr(task, "id", "") or "")
    run.save(update_fields=["task_id", "updated"])
    return task
