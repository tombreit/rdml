# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from rdml.doimanager import services


class Command(BaseCommand):
    help = (
        "Re-send the metadata of every DOI to DataCite, without changing DOI states. "
        "Only reports what would change unless --live is given. Same as the batch update in the admin."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--live",
            action="store_true",
            help="Send changed metadata to DataCite. Without it, nothing is sent (dry run).",
        )
        parser.add_argument(
            "--queue",
            action="store_true",
            help="Queue the run for the Huey consumer instead of running it in this process.",
        )
        parser.add_argument(
            "--user",
            help="Login (email) of the user the run is recorded for in the audit logs.",
        )

    def handle(self, *args, live, queue, user, **options):
        actor = None
        if user:
            User = get_user_model()
            try:
                actor = User.objects.get(**{User.USERNAME_FIELD: user})
            except User.DoesNotExist:
                raise CommandError(f"No user '{user}'.") from None

        errors, warnings = services.check_can_start()
        for warning in warnings:
            self.stderr.write(self.style.WARNING(warning))
        if errors:
            raise CommandError("\n".join(errors))

        run = services.create_run(actor=actor, dry_run=not live)
        if queue:
            from rdml.doimanager.tasks import enqueue_batch

            enqueue_batch(run)
            self.stdout.write(self.style.SUCCESS(f"{run} queued (ID {run.pk})."))
            return

        run = services.run_batch(run.pk)
        self.stdout.write(services.render_log(run))
        if run.status == run.Status.FAILED:
            raise CommandError(f"{run}.")
