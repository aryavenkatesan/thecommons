import hashlib
import logging
import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta

import recurring_ical_events
import requests
from django.conf import settings
from django.utils import timezone
from icalendar import Calendar, Component

from ingestion.importers.source_run import (
    NewEvents,
    poll_sources_with_run_tracking,
    save_events,
)
from ingestion.models import EventSource
from ingestion.scraping.scrapers.base import RawEventData

logger = logging.getLogger(__name__)


# How far ahead to list a repeating event. Each date becomes its own event and its own
# AI call, and later dates are picked up as they come into range.
RECURRING_HORIZON = timedelta(days=60)


def _aware(value: date | datetime) -> datetime:
    """All-day dates become midnight; naive times are read in the project time zone."""
    if not isinstance(value, datetime):
        value = datetime.combine(value, datetime.min.time())
    return timezone.make_aware(value) if timezone.is_naive(value) else value


def _occurrences(cal: Calendar, now: datetime) -> Iterator[tuple[Component, str]]:
    """Every event in the feed with its stable id, repeating ones once per date.

    A repeating event is one entry dated when the series *began*, so reading entries
    alone drops every series that started before today.
    """
    entries = [c for c in cal.walk("VEVENT") if c.get("DTSTART") is not None]
    series = {
        str(c.get("UID", "")): _aware(c["DTSTART"].dt)
        for c in entries
        if c.get("RRULE") or c.get("RDATE")
    }

    for entry in entries:
        uid = str(entry.get("UID", ""))
        if uid in series:
            continue
        if not uid:
            title = str(entry.get("SUMMARY", "Untitled Event"))
            uid = hashlib.sha256(f"{title}{entry['DTSTART'].dt}".encode()).hexdigest()
        yield entry, uid

    if not series:
        return
    expanded = recurring_ical_events.of(cal, skip_bad_series=True)
    for entry in expanded.between(now, now + RECURRING_HORIZON):
        uid = str(entry.get("UID", ""))
        if uid not in series:
            continue
        # The date it was scheduled for, so moving one date doesn't import it again.
        original = _aware((entry.get("RECURRENCE-ID") or entry["DTSTART"]).dt)
        # The first date keeps the bare id it had before repeats were read.
        yield entry, uid if original == series[uid] else f"{uid}#{original.date().isoformat()}"


def parse_ics(text: str) -> list[RawEventData]:
    """Upcoming events in an ICS feed. No database, so the devtools probe shares it."""
    now = timezone.now()
    events = []
    for entry, uid in _occurrences(Calendar.from_ical(text), now):
        title = str(entry.get("SUMMARY", "Untitled Event"))
        # What Google Calendar publishes in place of a private event's details.
        if title == "Busy":
            continue

        start = _aware(entry["DTSTART"].dt)
        if start < now:
            continue

        description = str(entry.get("DESCRIPTION", ""))
        # Prefer the ICS URL property, else the first link in the description.
        source_url = str(entry.get("URL", ""))
        if not source_url.startswith(("http://", "https://")):
            url_match = re.search(r'https?://[^\s<>"\']+', description)
            source_url = url_match.group(0) if url_match else ""

        events.append(
            RawEventData(
                title=title,
                start=start,
                end=_aware(entry["DTEND"].dt) if entry.get("DTEND") else None,
                description=description,
                location=str(entry.get("LOCATION", "")),
                source_url=source_url,
                source_uid=uid,
            )
        )
    return events


def fetch_ics_feed(source: EventSource) -> NewEvents:
    """Fetch an ICS feed and save its upcoming events. Returns the new RawEvents."""
    assert source.source_type == "ics", "Source must be ICS type"

    response = requests.get(
        source.url,
        timeout=30,
        headers={"User-Agent": settings.INGEST_SCRAPER_USER_AGENT},
    )
    response.raise_for_status()
    return save_events(source, parse_ics(response.text))


def poll_all_ics_sources(shard: tuple[int, int] | None = None):
    """Poll all active ICS sources that are due for a refresh.

    If `shard=(n, m)` is supplied, only sources where `id % m == n` are considered.
    This lets cron spread polling across `m` days so each run only touches ~1/m of
    the sources — load is even across the week and the per-source `poll_interval_hours`
    throttle still guards against accidental double-polls.
    """
    sources = EventSource.objects.filter(source_type="ics", active=True)
    if shard is not None:
        n, m = shard
        sources = sources.extra(where=["id %% %s = %s"], params=[m, n])
        logger.info(f"Sharded poll: only sources with id %% {m} == {n}")

    return poll_sources_with_run_tracking(sources, fetch_ics_feed)
