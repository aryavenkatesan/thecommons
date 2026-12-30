"""The Triangle Weekender — Tribe Events / "The Events Calendar" community
add form (WordPress). Selectors verified against a captured form dump
(capture_broadcast_form triangle_weekender).

Form notes from the capture:
- Required fields: post_title, post_content, EventURL, and the terms checkbox.
- Venue and Organizer are select2 "Create or Find" widgets: we type the name,
  reuse an existing entry on a close string match, otherwise pick "Create".
  Detail inputs (address/email/…) only populate when we create a new entry.
- Categories are a select2 dropdown of ten terms loaded with a POST. The form
  asks for the one that fits best, so we send one.
- Tags are a free-form site vocabulary and can't be matched reliably, so we
  don't attempt them. The venue's city decides which town page an event is on.
- A newsletter popup is scheduled to appear after a delay and can cover the
  submit button; we dismiss it before submitting.
- A Cloudflare Turnstile check sits above the terms, for a person to pass.
"""

import re

from broadcast.adapters import _helpers as h
from broadcast.adapters.base import RecipeField, SiteAdapter, TargetResult
from broadcast.routing import TRIANGLE, Eligibility

# Locality slugs that are county/region-level only — not useful as a city name.
_REGION_ONLY_SLUGS = frozenset({"wake", "chatham", "triangle"})

# Our category slugs to the site's own list, which it publishes at
# /wp-json/tribe/events/v1/categories. Only one is sent, so order matters: what
# an event is comes before who it's for, and the broad catch-alls are last. The
# extension splits values on commas and accepts a prefix, so "Arts" stands for
# "Arts, Theater & Film".
_WK_CATEGORY_MAP: dict[str, str] = {
    "festival": "Festivals & Holidays",
    "market": "Markets & Shopping",
    "music": "Live Music",
    "literary": "Talks & Learning",
    "education": "Talks & Learning",
    "food-drink": "Food & Drink",
    "wellness": "Outdoors & Fitness",
    "family-kids": "Family & Kids",
    "arts": "Arts",
    "nightlife": "Nightlife & Social",
    "community": "Community & Causes",
}


def _wk_category(ev) -> str:
    """The one term that fits best; empty string if none map."""
    return next((term for slug, term in _WK_CATEGORY_MAP.items() if slug in ev.categories), "")


def _city(ev) -> str:
    """Derive a human-readable city from locality tags, mirroring
    triangle_on_the_cheap._city.  Skips county/region-only slugs
    (wake, chatham, triangle) and falls back to ev.city."""
    for loc in ev.locality:
        if loc not in _REGION_ONLY_SLUGS:
            return loc.replace("-", " ").title()
    return ev.city


def _wk_date(dt) -> str:
    return f"{dt.month}/{dt.day}/{dt.year}"  # matches the datepicker's n/j/Y


def _wk_time(dt) -> str:
    return h.format_time(dt).lower()  # e.g. "7:00 pm"


def _end(ev):
    return ev.end_datetime or ev.start_datetime


# Plain fillable fields. Times, select2 widgets, image and terms are
# event-dependent or non-fillable — see recipe_field_specs().
_PLAIN_FIELDS = [
    RecipeField("#post_title", "text", lambda ev: ev.title, required=True, label="Event title"),
    RecipeField(
        "#post_content", "textarea", lambda ev: ev.description, required=True, label="Description"
    ),
    RecipeField(
        "#EventStartDate",
        "date",
        lambda ev: _wk_date(ev.start_datetime),
        required=True,
        label="Start date",
    ),
    RecipeField("#EventEndDate", "date", lambda ev: _wk_date(_end(ev)), label="End date"),
    RecipeField("#EventURL", "text", lambda ev: ev.event_url, required=True, label="Event URL"),
    RecipeField("#EventCost", "text", lambda ev: h.format_cost(ev.is_free, ev.price), label="Cost"),
]


