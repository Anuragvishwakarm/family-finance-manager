from datetime import date

from django.core.management.base import BaseCommand

from apps.notifications.jobs import run_all


class Command(BaseCommand):
    help = "Run the nightly reminders job now (normally Celery Beat runs it at 00:30 IST)."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Pretend today is this day (YYYY-MM-DD), for testing.")

    def handle(self, *args, **options):
        today = date.fromisoformat(options["date"]) if options.get("date") else None
        result = run_all(today)
        self.stdout.write(f"Done: {result['households']} households, {result['failed']} failed.")
