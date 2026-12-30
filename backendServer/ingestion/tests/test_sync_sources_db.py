"""Tests for `list_sources`, `sync_sources` and the catalog matching behind them."""

from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, tag
from django.utils import timezone

from events.models import Town
from ingestion.models import EventSource, SourceRun
from ingestion.scraping.scrapers import get_scraper
from ingestion.source_catalog import CATALOG, CatalogSource, find_existing

PROBE = "ingestion.management.commands.sync_sources.ProbeCommand._probe_source"
FEED = CatalogSource(
    name="Park", source_type="ics", ics_url="https://park.test/events/?ical=1", default_town="cary"
)
SCRAPED = CatalogSource(name="Plant", source_type="http", scraper_key="theplantnc")


def _row(**kwargs):
    defaults = {"name": "Row", "source_type": "ics", "url": "https://row.test/cal.ics"}
    return EventSource(**{**defaults, **kwargs})


@tag("fast")
class CatalogTests(SimpleTestCase):
    def test_every_entry_is_complete(self):
        for entry in CATALOG:
            with self.subTest(entry.name):
                self.assertTrue(entry.url.startswith("https://"))
                if entry.source_type != "ics":
                    self.assertEqual(get_scraper(entry.scraper_key).source_type, entry.source_type)

    def test_no_entry_matches_another(self):
        for entry in CATALOG:
            others = [
                _row(name=o.name, url=o.url, scraper_key=o.scraper_key)
                for o in CATALOG
                if o is not entry
            ]
            with self.subTest(entry.name):
                self.assertIsNone(find_existing(entry, others))

    def test_matches_the_same_feed_written_differently(self):
        for url in (
            "webcal://www.park.test/events?ical=1",
            "http://park.test/events/?ical=1",
            "https://park.test/another-page",
        ):
            with self.subTest(url):
                self.assertIsNotNone(find_existing(FEED, [_row(url=url)]))

    def test_matches_a_scraper_under_another_address(self):
        row = _row(source_type="http", scraper_key="theplantnc", url="https://moved.test/")
        self.assertIs(find_existing(SCRAPED, [row]), row)

    def test_calendars_on_a_shared_host_stay_separate(self):
        base = "https://calendar.google.com/calendar/ical/{}/public/basic.ics"
        entry = CatalogSource(name="A", source_type="ics", ics_url=base.format("a"))
        self.assertIsNone(find_existing(entry, [_row(url=base.format("b"))]))


