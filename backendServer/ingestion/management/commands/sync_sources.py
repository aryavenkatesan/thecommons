"""Bring the live source list in line with `ingestion/source_catalog.py`.

Shows a plan by default; `--apply` carries it out:

  1. Turns off (never deletes) active sources whose scraper was removed from the code.
  2. Adds catalog sources that aren't live yet, at most `--batch` per run. Each is
     fetched from this machine first and kept only if events came back, so a site
     that blocks our server never becomes a permanently failing source.

A source that already exists is left exactly as it is, including one that somebody
turned off. Re-running is safe.

Run it in `scrape-worker`, the only container with a browser:

    docker compose -f docker-compose.yml exec scrape-worker python manage.py sync_sources
"""

from django.core.management.base import BaseCommand, CommandError

from events.models import Town
from ingestion.management.commands.list_sources import scraper_is_missing
from ingestion.management.commands.probe_sources import Command as ProbeCommand
from ingestion.models import EventSource
from ingestion.source_catalog import CATALOG, find_existing


class Command(BaseCommand):
    help = "Turn off dead sources and add missing ones. Shows a plan unless --apply is given."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Make the changes.")
        parser.add_argument(
            "--batch", type=int, default=3, help="Most sources to add in one run (default: 3)."
        )

    def handle(self, *args, **options):
        if options["batch"] < 0:
            raise CommandError("--batch can't be negative")
        make_changes = options["apply"]

        sources = list(EventSource.objects.order_by("-active", "id"))
        dead = [s for s in sources if s.active and scraper_is_missing(s)]
        missing = []
        for entry in CATALOG:
            existing = find_existing(entry, sources)
            if existing is None:
                missing.append(entry)
            else:
                state = "on" if existing.active else "turned off, leaving it off"
                self.stdout.write(
                    f"Already there: {entry.name} is source {existing.id} "
                    f"'{existing.name}' ({state})"
                )
        towns = self._towns(missing)

        for source in dead:
            self._turn_off(source, make_changes)

        # Counts sources added, not tried, so ones that keep failing can't use up
        # every batch and keep the rest of the list from ever being reached.
        room = options["batch"]
        for entry in missing:
            if not room:
                self.stdout.write(f"Left for the next batch: {entry.name}")
            elif not make_changes:
                self.stdout.write(f"Would check and add: {entry.name} ({entry.url})")
                room -= 1
            elif self._add(entry, towns.get(entry.default_town)):
                room -= 1

        if not make_changes:
            self.stdout.write("\nNothing was changed. Add --apply to make these changes.")

    def _turn_off(self, source, make_changes):
        if make_changes:
            source.active = False
            source.save(update_fields=["active", "updated_at"])
        verb = "Turned off" if make_changes else "Would turn off"
        self.stdout.write(
            self.style.WARNING(
                f"{verb}: [{source.id}] {source.name} "
                f"(scraper '{source.scraper_key}' no longer exists)"
            )
        )

    def _towns(self, entries) -> dict:
        """Resolve every default town before the first write, so a typo changes nothing."""
        slugs = {entry.default_town for entry in entries if entry.default_town}
        towns = {town.slug: town for town in Town.objects.filter(slug__in=slugs)}
        if unknown := slugs - towns.keys():
            raise CommandError(f"Unknown town in source_catalog.py: {', '.join(sorted(unknown))}")
        return towns

    def _add(self, entry, town) -> bool:
        # Inactive until the check passes: the nightly run could start mid-check.
        source = EventSource.objects.create(
            name=entry.name,
            source_type=entry.source_type,
            url=entry.url,
            scraper_key=entry.scraper_key,
            default_town=town,
            prompt_suffix=entry.prompt_suffix,
            active=False,
        )
        result = ProbeCommand()._probe_source(source)
        if result["status"] == "ok" and result["item_count"]:
            source.active = True
            source.save(update_fields=["active", "updated_at"])
            self.stdout.write(
                self.style.SUCCESS(
                    f"Added: [{source.id}] {source.name}, {result['item_count']} events found"
                )
            )
            return True
        source.delete()
        reason = result["error_message"] or "the page loaded but had no events"
        self.stdout.write(self.style.ERROR(f"Not added: {entry.name} ({reason.splitlines()[0]})"))
        return False
