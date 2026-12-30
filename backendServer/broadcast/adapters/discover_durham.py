"""Discover Durham's public event form. Every field name is a number, so the
labels here come from the form's own headings."""

from broadcast.adapters import _helpers as h
from broadcast.adapters._generic import ExtensionOnlyAdapter
from broadcast.adapters.base import RecipeField
from broadcast.routing import Eligibility

_DESCRIPTION_MAX = 1500

# The form's option values. A category with no clear match is left out.
_CATEGORIES = {
    "music": "569",  # Music
    "arts": "574",  # Visual Arts
    "family-kids": "564",  # Kids
    "wellness": "575",  # Wellness/Hobby
    "food-drink": "560",  # Food & Drink
    "festival": "558",  # Festivals
    "market": "632",  # Shopping
    "literary": "566",  # Literary
    "community": "552",  # Community Events
    "nightlife": "571",  # Nightlife
    "education": "576",  # Workshops & Conferences
}
_FREE = "561"


def _field(name: str, kind: str, resolve, label: str, required=False, hint="") -> RecipeField:
    return RecipeField(f"[name='{name}']", kind, resolve, required, label, hint)


def _categories(ev) -> str:
    values = [_CATEGORIES[c] for c in ev.categories if c in _CATEGORIES]
    if ev.is_free:
        values.append(_FREE)
    return ",".join(values)


def _datetime(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M") if dt else ""


class DiscoverDurhamAdapter(ExtensionOnlyAdapter):
    key = "discover_durham"
    name = "Discover Durham"
    submission_url = "https://www.discoverdurham.com/events/submit/"
    eligibility = Eligibility(localities=frozenset({"durham"}), categories=frozenset())
    submit_selector = "#btnSubmit"
    ready_selector = "[name='100000']"
    captcha_hint = "Complete the reCAPTCHA if one appears, then submit."
    recipe_fields = [
        _field("100005", "select_multi", _categories, "Event Categories", required=True),
        _field("100000", "text", lambda ev: ev.title, "Event Name", required=True),
        _field("100002", "date", lambda ev: _datetime(ev.start_datetime), "From", required=True),
        _field("100003", "date", lambda ev: _datetime(ev.end_datetime), "To", required=True),
        _field(
            "5340",
            "textarea",
            lambda ev: h.shorten(ev.description, _DESCRIPTION_MAX),
            "Event Description",
            required=True,
            hint="They ask for no first person: no we, I or us.",
        ),
        _field("5349", "text", lambda ev: ev.venue_name, "Event Location", required=True),
        _field("5350", "text", lambda ev: ev.address_line1, "Event Address", required=True),
        _field("5351", "text", lambda ev: ev.city, "Event City", required=True),
        _field("7476", "text", lambda ev: ev.state, "Event State", required=True),
        _field("5352", "text", lambda ev: ev.zip, "Event Zip", required=True),
        _field("7479", "text", lambda ev: "Free" if ev.is_free else ev.price, "Event Admission"),
        _field("5347", "text", lambda ev: ev.organizer_name, "Event Contact Name"),
        _field("5348", "text", lambda ev: ev.contact_phone, "Event Contact Phone"),
        _field("7477", "text", lambda ev: ev.contact_email, "Event Email"),
        _field("5345", "text", lambda ev: ev.event_url, "Event URL", required=True),
        _field("5346", "text", lambda ev: ev.ticket_url, "Event Tickets URL"),
        _field("5341", "file", lambda ev: ev.image_url, "Event Image", required=True),
        _field("7594", "text", lambda ev: ev.contact_email, "Internal Contact Email"),
    ]

    def recipe_field_specs(self, ev):
        if not ev.all_day:
            return self.recipe_fields
        return [
            *self.recipe_fields,
            _field("100001", "checkbox", lambda ev: "true", "All Day Event"),
        ]
