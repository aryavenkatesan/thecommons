from django.core.management.base import BaseCommand

from newsletter.email_service import profiles_missing_from_digest
from newsletter.models import NewsletterSubscriber


class Command(BaseCommand):
    help = (
        "Add accounts whose profile asks for a digest but who have no subscriber row. "
        "Shows the counts only, unless --apply is given. Sends nothing itself, but the "
        "accounts it adds get the next scheduled digest. Signups from 2026-05-13 to "
        "2026-06-06 were set to WEEKLY without being asked, so get a decision first."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Create the missing rows.")

    def handle(self, *args, **options):
        missing = profiles_missing_from_digest()
        for frequency in ("WEEKLY", "MONTHLY"):
            count = sum(1 for _, wanted in missing if wanted == frequency)
            self.stdout.write(f"{frequency} accounts missing from the list: {count}")

        if not options["apply"]:
            self.stdout.write("Nothing changed. Re-run with --apply to add them.")
            return
        NewsletterSubscriber.objects.bulk_create(
            [NewsletterSubscriber(email=email, frequency=wanted) for email, wanted in missing],
            ignore_conflicts=True,
        )
        self.stdout.write(self.style.SUCCESS(f"Added {len(missing)} subscribers."))
