"""Chatham Arts Council — Gravity Forms "Submit an event" form. Selectors read
from the live page; the numbers in them are the form's own field ids, so a
rebuilt form needs a new capture.

- Category is required, and most of its choices are the Council's own programs.
  We pick one only for festivals and leave the rest to the person submitting.
- "Your name" wants a person's first and last name, which an event doesn't carry.
- #input_72_35, a hidden "Phone" field, is a spam honeypot: never fill it.
- No captcha.
"""

import re

from broadcast.adapters import _helpers as h
from broadcast.adapters.base import RecipeField, SiteAdapter, TargetResult
from broadcast.routing import Eligibility

_CHATHAM_LOCALITIES = frozenset({"pittsboro", "chatham"})


def _end(ev):
    return ev.end_datetime or ev.start_datetime


def _category(ev) -> str:
    if "festival" not in ev.categories:
        return ""
    return "music-festival" if "music" in ev.categories else "arts-festival"


def _phone(ev) -> str:
    """The form's input mask blanks anything but (999) 999-9999."""
    digits = re.sub(r"\D", "", ev.contact_phone)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}" if len(digits) == 10 else ""


def _city(ev) -> str:
    return "Pittsboro" if "pittsboro" in ev.locality else ev.city


def _state(ev) -> str:
    # The dropdown lists full names, and this calendar only takes NC events.
    return "North Carolina" if ev.state.upper() in ("NC", "NORTH CAROLINA") else ""


def _time_fields(prefix: str, label: str, when) -> list[RecipeField]:
    """Hour, minute and AM/PM are three separate controls."""
    return [
        RecipeField(
            f"{prefix}_1", "text", lambda ev: str(when(ev).hour % 12 or 12), label=f"{label} hour"
        ),
        RecipeField(
            f"{prefix}_2", "text", lambda ev: f"{when(ev).minute:02d}", label=f"{label} minutes"
        ),
        RecipeField(
            f"{prefix}_3",
            "select",
            lambda ev: "am" if when(ev).hour < 12 else "pm",
            label=f"{label} AM/PM",
        ),
    ]


_PLAIN_FIELDS = [
    RecipeField("#input_72_1", "text", lambda ev: ev.title, required=True, label="Event title"),
    RecipeField(
        "#input_72_2", "textarea", lambda ev: ev.description, required=True, label="Description"
    ),
    RecipeField("#input_72_15", "text", lambda ev: "0" if ev.is_free else ev.price, label="Cost"),
    RecipeField(
        "#input_72_14", "text", lambda ev: ev.event_url or ev.ticket_url, label="Event website"
    ),
    RecipeField(
        "#input_72_3",
        "date",
        lambda ev: h.format_date(ev.start_datetime),
        required=True,
        label="Start date",
    ),
    RecipeField("#input_72_5", "date", lambda ev: h.format_date(_end(ev)), label="End date"),
    RecipeField("#input_72_8", "text", lambda ev: ev.venue_name, required=True, label="Venue name"),
    RecipeField("#input_72_9_1", "text", lambda ev: ev.address_line1, label="Street address"),
    RecipeField("#input_72_9_3", "text", _city, label="City"),
    RecipeField("#input_72_9_4", "select", _state, label="State"),
    RecipeField("#input_72_9_5", "text", lambda ev: ev.zip, label="ZIP code"),
    RecipeField(
        "#input_72_10", "text", lambda ev: ev.organizer_name, required=True, label="Organizer"
    ),
    RecipeField("#input_72_11", "text", lambda ev: ev.contact_email, label="Organizer email"),
    RecipeField("#input_72_12", "text", _phone, label="Organizer phone"),
    RecipeField(
        "#input_72_20", "text", lambda ev: ev.contact_email, required=True, label="Your email"
    ),
    RecipeField("#input_72_21", "text", _phone, label="Your phone"),
]


def _by_hand(selector: str, label: str, hint: str) -> RecipeField:
    return RecipeField(
        selector, "manual_widget", lambda ev: "", required=True, label=label, hint=hint
    )


def _checkbox(selector: str, label: str) -> RecipeField:
    return RecipeField(selector, "checkbox", lambda ev: "true", recipe_only=True, label=label)


class ChathamArtsAdapter(SiteAdapter):
    key = "chatham_arts"
    name = "Chatham Arts Council"
    submission_url = "https://www.chathamartscouncil.org/submit-an-event/"
    requires_auth = False
    # arts/literary only — "don't submit a non-art event to an arts calendar"
    eligibility = Eligibility(
        localities=_CHATHAM_LOCALITIES,
        categories=frozenset({"arts", "literary"}),
    )
    recipe_fields = _PLAIN_FIELDS
    captcha_hint = ""
    submit_selector = "#gform_submit_button_72"

    def recipe_field_specs(self, ev):
        """The plain fields, plus the ones that depend on the event."""
        specs = list(_PLAIN_FIELDS)
        if ev.all_day:
            specs.append(_checkbox("#choice_72_7_1", "All-day event"))
        else:
            specs += _time_fields("#input_72_4", "Start", lambda ev: ev.start_datetime)
            if ev.end_datetime:
                specs += _time_fields("#input_72_6", "End", _end)
        if "family-kids" in ev.categories:
            specs.append(_checkbox("#choice_72_17_2", "Kid-friendly"))
        if _CHATHAM_LOCALITIES.intersection(ev.locality):
            specs.append(_checkbox("#choice_72_17_3", "In Chatham County"))
        if ev.image_url:
            specs.append(
                RecipeField(
                    "#input_72_18",
                    "file",
                    lambda ev: ev.image_url,
                    recipe_only=True,
                    label="Image or flyer",
                    hint="JPG, PNG or PDF, up to 5 MB",
                )
            )
        if _category(ev):
            specs.append(
                RecipeField("#input_72_16", "select", _category, required=True, label="Category")
            )
        else:
            specs.append(_by_hand("#input_72_16", "Category", "pick the closest match"))
        specs.append(_by_hand("#input_72_19_3", "Your first name", "the person submitting"))
        specs.append(_by_hand("#input_72_19_6", "Your last name", "the person submitting"))
        return specs

    def fill_and_submit(self, page, ev, ctx):
        """Required answers only a person has, so the server never submits this."""
        return TargetResult(
            status="needs_manual",
            error="category and submitter name need a person; fill it with the extension",
        )
