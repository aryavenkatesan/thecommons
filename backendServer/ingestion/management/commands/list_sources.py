"""Read-only list of every event source and what is wrong with it.

    docker compose -f docker-compose.yml exec backend python manage.py list_sources

Exists because the monitor page is dev-only (`devtools` isn't installed in prod),
so nothing on the production server could answer "which sources are live, and which
have quietly stopped bringing in events?". Never writes.
"""

from collections import defaultdict
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Count, Max, Q
from django.utils import timezone

from ingestion.models import EventSource, SourceRun
from ingestion.scraping.scrapers import get_scraper
from ingestion.source_catalog import normalize_url

SCRAPER_TYPES = ("scraper", "http")
UNPOLLED_TYPES = ("direct", "email")


def scraper_is_missing(source: EventSource) -> bool:
    """True when the row points at a scraper that was deleted from the code."""
    return source.source_type in SCRAPER_TYPES and get_scraper(source.scraper_key) is None


class Command(BaseCommand):
    help = "List every event source with its last run and any problems. Read-only."

    def add_arguments(self, parser):
        parser.add_argument(
            "--quiet-days",
            type=int,
            default=21,
            help="Flag a source that has brought in nothing new for this many days (default: 21).",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        quiet_after = timedelta(days=options["quiet_days"])
        sources = list(
            EventSource.objects.select_related("default_town")
            .annotate(
                raw_total=Count("raw_events", distinct=True),
                last_import=Max("runs__started_at", filter=Q(runs__items_new__gt=0)),
            )
            .order_by("-active", "id")
        )
        last_runs = {
            run.source_id: run
            # Skipped runs say nothing about the site, and probes aren't imports.
            for run in SourceRun.objects.exclude(status="skipped")
            .exclude(trigger="probe")
            .order_by("source_id", "-started_at")
            .distinct("source_id")
        }
        ids_by_url = defaultdict(list)
        for source in sources:
            if source.active:
                ids_by_url[normalize_url(source.url)].append(source.id)

        flagged = 0
        for source in sources:
            run = last_runs.get(source.id)
            problems = self._problems(source, run, ids_by_url, now, quiet_after)
            flagged += bool(problems)
            self._print_source(source, run, problems)

        active = sum(source.active for source in sources)
        self.stdout.write(
            f"\n{len(sources)} sources, {active} active, {flagged} need attention. "
            "Nothing was changed."
        )

    def _problems(self, source, run, ids_by_url, now, quiet_after) -> list[str]:
        if not source.active or source.source_type in UNPOLLED_TYPES:
            return []

        problems = []
        if scraper_is_missing(source):
            problems.append(f"its scraper '{source.scraper_key}' no longer exists in the code")
        twins = [i for i in ids_by_url[normalize_url(source.url)] if i != source.id]
        if twins:
            problems.append(f"same address as source {', '.join(map(str, twins))}")
        if run is not None and run.status in ("failed", "refused"):
            detail = (run.error_message or run.error_class).splitlines()
            problems.append(f"last run {run.status}: {detail[0][:160] if detail else 'no detail'}")
        # Judged on run history, not raw events: `cleanup_old_events` deletes those
        # once they are past, so a healthy source can legitimately hold none.
        if now - (source.last_import or source.created_at) > quiet_after:
            problems.append(
                f"nothing new since {source.last_import:%Y-%m-%d}"
                if source.last_import
                else "has never brought in an event"
            )
        return problems

    def _print_source(self, source, run, problems):
        state = "on" if source.active else "off"
        line = f"[{source.id}] {source.name} ({source.source_type}, {state})"
        style = self.style.WARNING if problems else str
        self.stdout.write(style(line))
        self.stdout.write(f"    {source.url}")
        facts = []
        if source.scraper_key:
            facts.append(f"scraper {source.scraper_key}")
        if source.default_town:
            facts.append(f"default town {source.default_town.slug}")
        facts.append(
            f"last run {run.started_at:%Y-%m-%d} {run.status}, {run.items_new} new"
            if run
            else "never run"
        )
        facts.append(f"{source.raw_total} upcoming events held")
        self.stdout.write(f"    {'; '.join(facts)}")
        if source.blocked_reason:
            self.stdout.write(f"    known blocked: {source.blocked_reason}")
        for problem in problems:
            self.stdout.write(self.style.WARNING(f"    ! {problem}"))
