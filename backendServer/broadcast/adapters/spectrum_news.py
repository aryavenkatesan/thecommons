"""Spectrum News 1 community calendar for Central NC, a public form."""

import unicodedata

from broadcast.adapters import _helpers as h
from broadcast.adapters._generic import ExtensionOnlyAdapter
from broadcast.adapters.base import RecipeField
from broadcast.routing import TRIANGLE, Eligibility

# The form takes one type, so the first of the event's categories listed here
# wins. A category with no clear match is left out and the person picks.
_EVENT_TYPES = {
    "music": "event-types:music",
    "arts": "event-types:arts-crafts",
    "family-kids": "event-types:family-event",
    "wellness": "event-types:health-fitness",
    "festival": "event-types:festival",
    "literary": "event-types:reading",
    "nightlife": "event-types:evening-out",
    "education": "event-types:educational-event",
}

# (highest price, option value)
_COST_RANGES = [(10, "$1-10"), (25, "$11-25"), (50, "$26-50"), (75, "$50-75")]


_PUNCTUATION = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."}
)


def _plain(text: str) -> str:
    """The form silently deletes line breaks and anything outside plain ASCII,
    which would run words together, so swap in the nearest plain equivalent."""
    text = unicodedata.normalize("NFKD", text.translate(_PUNCTUATION))
    return " ".join(text.encode("ascii", "ignore").decode().split())


def _fit(text: str, limit: int) -> str:
    text = _plain(text)
    # The ellipsis becomes three dots, two characters longer.
    return text if len(text) <= limit else _plain(h.shorten(text, limit - 2))


def _event_type(ev) -> str:
    return next((_EVENT_TYPES[c] for c in ev.categories if c in _EVENT_TYPES), "")


def _cost_range(ev) -> str:
    cost = h.format_cost(ev.is_free, ev.price)
    if cost == "0":
        return "Free"
    try:
        price = float(cost)
    except ValueError:
        return ""
    return next((option for highest, option in _COST_RANGES if price <= highest), "$75+")


def _time_fields(prefix: str, when: str) -> list[RecipeField]:
    """Hour, minute and AM/PM dropdowns. Minutes only offer 00 and 30."""

    def at(ev):
        return ev.start_datetime if prefix == "start" else ev.end_datetime

    def minute(ev) -> str:
        return f"{at(ev).minute:02d}" if at(ev).minute in (0, 30) else ""

    return [
        RecipeField(
            f"#{prefix}hour",
            "select",
            lambda ev: str(at(ev).hour % 12 or 12),
            required=True,
            label=f"{when} hour",
        ),
        RecipeField(
            f"#{prefix}min",
            "select",
            minute,
            required=True,
            label=f"{when} minutes",
            hint="The form only offers 00 and 30.",
        ),
        RecipeField(
            f"#{prefix}ampm",
            "select",
            lambda ev: f"{at(ev):%p}",
            required=True,
            label=f"{when} AM or PM",
        ),
    ]


class SpectrumNewsAdapter(ExtensionOnlyAdapter):
    key = "spectrum_news"
    name = "Spectrum News 1"
    submission_url = "https://spectrumlocalnews.com/nc/triangle-sandhills/submit-event"
    eligibility = Eligibility(localities=TRIANGLE, categories=frozenset())
    submit_selector = "#submit"
    ready_selector = "#eventName"
    captcha_hint = "Complete the reCAPTCHA, then submit."
    recipe_fields = [
        RecipeField(
            "#eventName", "text", lambda ev: _fit(ev.title, 65), required=True, label="Name"
        ),
        RecipeField("#eventUrl", "text", lambda ev: ev.event_url, label="Event URL"),
        RecipeField(
            "#location",
            "select",
            lambda ev: "regions:nc/triangle-sandhills",
            required=True,
            label="Neighborhood",
        ),
        RecipeField("#eventType", "select", _event_type, required=True, label="Event Type"),
        RecipeField(
            "#datepicker1",
            "date",
            lambda ev: h.format_date(ev.start_datetime),
            required=True,
            label="Start date",
        ),
        RecipeField(
            "#datepicker2",
            "date",
            lambda ev: h.format_date(ev.end_datetime or ev.start_datetime),
            required=True,
            label="End date",
        ),
        RecipeField(
            "#costDefined", "text", lambda ev: "Free" if ev.is_free else ev.price, label="Cost"
        ),
        RecipeField("#cost", "select", _cost_range, label="Cost range"),
        RecipeField(
            "#description",
            "textarea",
            lambda ev: _fit(ev.description, 300),
            required=True,
            label="Event Description",
            hint="Shortened to the form's 300 characters.",
        ),
        RecipeField(
            "#venueName",
            "text",
            lambda ev: _fit(ev.venue_name, 65),
            required=True,
            label="Venue Name",
        ),
        # An address over the limit is left for the person: a cut one is wrong.
        RecipeField(
            "#street",
            "text",
            lambda ev: s if len(s := _plain(ev.address_line1)) <= 32 else "",
            required=True,
            label="Venue Street",
            hint="The form allows 32 characters.",
        ),
        RecipeField("#city", "text", lambda ev: ev.city, required=True, label="Venue City"),
        RecipeField("#state", "select", lambda ev: ev.state, label="State"),
        RecipeField("#zipcode", "text", lambda ev: ev.zip, label="Zip Code"),
        RecipeField("#name", "text", lambda ev: _plain(ev.organizer_name), label="Contact Name"),
        RecipeField("#email", "text", lambda ev: ev.contact_email, label="Contact Email"),
        RecipeField("#phoneNumber", "text", lambda ev: ev.contact_phone, label="Contact Phone"),
    ]

    def recipe_field_specs(self, ev):
        if ev.all_day:
            by_hand = "The form has no all-day choice."
            times = [
                RecipeField(
                    "#starthour", "manual_widget", lambda ev: "", label="Times", hint=by_hand
                )
            ]
        else:
            times = _time_fields("start", "Start")
            if ev.end_datetime:
                times += _time_fields("end", "End")
            else:
                times.append(
                    RecipeField(
                        "#endhour",
                        "manual_widget",
                        lambda ev: "",
                        label="End time",
                        hint="The event has no end time.",
                    )
                )
        return [*self.recipe_fields, *times]
