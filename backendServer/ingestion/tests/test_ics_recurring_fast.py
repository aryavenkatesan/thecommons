from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, tag

from ingestion.importers.ics_importer import parse_ics
from ingestion.scraping.scrapers import get_scraper

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 30, 12, tzinfo=ET)


def _feed(*events: str) -> str:
    body = "".join(f"BEGIN:VEVENT\n{event}\nEND:VEVENT\n" for event in events)
    return f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:x\n{body}END:VCALENDAR\n".replace("\n", "\r\n")


@tag("fast")
class RecurringEventTests(SimpleTestCase):
    def _parse(self, *events):
        with mock.patch("ingestion.importers.ics_importer.timezone.now", return_value=NOW):
            return {e.source_uid: e for e in parse_ics(_feed(*events))}

    def test_series_that_began_in_the_past_lists_its_coming_dates(self):
        found = self._parse(
            "UID:mic\nSUMMARY:Open Mic\nDTSTART;TZID=America/New_York:20250120T200000\n"
            "DTEND;TZID=America/New_York:20250120T220000\nRRULE:FREQ=WEEKLY\n"
            "EXDATE;TZID=America/New_York:20270111T200000"
        )
        self.assertEqual(min(found), "mic#2027-01-04")
        self.assertNotIn("mic#2027-01-11", found)
        self.assertIn("mic#2027-01-18", found)
        self.assertEqual(found["mic#2027-01-04"].start, datetime(2027, 1, 4, 20, tzinfo=ET))

    def test_first_date_keeps_its_old_id(self):
        # It may already have been imported under that id.
        found = self._parse(
            "UID:new\nSUMMARY:Club\nDTSTART;TZID=America/New_York:20270105T190000\n"
            "RRULE:FREQ=WEEKLY;COUNT=2"
        )
        self.assertEqual(set(found), {"new", "new#2027-01-12"})

    def test_moving_one_date_does_not_change_its_id(self):
        series = (
            "UID:mic\nSUMMARY:Open Mic\nDTSTART;TZID=America/New_York:20250120T200000\n"
            "RRULE:FREQ=WEEKLY"
        )
        moved = (
            "UID:mic\nSUMMARY:Open Mic (moved)\nDTSTART;TZID=America/New_York:20270105T200000\n"
            "RECURRENCE-ID;TZID=America/New_York:20270104T200000"
        )
        self.assertEqual(
            self._parse(series, moved)["mic#2027-01-04"].start.date().isoformat(), "2027-01-05"
        )

    def test_single_events_are_not_limited_to_the_horizon(self):
        found = self._parse("UID:far\nSUMMARY:Gala\nDTSTART;TZID=America/New_York:20271001T190000")
        self.assertEqual(set(found), {"far"})


@tag("fast")
class SiteLayoutTests(SimpleTestCase):
    def test_month_calendars_also_read_next_month(self):
        self.assertEqual(
            get_scraper("visitpittsboro").more_urls(NOW),
            ["https://visitpittsboro.com/events/month/2027-01/"],
        )

    def _chapel_hill(self, html):
        return get_scraper("visitchapelhill").extract(html)

    def test_visit_chapel_hill_new_headings(self):
        html = (Path(__file__).parent / "fixtures" / "visitchapelhill.html").read_text()
        moved = html.replace("<h4>", '<h2 class="item-title">').replace("</h4>", "</h2>")
        with mock.patch(
            "ingestion.scraping.scrapers.visitchapelhill.timezone.now",
            return_value=datetime(2026, 7, 11, tzinfo=ET),
        ):
            self.assertEqual(self._chapel_hill(moved), self._chapel_hill(html))
            self.assertTrue(self._chapel_hill(moved))

    def test_visit_chapel_hill_unreadable_layout_is_a_failure(self):
        with self.assertRaisesRegex(ValueError, "layout changed"):
            self._chapel_hill('<div class="item" data-recid="1"><b>New design</b></div>')
