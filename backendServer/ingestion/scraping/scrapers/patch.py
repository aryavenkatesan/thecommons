"""Shared extraction logic for Patch.com city calendars.

Every `patch.com/north-carolina/<slug>/calendar` page is the same Next.js
app, differing only by city slug, and is server-rendered: a plain `curl`
returns the full event list embedded in the page's own hydration state, a
`<script id="__NEXT_DATA__" type="application/json">` blob, under
`props.pageProps.mainContent`. We read that rather than the calendar DOM,
whose CSS-module class names change on any redeploy.

`mainContent` holds two lists, confirmed live 2026-12-30 on all four cities:

- `nativeEvents.events` -- posts by Patch staff and readers (`type: "event"`),
  a dict keyed by day-bucket epoch timestamp -> list of nodes, each with a full
  ISO8601 `displayDate`, a `canonicalUrl` back to patch.com, and `body` HTML.
  `promotedEvents` repeats some of these under the same ids.
- `inventoryEvents` -- a flat list of listings Patch collects from other sites
  (`type: "inventoryEvent"`): an ISO8601 `starts_at`, a `url` pointing off
  patch.com, and no description. Pittsboro has only these.

The older single dict, `mainContent.allEvents` (collected listings are
`type: "patchAmFreeEvent"`), is still read. A page with neither shape raises,
so a layout change shows up as a failed run instead of an empty one.
"""

import hashlib
import json
import logging
import re
from datetime import datetime
from html import unescape
from zoneinfo import ZoneInfo

from django.utils import timezone
from lxml import html as lxml_html

from ingestion.scraping.scrapers.base import RawEventData, Scraper

logger = logging.getLogger("ingestion")

_DEFAULT_TZ_NAME = "America/New_York"
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

_BASE_URL = "https://patch.com"


def _strip_html(text: str) -> str:
    """Unescape HTML entities then strip tags, collapsing whitespace."""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", unescape(text or ""))).strip()


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def _format_location(address: dict) -> str:
    """Venue name plus street address.

    The standardizer infers `town` from this string, so keep the city/region
    rather than passing the venue name alone.
    """
    parts = [
        address.get("name"),
        address.get("streetAddress"),
        address.get("city"),
        address.get("region"),
    ]
    return ", ".join(p.strip() for p in parts if p and p.strip())


def _to_raw_event_native(node: dict) -> RawEventData | None:
    start_raw = node.get("displayDate")
    if not start_raw:
        return None
    try:
        start = _parse_datetime(start_raw)
    except ValueError:
        return None

    title = _strip_html(node.get("title", ""))
    if not title:
        return None

    path = node.get("canonicalUrl") or node.get("itemAlias") or ""
    source_url = f"{_BASE_URL}{path}" if path.startswith("/") else path

    address = node.get("address")
    location = _format_location(address) if isinstance(address, dict) else ""

    source_uid = node.get("id") or hashlib.sha256(f"{title}{start_raw}".encode()).hexdigest()

    return RawEventData(
        title=title,
        start=start,
        description=_strip_html(node.get("body") or node.get("summary") or ""),
        location=location,
        end=None,  # Patch's calendar payload carries no end time
        source_url=source_url,
        source_uid=source_uid,
    )


def _event_nodes(main_content: dict) -> list:
    """Every event node on the page, whichever list it is in."""
    native = main_content.get("nativeEvents")
    buckets = [
        native.get("events") if isinstance(native, dict) else None,
        main_content.get("allEvents"),
    ]
    inventory = main_content.get("inventoryEvents")
    if inventory is None and not any(isinstance(b, dict) for b in buckets):
        raise ValueError(f"Patch calendar layout changed; found {sorted(main_content)}")

    nodes = [
        node
        for by_day in buckets
        if isinstance(by_day, dict)
        for bucket in by_day.values()
        if isinstance(bucket, list)
        for node in bucket
    ]
    return nodes + (inventory or [])


