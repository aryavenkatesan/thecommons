from dataclasses import replace
from datetime import datetime

from django.test import SimpleTestCase, tag

from broadcast.adapters import _helpers as h
from broadcast.adapters import get_adapter
from broadcast.schema import CanonicalEvent

EVENT = CanonicalEvent(
    title="Jazz Night",
    description="Live jazz.",
    start_datetime=datetime(2026, 9, 12, 19, 30),
    end_datetime=datetime(2026, 9, 13, 0, 15),
    venue_name="Acme Hall",
    address_line1="1 Main St",
    city="Durham",
    zip="27701",
    locality=["durham"],
    categories=["music", "family-kids"],
    price="$12",
)


def _values(site_key: str, **changes) -> dict[str, str]:
    recipe = get_adapter(site_key).recipe(replace(EVENT, **changes))
    return {f["selector"]: f["value"] for f in recipe["fields"]}


@tag("fast")
class ShortenTest(SimpleTestCase):
    def test_cuts_at_a_word_within_the_limit(self):
        self.assertEqual(h.shorten("one two", 7), "one two")
        self.assertEqual(h.shorten("one two three", 9), "one two…")
        self.assertEqual(h.shorten("one two three", 8), "one two…")
        self.assertEqual(len(h.shorten("x" * 20, 8)), 8)


@tag("fast")
class DiscoverDurhamTest(SimpleTestCase):
    def test_values_match_the_form(self):
        values = _values("discover_durham", is_free=True)
        self.assertEqual(values["[name='100005']"], "569,564,561")
        self.assertEqual(values["[name='100002']"], "2026-09-12T19:30")
        self.assertEqual(values["[name='100003']"], "2026-09-13T00:15")

    def test_missing_end_is_left_for_the_person(self):
        self.assertEqual(_values("discover_durham", end_datetime=None)["[name='100003']"], "")


@tag("fast")
class SpectrumNewsTest(SimpleTestCase):
    def test_times_are_split_and_midnight_is_twelve(self):
        values = _values("spectrum_news")
        self.assertEqual(
            [values[f"#start{part}"] for part in ("hour", "min", "ampm")], ["7", "30", "PM"]
        )
        self.assertEqual(
            [values[f"#end{part}"] for part in ("hour", "min", "ampm")], ["12", "", "AM"]
        )
        self.assertEqual(values["#datepicker2"], "09/13/2026")

    def test_cost_range(self):
        for price, expected in [("$12", "$11-25"), ("80", "$75+"), ("free", "Free"), ("TBD", None)]:
            with self.subTest(price):
                self.assertEqual(_values("spectrum_news", price=price).get("#cost"), expected)

    def test_long_text_fits_but_an_address_is_never_cut(self):
        values = _values("spectrum_news", description="word " * 100, address_line1="9" * 33)
        self.assertLessEqual(len(values["#description"]), 300)
        self.assertEqual(values["#street"], "")

    def test_characters_the_form_deletes_are_replaced(self):
        values = _values(
            "spectrum_news", title="Café\u2019s \u201cBig\u201d Night", description="One.\nTwo."
        )
        self.assertEqual(values["#eventName"], 'Cafe\'s "Big" Night')
        self.assertEqual(values["#description"], "One. Two.")

    def test_unmatched_category_is_left_for_the_person(self):
        self.assertEqual(_values("spectrum_news", categories=["community"])["#eventType"], "")


@tag("fast")
class Fun4RaleighKidsTest(SimpleTestCase):
    def test_am_pm_is_chosen_before_the_time(self):
        selectors = list(_values("fun4raleighkids"))
        self.assertEqual(selectors[-4:], ["#endAM", "#end_12h", "#startPM", "#start_12h"])
        self.assertEqual(_values("fun4raleighkids")["#start_12h"], "07:30")

    def test_all_day_and_open_ended(self):
        self.assertEqual(list(_values("fun4raleighkids", all_day=True))[-1], "#allDayEvent")
        self.assertEqual(list(_values("fun4raleighkids", end_datetime=None))[-1], "#noendtime")
