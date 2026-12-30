"""Fun 4 Raleigh Kids: a public JEvents form, linked as "Submit" on the site."""

from broadcast.adapters import _helpers as h
from broadcast.adapters._generic import ExtensionOnlyAdapter
from broadcast.adapters.base import RecipeField
from broadcast.routing import Eligibility

# The form's option values. A category with no clear match is left out.
_CATEGORIES = {
    "family-kids": "17",  # Family Fun
    "music": "22",  # Shows & Concerts
}
_FREE = "366"


def _categories(ev) -> str:
    values = [_CATEGORIES[c] for c in ev.categories if c in _CATEGORIES]
    if ev.is_free:
        values.append(_FREE)
    return ",".join(values)


def _time_fields(prefix: str, dt) -> list[RecipeField]:
    """AM/PM goes first: the form works out the time it saves from whichever one
    is picked when the clock box changes."""
    label = prefix.capitalize()
    return [
        RecipeField(
            f"#{prefix}{dt:%p}", "radio", lambda ev: "true", required=True, label=f"{label} {dt:%p}"
        ),
        RecipeField(
            f"#{prefix}_12h",
            "text",
            lambda ev: f"{dt:%I:%M}",
            required=True,
            label=f"{label} time",
        ),
    ]


class Fun4RaleighKidsAdapter(ExtensionOnlyAdapter):
    key = "fun4raleighkids"
    name = "Fun 4 Raleigh Kids"
    submission_url = "https://fun4raleighkids.com/add-an-event/"
    eligibility = Eligibility(
        localities=frozenset({"raleigh", "wake", "cary", "triangle"}),
        categories=frozenset({"family-kids"}),
    )
    submit_selector = "a.toolbar[onclick*='icalevent.save']"
    ready_selector = "#title"
    captcha_hint = "Complete the captcha if one appears, then click Save & Close to submit."
    recipe_fields = [
        RecipeField("#title", "text", lambda ev: ev.title, required=True, label="Event Title"),
        RecipeField("#catid", "select_multi", _categories, required=True, label="Categories"),
        RecipeField(
            "#publish_up",
            "date",
            lambda ev: h.format_date(ev.start_datetime),
            required=True,
            label="Start date",
        ),
        RecipeField(
            "#publish_down",
            "date",
            lambda ev: h.format_date(ev.end_datetime or ev.start_datetime),
            required=True,
            label="End date",
        ),
        RecipeField(
            "#jevcontent",
            "textarea",
            lambda ev: ev.description,
            required=True,
            label="Event Description",
        ),
        RecipeField(
            "[name='location']",
            "text",
            lambda ev: f"{ev.venue_name}, {h.full_address(ev)}",
            required=True,
            label="Location",
        ),
        RecipeField("#jform_website", "text", lambda ev: ev.event_url, label="Website"),
        RecipeField("#jform_contactname", "text", lambda ev: ev.organizer_name, label="Contact"),
        RecipeField("#jform_email", "text", lambda ev: ev.contact_email, label="Contact Email"),
        RecipeField("#jform_phone", "text", lambda ev: ev.contact_phone, label="Contact Phone"),
        RecipeField(
            "#jform_cost", "text", lambda ev: "Free" if ev.is_free else ev.price, label="Cost"
        ),
        RecipeField(
            "#custom_anonusername",
            "text",
            lambda ev: ev.organizer_name,
            required=True,
            label="Your name",
        ),
        RecipeField(
            "#custom_anonemail",
            "text",
            lambda ev: ev.contact_email,
            required=True,
            label="Your email address",
        ),
    ]

    def recipe_field_specs(self, ev):
        if ev.all_day:
            times = [
                RecipeField("#allDayEvent", "checkbox", lambda ev: "true", label="All Day Event")
            ]
        elif ev.end_datetime:
            # End before start, so the form never sees an end earlier than its start.
            times = [
                *_time_fields("end", ev.end_datetime),
                *_time_fields("start", ev.start_datetime),
            ]
        else:
            times = [
                *_time_fields("start", ev.start_datetime),
                RecipeField("#noendtime", "checkbox", lambda ev: "true", label="No end time"),
            ]
        return [*self.recipe_fields, *times]