def _extract_events_by_id(html: str) -> dict[str, dict]:
    """Parse every `__NEXT_DATA__` blob on the page, deduped by event id.

    A multi-day event repeats under each day-bucket it spans, so dedupe by
    Patch's own event id rather than trusting bucket membership.
    """
    tree = lxml_html.fromstring(html)

    deduped: dict[str, dict] = {}
    for raw in tree.xpath('//script[@id="__NEXT_DATA__"]/text()'):
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue

        main_content = data.get("props", {}).get("pageProps", {}).get("mainContent") or {}
        for node in _event_nodes(main_content):
            if isinstance(node, dict) and node.get("id"):
                deduped[str(node["id"])] = node

    return deduped


def _to_raw_event_inventory(node: dict) -> RawEventData | None:
    title = _strip_html(node.get("title", ""))
    try:
        start = _parse_datetime(node.get("starts_at") or "")
    except ValueError:
        return None
    if not title:
        return None

    # `address` often already begins with, or simply is, the venue.
    venue = (node.get("venue") or "").strip()
    address = (node.get("address") or "").strip()
    bare = re.sub(r"\W+", "", venue).lower()
    if bare and bare not in re.sub(r"\W+", "", address).lower():
        location = f"{venue}, {address}" if address else venue
    else:
        location = address

    return RawEventData(
        title=title,
        start=start,
        location=location,
        source_url=node.get("url") or "",
        source_uid=f"inventory-{node['id']}",
    )


def _format_am_free_location(node: dict) -> str:
    """`patchAmAddressStr` already reads "Venue, Street, City" -- just add the region.

    Falls back to `_format_location` (which skips the null `streetAddress`
    these nodes carry) if the aggregator didn't supply that string.
    """
    address = node.get("address")
    if not isinstance(address, dict):
        return ""
    addr_str = address.get("patchAmAddressStr")
    if not addr_str:
        return _format_location(address)
    region = address.get("region")
    if region and region not in addr_str:
        return f"{addr_str}, {region}"
    return addr_str


def _to_raw_event_am_free(node: dict) -> RawEventData | None:
    date_str = node.get("dateForGroupBy")
    if not date_str:
        return None

    location_term = node.get("locationTerm") or {}
    tz_name = location_term.get("timezone") or _DEFAULT_TZ_NAME
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo(_DEFAULT_TZ_NAME)

    hour, minute = 0, 0
    display_time = node.get("displayTime")
    if display_time:
        try:
            parsed_time = datetime.strptime(display_time.strip().upper(), "%I:%M %p")
            hour, minute = parsed_time.hour, parsed_time.minute
        except ValueError:
            pass

    try:
        naive = datetime.strptime(date_str, "%Y-%m-%d").replace(hour=hour, minute=minute)
    except ValueError:
        return None
    start = naive.replace(tzinfo=tz)

    title = _strip_html(node.get("title", ""))
    if not title:
        return None

    source_url = node.get("externalUrl") or ""
    source_uid = node.get("id") or hashlib.sha256(f"{title}{date_str}".encode()).hexdigest()

    return RawEventData(
        title=title,
        start=start,
        description="",  # patchAmFreeEvent nodes carry no body/summary field
        location=_format_am_free_location(node),
        end=None,
        source_url=source_url,
        source_uid=source_uid,
    )


def _to_raw_event(node: dict) -> RawEventData | None:
    if node.get("type") == "inventoryEvent":
        return _to_raw_event_inventory(node)
    if node.get("type") == "patchAmFreeEvent":
        return _to_raw_event_am_free(node)
    return _to_raw_event_native(node)


class PatchScraper(Scraper):
    """Base for Patch.com city calendar scrapers -- subclasses set key/url/name."""

    source_type = "http"

    def extract(self, html: str) -> list[RawEventData]:
        nodes = _extract_events_by_id(html)
        now = timezone.now()
        events = [_to_raw_event(node) for node in nodes.values()]
        return [event for event in events if event is not None and event.start >= now]
