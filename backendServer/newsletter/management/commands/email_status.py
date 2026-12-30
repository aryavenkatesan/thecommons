import requests
from django.core.management.base import BaseCommand
from django_celery_beat.models import PeriodicTask

from events.email_status import check_email, recent_events
from newsletter.email_service import profiles_missing_from_digest
from newsletter.models import NewsletterSubscriber


class Command(BaseCommand):
    help = "Report why digests may not be arriving. Read-only: sends nothing, lists no addresses."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Days of Brevo history to read.")

    def handle(self, *args, **options):
        status, detail = check_email()
        self.stdout.write(f"Brevo: {status} - {detail}")

        for frequency in ("WEEKLY", "MONTHLY"):
            count = NewsletterSubscriber.objects.filter(frequency=frequency, is_active=True).count()
            self.stdout.write(f"Active {frequency} subscribers: {count}")

        missing = len(profiles_missing_from_digest())
        self.stdout.write(f"Accounts that ask for a digest but aren't on the list: {missing}")

        for task in PeriodicTask.objects.filter(task__startswith="newsletter.").order_by("name"):
            self.stdout.write(
                f"Schedule {task.name}: enabled={task.enabled}, last run={task.last_run_at}, "
                f"runs={task.total_run_count}, task={task.task}"
            )

        try:
            by_type, reasons = recent_events(options["days"])
        except (requests.RequestException, ValueError) as exc:
            self.stdout.write(f"Brevo log: could not be read ({type(exc).__name__})")
            return
        self.stdout.write(f"Brevo log, last {options['days']} days: {dict(by_type) or 'no email'}")
        for reason, count in reasons.most_common(10):
            self.stdout.write(f"  {count}x {reason}")