class TriangleWeekenderAdapter(SiteAdapter):
    key = "triangle_weekender"
    name = "The Triangle Weekender"
    submission_url = "https://thetriangleweekender.com/events/community/add/"
    requires_auth = False
    eligibility = Eligibility(localities=TRIANGLE, categories=frozenset())
    recipe_fields = _PLAIN_FIELDS
    captcha_hint = "Cloudflare check — complete it if it asks, then click Submit."
    submit_selector = "#post"

    def recipe_field_specs(self, ev):
        """Plain fields + event-dependent widgets. Times only when not all_day;
        venue/organizer select2, image and terms are recipe_only
        (driven imperatively below on the server path)."""
        specs = list(_PLAIN_FIELDS)
        if not ev.all_day:
            specs += [
                RecipeField(
                    "#EventStartTime",
                    "time",
                    lambda ev: _wk_time(ev.start_datetime),
                    label="Start time",
                ),
                RecipeField(
                    "#EventEndTime", "time", lambda ev: _wk_time(_end(ev)), label="End time"
                ),
            ]
        if ev.venue_name:
            specs.append(
                RecipeField(
                    "#saved_tribe_venue",
                    "select2",
                    lambda ev: ev.venue_name,
                    recipe_only=True,
                    label="Venue",
                    hint="pick the match or choose Create",
                )
            )
            # Venue detail inputs — exported so the extension pre-fills them when
            # the user chooses "Create" (existing venues self-populate). Selectors
            # verified in broadcast/captures/triangle_weekender.html. City maps
            # from our locality; website maps from event_url.
            _venue_create_hint = "only applies if you choose Create above"
            specs += [
                RecipeField(
                    "input[name='venue[Address][]']",
                    "text",
                    lambda ev: ev.address_line1,
                    recipe_only=True,
                    label="Venue address",
                    hint=_venue_create_hint,
                ),
                RecipeField(
                    "input[name='venue[City][]']",
                    "text",
                    _city,
                    recipe_only=True,
                    label="Venue city",
                    hint=_venue_create_hint,
                ),
                RecipeField(
                    "#StateProvinceText",
                    "text",
                    lambda ev: ev.state,
                    recipe_only=True,
                    label="Venue state",
                    hint=_venue_create_hint,
                ),
                RecipeField(
                    "#EventZip",
                    "text",
                    lambda ev: ev.zip,
                    recipe_only=True,
                    label="Venue ZIP",
                    hint=_venue_create_hint,
                ),
                RecipeField(
                    "input[name='venue[URL][]']",
                    "text",
                    lambda ev: ev.event_url,
                    recipe_only=True,
                    label="Venue website",
                    hint=_venue_create_hint,
                ),
            ]
        if ev.organizer_name:
            specs.append(
                RecipeField(
                    "#saved_tribe_organizer",
                    "select2",
                    lambda ev: ev.organizer_name,
                    recipe_only=True,
                    label="Organizer",
                    hint="pick the match or choose Create",
                )
            )
            # Organizer detail inputs — exported so the extension pre-fills the
            # contact email/phone when the user chooses "Create" above.
            specs += [
                RecipeField(
                    "#organizer-email",
                    "text",
                    lambda ev: ev.contact_email,
                    recipe_only=True,
                    label="Organizer email",
                    hint="only applies if you choose Create above",
                ),
                RecipeField(
                    "#organizer-phone",
                    "text",
                    lambda ev: ev.contact_phone,
                    recipe_only=True,
                    label="Organizer phone",
                    hint="only applies if you choose Create above",
                ),
            ]
        # Categories — AJAX select2 multi (tax_input[tribe_events_cat][]). The
        # selector targets the hidden <select> whose next sibling is the visible
        # select2 container. Only emitted when ev.categories contains known slugs.
        specs.append(
            RecipeField(
                "select[name='tax_input[tribe_events_cat][]']",
                "select2_multi",
                _wk_category,
                recipe_only=True,
                label="Event categories",
                hint="select2 dropdown — extension matches each term against the full "
                "rendered list and reports any it can't find",
            )
        )
        if ev.image_url:
            specs.append(
                RecipeField(
                    "#event_image",
                    "file",
                    lambda ev: ev.image_url,
                    recipe_only=True,
                    label="Event image",
                    hint="auto-uploaded by the extension; falls back to manual highlight if needed",
                )
            )
        specs.append(
            RecipeField(
                "#terms",
                "terms",
                lambda ev: "true",
                required=True,
                recipe_only=True,
                label="Accept community terms",
            )
        )
        return specs

    def fill_and_submit(self, page, ev, ctx):  # noqa: C901  # Playwright form fill; complexity is inherent
        page.goto(self.submission_url, timeout=ctx.timeout_ms)
        page.wait_for_load_state("domcontentloaded", timeout=ctx.timeout_ms)
        h.dismiss_consent(page)

        if h.has_captcha(page):
            return TargetResult(
                status="needs_manual",
                error="captcha/bot-check present",
                screenshot_path=h.take_screenshot(page, ctx, self.key),
            )

        specs = self.recipe_field_specs(ev)
        missing = h.apply_specs(page, specs, ev, ctx.timeout_ms)
        if missing:
            return TargetResult(
                status="needs_manual",
                error="required fields unfilled: " + "; ".join(missing),
                screenshot_path=h.take_screenshot(page, ctx, self.key),
            )

        # The timepicker leaves its dropdown open, which would intercept the next
        # click — close it before driving the venue/organizer select2 widgets.
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass

        # Venue: reuse an existing venue on a close match, else create. Only fill
        # detail fields when we created a new one (existing venues self-populate).
        # City is derived from our locality tag; the website maps from event_url
        # (Venue URL field, id=EventWebsite name=venue[URL][] — verified in the
        # committed capture broadcast/captures/triangle_weekender.html).
        if ev.venue_name:
            if _select2_match_or_create(page, "saved_tribe_venue", ev.venue_name) == "created":
                for selector, value in [
                    ("input[name='venue[Address][]']", ev.address_line1),
                    ("input[name='venue[City][]']", _city(ev)),
                    ("#StateProvinceText", ev.state),
                    ("#EventZip", ev.zip),
                    ("input[name='venue[URL][]']", ev.event_url),
                ]:
                    _try_fill(page, selector, value)

        # Organizer: same linked-post select2 pattern.
        if ev.organizer_name:
            if (
                _select2_match_or_create(page, "saved_tribe_organizer", ev.organizer_name)
                == "created"
            ):
                _try_fill(page, "#organizer-email", ev.contact_email)
                _try_fill(page, "#organizer-phone", ev.contact_phone)

        # The scheduled newsletter popup can appear by now and intercept clicks.
        _dismiss_popups(page)

        if ev.image_url:
            local = h.download_image(ev.image_url, ctx.download_dir)
            if local:
                _try_fill_file(page, "#event_image", local)

        # Required: agree to the community terms (checkbox is gated on scrolling
        # the terms region to the bottom).
        if not _check_terms(page):
            return TargetResult(
                status="needs_manual",
                error="could not accept terms checkbox",
                screenshot_path=h.take_screenshot(page, ctx, self.key),
            )

        if h.has_captcha(page):
            return TargetResult(
                status="needs_manual",
                error="captcha/bot-check present",
                screenshot_path=h.take_screenshot(page, ctx, self.key),
            )

        # A timed newsletter popup can overlay the submit button — clear it.
        _dismiss_popups(page)

        shot = h.take_screenshot(page, ctx, self.key, "before-submit")
        if ctx.dry_run:
            return TargetResult(
                status="succeeded", error="[DRY RUN] not submitted", screenshot_path=shot
            )

        page.locator("#post").click(timeout=ctx.timeout_ms)
        page.wait_for_load_state("networkidle", timeout=ctx.timeout_ms)
        return TargetResult(
            status="succeeded",
            external_url=page.url,
            screenshot_path=h.take_screenshot(page, ctx, self.key, "after-submit"),
        )


