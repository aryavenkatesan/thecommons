"""Redis-backed copy of the public event data, so visitors never wake Postgres.

Neon bills for every minute the database is awake and only sleeps after five
minutes without a query, so ordinary traffic (crawlers included) must not reach
it. All published events are kept in Redis as one serialized snapshot; the public
endpoints filter it in Python. It is rebuilt after a write, not on a timer:
signals.py calls the `invalidate_*` helpers, which switch to a new version token.

Writes that skip signals (`.update()`, `bulk_create`, raw SQL) must call
`invalidate_events()` themselves, or they stay hidden for up to SNAPSHOT_TTL.
"""

import time
import uuid
from dataclasses import dataclass
from datetime import datetime

from django.core.cache import cache
from django.db import transaction

EVENTS_VERSION_KEY = "events:version"
TOWNS_CACHE_KEY = "events:towns"

# Safety net for writes that bypassed invalidation. Each expiry can wake the database.
SNAPSHOT_TTL = 6 * 60 * 60


@dataclass(frozen=True)
class CachedEvent:
    date: datetime
    town: str | None
    tags: frozenset[str]
    data: dict  # EventSerializer output


@dataclass(frozen=True)
class Snapshot:
    version: str
    built_at: float
    events: tuple[CachedEvent, ...]  # soonest first
    by_uuid: dict[str, CachedEvent]


# This process's copy, so a request normally costs one small Redis read.
_local: Snapshot | None = None


def _events_version() -> str:
    version = cache.get(EVENTS_VERSION_KEY)
    if version is None:
        # add() is a no-op if another request set it first, so re-read.
        fresh = uuid.uuid4().hex
        cache.add(EVENTS_VERSION_KEY, fresh, None)
        version = cache.get(EVENTS_VERSION_KEY) or fresh
    return version


def _build_snapshot(version: str) -> Snapshot:
    from .models import Event
    from .serializers import EventSerializer

    queryset = (
        Event.objects.select_related("town").prefetch_related("tags").order_by("date", "uuid")
    )
    events = []
    for event in queryset:
        data = dict(EventSerializer(event).data)
        events.append(
            CachedEvent(
                date=event.date,
                town=data["town"],
                tags=frozenset(data["tag_names"]),
                data=data,
            )
        )
    return Snapshot(
        version=version,
        built_at=time.time(),
        events=tuple(events),
        by_uuid={e.data["uuid"]: e for e in events},
    )


def get_snapshot() -> Snapshot:
    global _local
    # Read the version before the database: a write landing mid-build then leaves
    # this snapshot under the old version instead of passing it off as current.
    version = _events_version()
    local = _local
    if local and local.version == version and time.time() - local.built_at < SNAPSHOT_TTL:
        return local

    key = f"events:snapshot:{version}"
    snapshot = cache.get(key)
    if snapshot is None:
        snapshot = _build_snapshot(version)
        cache.set(key, snapshot, SNAPSHOT_TTL)
    _local = snapshot
    return snapshot


def _now_and_on_commit(action) -> None:
    """Run now, and again after commit if a transaction is open: a request arriving
    before the commit would otherwise cache the old rows as current."""
    action()
    if transaction.get_connection().in_atomic_block:
        transaction.on_commit(action)


def invalidate_events() -> None:
    _now_and_on_commit(lambda: cache.set(EVENTS_VERSION_KEY, uuid.uuid4().hex, None))


def invalidate_towns() -> None:
    _now_and_on_commit(lambda: cache.delete(TOWNS_CACHE_KEY))
