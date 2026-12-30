"""The page layout Patch moved to in late 2026, shared by every Patch city."""

from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, tag

from ingestion.scraping.scrapers.patchdurham import PatchdurhamScraper
from ingestion.scraping.scrapers.patchraleigh import PatchraleighScraper

# Trimmed from the real Raleigh page, 2026-12-30, plus one back-dated listing.
FIXTURE = Path(__file__).parent / "fixtures" / "patch_split_lists.html"


@tag("fast")
class PatchSplitListsTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(
            mock.patch(
                "ingestion.scraping.scrapers.patch.timezone.now",
                return_value=datetime(2026, 12, 30, 12, tzinfo=UTC),
            )
        )
        self.events = PatchraleighScraper().extract(FIXTURE.read_text(encoding="utf-8"))
        self.by_title = {event.title: event for event in self.events}

    def test_reads_both_lists_once_each_and_drops_past_events(self):
        self.assertEqual(
            sorted(self.by_title),
            [
                "CAP 8: Wakefield Home Meet- Polar Bear",
                "Free Wednesday Wine Tastings at St. Pierre",
                "Music For The Soul Fest",
                "Noon Year's Eve",
            ],
        )
        self.assertEqual(len(self.events), 4)

    def test_collected_listing_fields(self):
        event = self.by_title["Free Wednesday Wine Tastings at St. Pierre"]
        self.assertEqual(event.start, datetime(2026, 12, 30, 22, 30, tzinfo=UTC))
        self.assertEqual(
            event.location,
            "St. Pierre Wine Shop + Bar, 1101 East Whitaker Mill Road, Raleigh, NC",
        )
        self.assertTrue(event.source_url.startswith("https://trianglegrapevine.com/"))
        self.assertEqual(event.source_uid, "inventory-17766861")

    def test_venue_that_repeats_the_address_is_not_doubled(self):
        event = self.by_title["CAP 8: Wakefield Home Meet- Polar Bear"]
        self.assertEqual(event.location, "Raleigh, NC")

    def test_every_city_shares_the_extractor(self):
        durham = PatchdurhamScraper().extract(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(len(durham), 4)

    def test_an_unknown_layout_fails_instead_of_looking_empty(self):
        html = (
            '<script id="__NEXT_DATA__" type="application/json">'
            '{"props": {"pageProps": {"mainContent": {"somethingNew": []}}}}</script>'
        )
        with self.assertRaisesRegex(ValueError, "layout changed"):
            PatchraleighScraper().extract(html)