# --- select2 ranked matching (suite 48.6) -----------------------------------
#
# Weekender's venue/organizer "Create or Find" widgets already hold huge
# vocabularies (~1653 venues, ~1959 organizers) and often carry an
# address-suffixed duplicate of the same place (e.g. venue id 1215 =
# "Durham Central Park" vs id 8234 = "Durham Central Park @ 501 Foster St").
# Reusing neither creates a third. Match in tiers — exact, then prefix, then a
# normalized token-set — and never fall back to plain substring matching,
# keeping suite 46's anchoring discipline (a short name must not swallow an
# unrelated, longer one).

_TRAILING_COUNT_RE = re.compile(r"\(\d+\)\s*$")
_TRAILING_ADDRESS_RE = re.compile(r"\s*@\s*.+$")
_PUNCT_RE = re.compile(r"[^\w\s-]")


def _wk_normalize_label(text: str) -> str:
    """Normalize a select2 option/query label for exact/prefix comparison:
    strip a trailing result count and a trailing "@ <address>" suffix, fold a
    few punctuation variants, and collapse whitespace."""
    s = (text or "").strip()
    s = _TRAILING_COUNT_RE.sub("", s)
    s = _TRAILING_ADDRESS_RE.sub("", s)
    s = s.lower().replace("&", "and").replace("’", "").replace("'", "")
    s = s.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def _wk_token_set(text: str) -> frozenset[str]:
    """Case- and punctuation-insensitive token set for the fuzzy fallback tier."""
    norm = _wk_normalize_label(text)
    return frozenset(_PUNCT_RE.sub(" ", norm).split())


