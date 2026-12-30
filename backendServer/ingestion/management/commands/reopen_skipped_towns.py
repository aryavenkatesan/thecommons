import logging

from django.core.management.base import BaseCommand

from ingestion.models import StagedEvent
from ingestion.services import resolve_town

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Reopen StagedEvents skipped for having no matching Town (status=skipped_no_town) "
        "whose town, or whose source's default town, now resolves to a real Town row. "
        "Run this once after adding a Town, or after setting a source's default town: "
        "publish_all_approved doesn't retry skipped rows on its own. It flips them back "
        "to 'approved' for the next publish run to pick up."
    )

    def handle(self, *args, **options):
        candidates = list(
            StagedEvent.objects.filter(status="skipped_no_town").select_related(
                "raw_event__source__default_town"
            )
        )
        reopened = 0

        for staged in candidates:
            source = staged.raw_event.source if staged.raw_event else None
            if resolve_town(staged.town, source.default_town if source else None) is None:
                continue
            staged.status = "approved"
            staged.save(update_fields=["status"])
            reopened += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Reopened {reopened} of {len(candidates)} skipped_no_town rows "
                "now matching a Town."
            )
        )
