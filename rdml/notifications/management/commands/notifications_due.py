# SPDX-FileCopyrightText: Thomas Breitner
#
# SPDX-License-Identifier: EUPL-1.2

from django.core.management.base import BaseCommand, CommandError

from rdml.notifications import reminders
from rdml.notifications.models import NotificationSettings


class Command(BaseCommand):
    help = (
        "List the reminders to complete a record that are due now, and the resources with open items "
        "but no curator to remind. Sends nothing unless --send is given. The daily job does the same at 06:00 UTC."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--send",
            action="store_true",
            help="Send the reminders listed. Only while reminders are on (Notification settings).",
        )

    def handle(self, *args, send, **options):
        settings = NotificationSettings.load()
        if not settings.reminders_enabled:
            message = "Reminders are off: switch them on under Notification settings."
            if send:
                raise CommandError(message)
            self.stderr.write(self.style.WARNING(message))

        due, without_curators = reminders.due_reminders(settings=settings)
        for reminder in due:
            missing = ", ".join(str(check.label) for check in reminder.missing)
            curators = ", ".join(curator.address for curator in reminder.curators)
            self.stdout.write(
                f"{reminder.resource.title_en}: reminder {reminder.number} to {curators}. Open: {missing}"
            )
        for resource in without_curators:
            self.stdout.write(f"{resource.title_en}: no curator to remind.")
        self.stdout.write(f"{len(due)} reminders due, {len(without_curators)} resources without curators.")

        if send:
            for reminder in due:
                reminders.send(reminder, settings)
            self.stdout.write(self.style.SUCCESS(f"{len(due)} reminders queued for the task consumer."))