@tag("db")
class SyncSourcesTests(TestCase):
    def setUp(self):
        Town.objects.get_or_create(slug="cary", defaults={"name": "Cary"})
        self.enterContext(
            mock.patch("ingestion.management.commands.sync_sources.CATALOG", [FEED, SCRAPED])
        )
        self.probe = self.enterContext(
            mock.patch(PROBE, return_value={"status": "ok", "item_count": 4, "error_message": ""})
        )

    def _run(self, *args):
        out = StringIO()
        call_command("sync_sources", *args, stdout=out)
        return out.getvalue()

    def test_plan_changes_nothing(self):
        dead = EventSource.objects.create(
            name="Dead", source_type="http", url="https://dead.test/", scraper_key="gone"
        )
        before = EventSource.objects.count()

        out = self._run()

        dead.refresh_from_db()
        self.assertTrue(dead.active)
        self.assertEqual(EventSource.objects.count(), before)
        self.probe.assert_not_called()
        self.assertIn("Would turn off", out)
        self.assertIn("Would check and add: Park", out)

    def test_apply_turns_off_dead_sources_and_keeps_their_history(self):
        dead = EventSource.objects.create(
            name="Dead", source_type="http", url="https://dead.test/", scraper_key="gone"
        )
        SourceRun.objects.create(source=dead, started_at=timezone.now(), status="refused")

        self._run("--apply")

        dead.refresh_from_db()
        self.assertFalse(dead.active)
        self.assertEqual(dead.runs.count(), 1)

    def test_apply_adds_in_batches_and_is_repeatable(self):
        self._run("--apply", "--batch", "1")
        park = EventSource.objects.get(name="Park")
        self.assertTrue(park.active)
        self.assertEqual(park.default_town.slug, "cary")
        self.assertFalse(EventSource.objects.filter(name="Plant").exists())

        self._run("--apply", "--batch", "1")
        self._run("--apply")
        self.assertEqual(EventSource.objects.filter(name="Park").count(), 1)
        self.assertEqual(EventSource.objects.get(name="Plant").url, SCRAPED.url)

    def test_unreachable_or_empty_source_is_not_added(self):
        for result in (
            {"status": "refused", "item_count": 0, "error_message": "non_2xx_status: 403"},
            {"status": "ok", "item_count": 0, "error_message": ""},
        ):
            with self.subTest(result["status"]):
                self.probe.return_value = result
                self.assertIn("Not added: Park", self._run("--apply"))
                self.assertFalse(EventSource.objects.filter(name="Park").exists())

    def test_a_failing_source_does_not_use_up_the_batch(self):
        ok = self.probe.return_value
        self.probe.side_effect = [{"status": "failed", "item_count": 0, "error_message": "x"}, ok]
        self._run("--apply", "--batch", "1")
        self.assertFalse(EventSource.objects.filter(name="Park").exists())
        self.assertTrue(EventSource.objects.get(name="Plant").active)

    def test_a_source_someone_turned_off_stays_off(self):
        row = EventSource.objects.create(
            name="Old park", source_type="ics", url="https://park.test/cal.ics", active=False
        )
        out = self._run("--apply")
        row.refresh_from_db()
        self.assertFalse(row.active)
        self.assertFalse(EventSource.objects.filter(name="Park").exists())
        self.assertIn("leaving it off", out)

    def test_unknown_town_stops_before_any_change(self):
        Town.objects.filter(slug="cary").delete()
        dead = EventSource.objects.create(
            name="Dead", source_type="http", url="https://dead.test/", scraper_key="gone"
        )
        with self.assertRaises(CommandError):
            self._run("--apply")
        dead.refresh_from_db()
        self.assertTrue(dead.active)


@tag("db")
class ListSourcesTests(TestCase):
    def _source(self, *, age_days=60, **kwargs):
        defaults = {"name": "Feed", "source_type": "ics", "url": "https://feed.test/cal.ics"}
        source = EventSource.objects.create(**{**defaults, **kwargs})
        EventSource.objects.filter(pk=source.pk).update(
            created_at=timezone.now() - timedelta(days=age_days)
        )
        return source

    def _run_row(self, source, *, days_ago, status="ok", **kwargs):
        SourceRun.objects.create(
            source=source,
            started_at=timezone.now() - timedelta(days=days_ago),
            status=status,
            **kwargs,
        )

    def _list(self):
        out = StringIO()
        call_command("list_sources", stdout=out)
        return out.getvalue()

    def test_healthy_source_is_not_flagged(self):
        self._run_row(self._source(), days_ago=1, items_new=2)
        self.assertNotIn("!", self._list())

    def test_flags_a_source_that_runs_fine_but_went_quiet(self):
        source = self._source()
        self._run_row(source, days_ago=40, items_new=9)
        self._run_row(source, days_ago=1, items_new=0)
        self.assertIn("! nothing new since", self._list())

    def test_flags_failures_despite_later_skips_and_probes(self):
        source = self._source()
        self._run_row(source, days_ago=5, items_new=9)
        self._run_row(source, days_ago=2, status="refused", error_message="empty_fetch: x")
        self._run_row(source, days_ago=1, status="skipped")
        self._run_row(source, days_ago=0, trigger="probe")
        self.assertIn("! last run refused: empty_fetch", self._list())

    def test_flags_missing_scrapers_and_repeated_addresses(self):
        self._source(age_days=0, source_type="http", scraper_key="gone")
        self._source(age_days=0, url="http://www.feed.test/cal.ics/")
        out = self._list()
        self.assertIn("scraper 'gone' no longer exists", out)
        self.assertEqual(out.count("! same address as source"), 2)

    def test_sources_that_are_off_or_never_polled_are_not_flagged(self):
        self._source(active=False)
        self._source(source_type="direct", url="https://thecommons.town/")
        self.assertNotIn("!", self._list())