def _rank_select2_match(labels: list[str], query: str) -> int | None:
    """Return the index into `labels` of the best match for `query`, or None
    if nothing scores. Tiers: exact normalized match, then prefix, then
    normalized token-set equality. Ties within a tier prefer the shortest
    label (the bare venue name over an address-suffixed variant)."""
    norm_query = _wk_normalize_label(query)
    if not norm_query:
        return None
    query_tokens = _wk_token_set(query)

    exact: list[int] = []
    prefix: list[int] = []
    token: list[int] = []
    for i, label in enumerate(labels):
        norm_label = _wk_normalize_label(label)
        if not norm_label:
            continue
        if norm_label == norm_query:
            exact.append(i)
        elif norm_label.startswith(norm_query):
            prefix.append(i)
        elif _wk_token_set(label) == query_tokens:
            token.append(i)

    for tier in (exact, prefix, token):
        if tier:
            return min(tier, key=lambda i: len(labels[i]))
    return None


def _select2_match_or_create(page, select_id: str, text: str) -> str | None:
    """Open the select2 bound to <select id=select_id>, type the value, and:
    reuse an existing option on a ranked match ("matched" — see
    _rank_select2_match), otherwise pick the "Create: <text>" option
    ("created"). Returns None on any failure."""
    try:
        # Open via the select2 jQuery API — a pointer click on the selection can
        # be intercepted by a leftover jQuery-UI date/time overlay. Fall back to
        # clicking the selection element if the API isn't reachable.
        opened = False
        try:
            opened = page.evaluate(
                "(id) => { const $ = window.jQuery;"
                " if ($ && $('#' + id).data('select2')) { $('#' + id).select2('open');"
                " return true; } return false; }",
                select_id,
            )
        except Exception:
            opened = False
        if not opened:
            page.locator(
                f"xpath=//select[@id='{select_id}']"
                f"/following-sibling::span[contains(@class,'select2-container')][1]"
                f"//*[contains(@class,'select2-selection')]"
            ).first.click(timeout=3000)
        # The opened dropdown is a body-appended .select2-dropdown — scope
        # search/results to it so we don't hit the always-visible inline search
        # boxes of the category/tag widgets.
        search = page.locator(".select2-dropdown .select2-search__field").first
        search.fill(text, timeout=3000)
        page.wait_for_timeout(1000)  # let results + the freeform "Create:" render

        options = page.locator(".select2-dropdown li.select2-results__option")
        labels: list[str] = []
        opt_indices: list[int] = []
        create_opt = None
        for i in range(options.count()):
            opt = options.nth(i)
            label = (opt.inner_text() or "").strip()
            if label.lower().startswith("create"):
                create_opt = opt
                continue
            labels.append(label)
            opt_indices.append(i)

        best = _rank_select2_match(labels, text)
        if best is not None:
            options.nth(opt_indices[best]).click(timeout=3000)
            return "matched"
        chosen = create_opt or options.first
        chosen.click(timeout=3000)
        return "created"
    except Exception:
        return None


# Close buttons used by popup/offcanvas plugins; first visible one wins.
_POPUP_CLOSE_SELECTORS = [
    ".uael-offcanvas-close",
    ".pum-close",
    ".popmake-close",
    ".dialog-close-button",
    ".elementor-popup-modal .dialog-close-button",
    "[aria-label='Close']",
    "[aria-label='close']",
    "button.close",
]


def _dismiss_popups(page) -> None:
    for selector in _POPUP_CLOSE_SELECTORS:
        try:
            el = page.locator(selector).first
            if el.is_visible(timeout=300):
                el.click(timeout=1500)
                return
        except Exception:
            continue
    try:
        page.keyboard.press("Escape")
    except Exception:
        pass


def _check_terms(page) -> bool:
    # Scroll the terms region to the bottom and fire a scroll event so the
    # plugin enables the agreement checkbox.
    try:
        page.locator(".tec-event-terms-description").evaluate(
            "el => { el.scrollTop = el.scrollHeight;"
            " el.dispatchEvent(new Event('scroll', {bubbles: true})); }"
        )
    except Exception:
        pass
    try:
        page.locator("#terms").check(timeout=2000)
        return True
    except Exception:
        pass
    # Fallback: force-enable and check via JS, then confirm it took.
    try:
        page.locator("#terms").evaluate(
            "el => { el.disabled = false; el.checked = true;"
            " el.dispatchEvent(new Event('change', {bubbles: true})); }"
        )
        return page.locator("#terms").is_checked()
    except Exception:
        return False


def _try_fill(page, selector: str, value: str) -> None:
    if not value:
        return
    try:
        page.locator(selector).first.fill(value, timeout=3000)
    except Exception:
        pass


def _try_fill_file(page, selector: str, path: str) -> None:
    try:
        page.locator(selector).first.set_input_files(path, timeout=5000)
    except Exception:
        pass
