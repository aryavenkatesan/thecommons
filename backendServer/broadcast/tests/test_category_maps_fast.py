"""Category terms have to exist verbatim on the target site.

The extension only selects a term on an exact (or, since suite 46.1, prefix)
label match against the destination's real vocabulary — a plausible-but-wrong
term fails silently: no error, no category, nothing in the log. These tests
pin every mapped term against a snapshot of each site's real vocabulary, so
the next edit that guesses a label fails here instead of on a live calendar.

Where each vocabulary comes from:
- Triangle Weekender: ten terms, published at
  /wp-json/tribe/events/v1/categories. The form asks for one.
- ABC11: Trumba react-select Category box, a fixed 17-option vocabulary that
  renders in full (read 2026-08-03) — `[...document.querySelectorAll("[class*='__option']")]
  .map(o => o.textContent)`.
"""

import unittest

from django.test import tag

from broadcast.adapters.abc11_community import _CAT_MAP, _cat_terms
from broadcast.adapters.triangle_weekender import _WK_CATEGORY_MAP, _wk_category

# Note: routing.CATEGORIES is the eligibility-routing vocabulary (11 slugs) and
# is intentionally narrower than the category slugs adapters may map from —
# events.Category is a free-form DB table, so slugs like "sports"/"film"/
# "dance"/"comedy"/"theatre" are legitimate even though routing doesn't use
# them for eligibility. These tests only pin map *values* against each site's
# real vocabulary, not map *keys* against routing.CATEGORIES.

_WEEKENDER_VOCABULARY = frozenset(
    {
        "Arts, Theater & Film",
        "Community & Causes",
        "Family & Kids",
        "Festivals & Holidays",
        "Food & Drink",
        "Live Music",
        "Markets & Shopping",
        "Nightlife & Social",
        "Outdoors & Fitness",
        "Talks & Learning",
    }
)

# The complete ABC11 category vocabulary (17 options), verified live
# 2026-08-03 against the rendered react-select menu.
_ABC11_VOCABULARY = frozenset(
    {
        "Art / Photography / Crafts",
        "Community Events / Volunteerism",
        "Conferences",
        "Festivals / Parades",
        "Food and Beverage / Farmer's Market",
        "Fundraisers",
        "Galas / Banquets / Luncheons",
        "Job Fairs / Employment",
        "Meetings / Hearings",
        "Museum / Exhibitions",
        "Reunions",
        "Runs / Walks / Marathons",
        "School / Education",
        "Sports and Recreation",
        "Theater / Concerts",
        "Yard Sales / Garage Sales / Auctions",
        "Misc.",
    }
)


class _Ev:
    def __init__(self, *categories):
        self.categories = list(categories)


@tag("fast")
class TriangleWeekenderCategoryMapTests(unittest.TestCase):
    def test_every_mapped_label_picks_exactly_one_real_term(self):
        for slug, label in _WK_CATEGORY_MAP.items():
            matches = [term for term in _WEEKENDER_VOCABULARY if term.startswith(label)]
            self.assertEqual(len(matches), 1, f"{slug!r} maps to {label!r}, matching {matches}")

    def test_sends_one_term_without_a_comma(self):
        # The extension reads a comma as the start of a second term.
        for label in _WK_CATEGORY_MAP.values():
            self.assertNotIn(",", label)

    def test_picks_what_the_event_is_over_a_broad_label(self):
        self.assertEqual(_wk_category(_Ev("arts", "food-drink", "music")), "Live Music")
        self.assertEqual(
            _wk_category(_Ev("nightlife", "community", "festival")), "Festivals & Holidays"
        )

    def test_unmapped_slugs_send_nothing(self):
        self.assertEqual(_wk_category(_Ev("not-a-real-slug")), "")


@tag("fast")
class Abc11CategoryMapTests(unittest.TestCase):
    def test_every_mapped_label_exists_in_the_real_vocabulary(self):
        for slug, label in _CAT_MAP.items():
            self.assertIn(
                label,
                _ABC11_VOCABULARY,
                f"{slug!r} maps to {label!r}, which is not a real ABC11 category "
                "— re-verify the live react-select menu before changing this map.",
            )

    def test_never_falls_back_to_misc(self):
        # A wrong category is worse than none — adapters never invent content.
        self.assertNotIn("Misc.", _CAT_MAP.values())

    def test_known_unmapped_slugs_are_intentionally_left_out(self):
        # No defensible ABC11 match exists for these — confirms the omission
        # is deliberate, not a regression.
        for slug in ("family-kids", "literary", "nightlife", "wellness", "film"):
            self.assertNotIn(slug, _CAT_MAP)

    def test_cat_terms_dedupes_collapsed_labels(self):
        # music/dance/comedy/theatre all collapse to "Theater / Concerts".
        class _Ev:
            categories = ["music", "dance", "comedy", "theatre"]

        self.assertEqual(_cat_terms(_Ev()), "Theater / Concerts")

    def test_cat_terms_skips_unmapped_slugs(self):
        class _Ev:
            categories = ["wellness", "arts"]

        self.assertEqual(_cat_terms(_Ev()), "Art / Photography / Crafts")
