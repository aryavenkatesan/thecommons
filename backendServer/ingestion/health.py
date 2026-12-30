"""Is event ingestion really working? The rules, in one place.

Read by the admin's Ingestion health page (`pipeline_report`), which works in
production, and by the dev-only devtools monitor (`source_health`). Read-only.

Every rule here exists because the thing it catches once passed as healthy: a run
that found nothing, a run that died half way, events the AI step never got to. When
adding a rule, prefer evidence that work *happened* (rows, dates) over a report that
it was *started*.
"""

import logging
import os
import re
from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, Max, Min, Q
from django.utils import timezone

from events.models import Event
from ingestion.importers.errors import NO_UPCOMING_EVENTS
from ingestion.importers.source_run import redact_urls
from ingestion.models import EventSource, RawEvent, SourceRun, StagedEvent
from ingestion.scraping.scrapers import get_scraper

logger = logging.getLogger(__name__)

# Nothing new from a source for this long is worth a look. Matches `list_sources`.
QUIET_AFTER = timedelta(days=21)

# A run is recorded as "ok" before it starts, so one the server killed half way
# stays "ok" for good. No single source takes anywhere near this long.
UNFINISHED_AFTER = timedelta(hours=2)

_NO_TOWN_WORTH_A_LOOK = 5

# The pipeline runs daily, so an event still waiting after this long was missed by
# at least one full run.
STUCK_AFTER = timedelta(hours=30)

# The daily jobs, allowing for one starting several hours late.
JOB_LATE_AFTER = timedelta(hours=32)

# How many missed polling intervals before a source is flagged `error` for
# staleness. Chosen, not derived: one missed poll can be a transient blip
# (network hiccup, temporary rate limit); two in a row is a pattern.
_STALE_POLL_MULTIPLIER = 2

# How many consecutive non-`ok` SourceRuns (excluding `skipped`, see
# `source_health`) before a source is flagged `error` regardless of what the
# most recent run says. One failure can be a fluke; two in a row is a trend
# worth surfacing on the triage list.
_CONSECUTIVE_FAILURE_THRESHOLD = 2

# How many recent runs per source we pull to evaluate the consecutive-failure
# rule. Only needs to be >= _CONSECUTIVE_FAILURE_THRESHOLD, padded a bit so a
# `skipped` run or two doesn't push a real failure out of the window.
_RECENT_RUNS_PER_SOURCE = 5

# Sort order for the health column: most severe first, `inactive` last since
# those rows are intentionally excluded from alerting. `unknown` sits between
# `warn` and `ok`: absence of signal is worth surfacing above a healthy row,
# but it is not evidence of a problem the way `warn` is. `push` ranks
# alongside `inactive` (same value, not just "also near the end") — a
# direct/push source is excluded from staleness alerting for the identical
# reason an inactive one is: nothing ever polls it, so "stale" doesn't apply.
# `quarantined` ranks just below `warn`: a source we already know is
# blocked (vendor WAF on the prod egress IP) is still worth a glance above
# `unknown`/`ok`, but it is an *expected* failure, not a new one, so it must
# not compete with `error`/`warn` for attention the way a real regression
# does — that competition (burying new failures under expected ones) is the
# whole reason quarantine exists. This dict is read by both `_worse()` and
# the results sort below; a level missing from it is a `KeyError` that takes
# the whole page down.
_HEALTH_RANK = {
    "error": 0,
    "warn": 1,
    "quarantined": 2,
    "unknown": 3,
    "ok": 4,
    "inactive": 5,
    "push": 5,
}


def _run_based_errors(recent_runs):
    """Evaluate the two run-based `error` rules and return their reason strings.

    `skipped` runs (source correctly throttled by poll_interval_hours) are
    excluded from the consecutive-non-ok count entirely: they neither break
    nor extend a failure streak. A source that ran, failed, then got skipped
    twice because it isn't due yet, then failed again is still 2 consecutive
    failures once `skipped` runs are filtered out — that's the intent. A
    source that failed once and has since been correctly skipped every time
    since (no second failure) is NOT 2-consecutive; it's 1 failure with no
    repeat, so it doesn't trip this rule (though the last-polled-staleness
    rule may still catch it if polling actually stalled).
    """
    non_skipped_runs = [r for r in recent_runs if r["status"] != "skipped"]
    if not non_skipped_runs:
        return []

    reasons = []
    latest = non_skipped_runs[0]
    if latest["status"] in ("failed", "refused"):
        msg = redact_urls(latest.get("error_message") or "(no error message recorded)")
        hint = _hint(msg)
        reasons.append(f"latest run {latest['status']}: {msg}" + (f" ({hint})" if hint else ""))

    consecutive_non_ok = 0
    for run in non_skipped_runs:
        if run["status"] != "ok":
            consecutive_non_ok += 1
        else:
            break
    if consecutive_non_ok >= _CONSECUTIVE_FAILURE_THRESHOLD:
        msg = redact_urls(latest.get("error_message") or "(no error message recorded)")
        reasons.append(f"{consecutive_non_ok} consecutive non-ok runs, latest: {msg}")

    return reasons


def _worse(level_a, level_b):
    """The more severe of two health levels, per `_HEALTH_RANK`."""
    return level_a if _HEALTH_RANK[level_a] <= _HEALTH_RANK[level_b] else level_b


def _assumed_shard_count() -> int:
    """How many day-of-year shards `INGEST_SHARD_COUNT` splits polling into.

    Sharding means each source is only *eligible* to poll on `1 / shard_count`
    of days, so the real cadence between polls is `poll_interval_hours *
    shard_count`, not `poll_interval_hours` alone. Ignoring that made a
    perfectly healthy sharded prod (shard_count=3, so a real ~72h cadence
    against a 48h `_STALE_POLL_MULTIPLIER` threshold) render a permanent
    `error` badge.

    Mirrors the parsing in `ingestion/tasks.py::_resolve_env_shard` (unset,
    unparseable, or `<= 1` all disable sharding -> shard count 1) exactly,
    duplicated rather than imported: `tasks.py` pulls in Celery and the full
    importer/scraper/services stack, which is much heavier than this "pure
    query service" module wants for a three-line env parse, and
    `ingestion.tasks` is not otherwise a dependency here. If
    `_resolve_env_shard`'s parsing rules ever change, update both.

    Also a real wart worth naming: this reads a *local* env var to judge a
    remote `prod_readonly` database's staleness, since the devtool has no way
    to ask prod what its own `INGEST_SHARD_COUNT` is. `_staleness_signal`
    surfaces the assumed count in its reason strings so that mismatch is
    visible on screen instead of silently wrong.
    """
    m_env = os.environ.get("INGEST_SHARD_COUNT")
    if not m_env:
        return 1
    try:
        m = int(m_env)
    except ValueError:
        return 1
    return m if m > 1 else 1


def _age(hours: float) -> str:
    return f"{hours:.1f}h" if hours < 48 else f"{hours / 24:.0f} days"


def _staleness_signal(source_row, now):
    """Evaluate the last-polled rule; return `(level, reason)` or None.

    A null `last_polled` is *absence of signal*, not evidence of failure, so it
    never reports `error` — a source added an hour ago and one that has been
    hard-failing for weeks must not render the same red badge, or the operator
    learns to distrust red. Judged against the same grace period the staleness
    rule already uses (`poll_interval_hours * shard_count * _STALE_POLL_MULTIPLIER`),
    only measured from `created_at`: inside it the source simply isn't due for a
    first poll yet (`unknown`); past it, something should have polled it and
    didn't (`warn`). `error` stays reserved for a source that demonstrably
    polled and then stopped.

    `shard_count` (from `_assumed_shard_count`) widens the grace period because
    day-of-year sharding means a source is only eligible to poll on one day in
    every `shard_count` — prod runs `INGEST_SHARD_COUNT=3`, so its real poll
    cadence is `poll_interval_hours * 3`, not `poll_interval_hours` alone. Every
    reason string names the assumed shard count explicitly, because this is a
    *local* env var judging a database that may not be local (`prod_readonly`)
    — see `_assumed_shard_count`'s docstring.
    """
    shard_count = _assumed_shard_count()
    stale_after_hours = source_row["poll_interval_hours"] * shard_count * _STALE_POLL_MULTIPLIER
    shard_note = f" (assuming shard count {shard_count})"
    last_polled_dt = source_row.get("last_polled_dt")

    if last_polled_dt is None:
        created_at = source_row.get("created_at")
        if created_at is None:
            # No creation timestamp to judge against (a synthesised row, or a
            # caller that didn't supply one) — report the fact, don't guess at
            # a severity the data can't support.
            return ("warn", "never polled")
        age_hours = (now - created_at).total_seconds() / 3600
        if age_hours <= stale_after_hours:
            return (
                "unknown",
                f"never polled, but created only {_age(age_hours)} ago; "
                f"not yet due for a first poll (expected within {_age(stale_after_hours)})"
                f"{shard_note}",
            )
        return (
            "warn",
            f"never polled since creation {_age(age_hours)} ago, "
            f"expected within {_age(stale_after_hours)}{shard_note}",
        )

    age_hours = (now - last_polled_dt).total_seconds() / 3600
    if age_hours > stale_after_hours:
        return (
            "error",
            f"last polled {_age(age_hours)} ago, "
            f"expected within {_age(stale_after_hours)}{shard_note}",
        )
    return None


def _hint(message: str) -> str:
    """What a stored error means and what to do, in plain words. "" if unknown."""
    text = re.sub(r"https?://\S+", "", message).lower()
    if re.search(r"\b(401|403|429)\b", text):
        return "The site is refusing our server. Ask its owner for access or a calendar feed."
    if re.search(r"\b(404|410)\b", text):
        return "The page has moved. Find its new address and update the source."
    if "unknown_scraper_key" in text:
        return "The code that reads this site was removed. Turn the source off, or restore it."
    if "layout" in text:
        return "The site changed its layout. Its scraper needs updating."
    if "empty_fetch" in text or "timeout" in text or "timed out" in text:
        return "The page did not load, or its event list never appeared."
    return ""


def source_signals(db: str, source_ids: list[int], now) -> dict[int, dict]:
    """The inputs `source_health` needs beyond run history, for every source at once."""
    signals: dict[int, dict] = {
        sid: {"last_import_dt": None, "stuck_ai": 0, "stuck_scoring": 0, "no_town": 0}
        for sid in source_ids
    }
    waiting = Q(created_at__lt=now - STUCK_AFTER)
    for row in (
        RawEvent.objects.using(db)
        .filter(source_id__in=source_ids)
        .values("source")
        .annotate(
            last_import_dt=Max("created_at"),
            stuck_ai=Count("id", filter=waiting & Q(processed=False)),
            stuck_scoring=Count(
                "id",
                filter=waiting & Q(staged__status="pending", staged__safety_score__isnull=True),
            ),
            no_town=Count("id", filter=Q(staged__status="skipped_no_town")),
        )
    ):
        signals[row.pop("source")] = row
    return signals


def last_imports(db: str, source_ids: list[int]) -> dict:
    """When each source last brought in something new, from run history.

    `cleanup_old_events` deletes raw events once they are past, so those alone make
    a source look like it has never worked.
    """
    return dict(
        SourceRun.objects.using(db)
        .filter(source_id__in=source_ids, items_new__gt=0)
        .values_list("source")
        .annotate(latest=Max("started_at"))
    )


def _signal_reasons(source_row, recent_runs, now) -> list[tuple[str, str]]:
    """`(level, reason)` for each way a source can fail while its runs say "ok"."""
    found = []
    attempts = [r for r in recent_runs if r["status"] != "skipped"]
    latest = attempts[0] if attempts else None

    if latest is not None and latest["status"] == "ok":
        started = latest.get("started_at")
        if latest.get("finished_at") is None and started and now - started > UNFINISHED_AFTER:
            found.append(("error", "the latest run started but never finished"))
        elif NO_UPCOMING_EVENTS in (latest.get("error_message") or ""):
            found.append(
                (
                    "warn",
                    "the page loaded but we found no upcoming events on it. Open the site: "
                    "if it does list some, its scraper needs updating",
                )
            )

    # `last_import_dt` is absent, not None, when the caller didn't look it up.
    if "last_import_dt" in source_row and source_row.get("last_polled_dt") is not None:
        last_import = source_row["last_import_dt"]
        since = last_import or source_row.get("created_at")
        if since and now - since > QUIET_AFTER:
            found.append(
                (
                    "warn",
                    f"nothing new since {last_import:%b %-d, %Y}"
                    if last_import
                    else "has never brought in an event",
                )
            )

    if source_row.get("stuck_ai"):
        found.append(("error", f"{source_row['stuck_ai']} events stuck waiting for AI cleanup"))
    if source_row.get("stuck_scoring"):
        found.append(
            ("error", f"{source_row['stuck_scoring']} events stuck waiting for the safety check")
        )
    # A few are normal: regional sites list events in towns we don't cover.
    if source_row.get("no_town", 0) >= _NO_TOWN_WORTH_A_LOOK:
        found.append(
            (
                "warn",
                f"{source_row['no_town']} events left out because their town is unknown or not "
                "covered. If this source covers one town, set its default town",
            )
        )
    return found


def source_health(source_row, recent_runs, now):
    """Classify a source's health from plain data — no DB access.

    `source_row` is one row as produced by `_source_rows` (dict with `active`,
    `source_type`, `poll_interval_hours`, `last_polled_dt` and `created_at` —
    real datetimes, not the ISO strings on the public row shape — `raw_count`,
    `funnel`, `published_all_time`). `recent_runs` is a list of dicts
    (most-recent-first) with `status`, `finished_at`, `error_message` for one
    source. `now` is a datetime compared against `last_polled_dt` /
    `created_at`.

    Returns {"level": "ok" | "unknown" | "warn" | "error" | "quarantined" |
    "inactive" | "push", "reasons": [str, ...]}. Every applicable rule is
    evaluated and its reason collected; the most severe level (error > warn >
    quarantined > unknown > ok) wins. Inactive sources are excluded from
    alerting entirely and always report "inactive", never "error". Direct/push
    sources are excluded the same way but report the distinct
    "push" level instead, since `inactive` reads as "broken" for a source that
    is working exactly as designed — pushed to by users, never polled.

    Quarantine (`EventSource.blocked_reason`) is evaluated last
    and only ever downgrades: an otherwise-"error" result on a quarantined
    source becomes "quarantined" instead, since a nightly failure from a
    source we already know a vendor WAF blocks is expected, not a new
    regression, and must not compete with real failures for attention (or
    inflate the monitor's `error` tile). A quarantined source that clears
    every other rule is still reported "ok" — quarantine never *adds*
    severity, so the refused -> ok recovery signal (the one thing that
    actually matters once the egress fix lands) is never masked.
    """
    # Direct-submission sources (ingestion/views.py:76-80) are deliberately
    # created `active=False` because they're pushed to by users, not polled —
    # flipping that to `active=True` would make the staleness rules below
    # false-alarm on a source that was never supposed to be polled in the
    # first place. Checked before the `active` gate so a direct source never
    # falls into the `inactive` branch and reads as "broken".
    if source_row.get("source_type") == "direct":
        return {"level": "push", "reasons": ["direct/push source — not polled"]}

    if not source_row["active"]:
        return {"level": "inactive", "reasons": []}

    reasons = _run_based_errors(recent_runs)
    level = "error" if reasons else "ok"

    never_polled = source_row.get("last_polled_dt") is None
    staleness = _staleness_signal(source_row, now)
    if staleness is not None:
        staleness_level, staleness_reason = staleness
        reasons.append(staleness_reason)
        level = _worse(level, staleness_level)

    # Warn signals only add a reason/level when nothing more severe already
    # fired for this row's polling health; downstream stalls are still worth
    # surfacing even when polling is fine, so evaluate them regardless.
    #
    # Both presuppose polling, so they're suppressed entirely for a source that
    # has never polled — otherwise the badge tooltip contradicts itself, reading
    # "never polled; polling but zero new raw events in window".
    if not never_polled:
        if source_row["raw_count"] == 0:
            reasons.append("polling but zero new raw events in window")
            level = _worse(level, "warn")
        elif source_row["funnel"]["published"] == 0:
            # A source can sit at zero *surviving StagedEvent
            # anchors* windowed on raw_event__created_at forever — the
            # StagedEvent that fed a live Event can be gone (pruned, or
            # published before this window existed) while the Event itself
            # is still live on the site. `published_all_time` (an all-time,
            # un-windowed Event count keyed by source_name — see
            # `_source_rows`) is the honest signal for "has this source ever
            # actually gotten something published"; only warn when that is
            # also zero, or a perfectly healthy source (Carrboro, The Plant
            # NC) cries wolf forever just because its old anchors don't
            # survive the window.
            if source_row.get("published_all_time", 0) == 0:
                reasons.append("raw events arriving but none published in window")
                level = _worse(level, "warn")

    for signal_level, reason in _signal_reasons(source_row, recent_runs, now):
        reasons.append(reason)
        level = _worse(level, signal_level)

    # Quarantine only downgrades an "error" result, and only an "error"
    # result -- a quarantined source that is merely "warn"/"unknown" is left
    # alone, since those levels are already below `quarantined` in
    # `_HEALTH_RANK` and downgrading further would bury a real (if lesser)
    # signal. Checked last, after every other rule has had its say.
    blocked_reason = source_row.get("blocked_reason")
    if blocked_reason and level == "error":
        blocked_since = source_row.get("blocked_since")
        since_note = f" since {blocked_since}" if blocked_since else ""
        reasons.insert(0, f"quarantined{since_note} — known-blocked: {blocked_reason}")
        level = "quarantined"

    return {"level": level, "reasons": reasons}


# ── What the AI steps last tripped over ──────────────────────────────────────
#
# Those steps log a failure and move on to the next event, so the reason only ever
# reached the server log. Kept in the cache: it explains a backlog, and the backlog
# itself is always counted from the database.

_AI_ERROR_KEY = "ingestion:ai-error:{}"


# Batches run once per source, so within one run a source that went through must not
# erase the failure recorded for the source before it.
_AI_ERROR_KEPT = timedelta(hours=6)


def note_ai_result(stage: str, failed: int, last_error: str = "") -> None:
    """Remember why a batch failed, or forget it once a later run goes through."""
    try:
        if failed:
            cache.set(
                _AI_ERROR_KEY.format(stage),
                {"at": timezone.now(), "failed": failed, "error": last_error[:300]},
                timeout=14 * 24 * 3600,
            )
        elif (error := _ai_error(stage)) and timezone.now() - error["at"] > _AI_ERROR_KEPT:
            cache.delete(_AI_ERROR_KEY.format(stage))
    except Exception:
        logger.exception("Could not record the %s result", stage)


def _ai_error(stage: str) -> dict | None:
    try:
        return cache.get(_AI_ERROR_KEY.format(stage))
    except Exception:
        logger.exception("Could not read the last %s result", stage)
        return None


# ── The admin page ───────────────────────────────────────────────────────────


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _job_check(title: str, task_name: str, source_types: tuple[str, ...], now) -> dict:
    """Was the daily job sent, and is there evidence that a worker did it?"""
    from django_celery_beat.models import PeriodicTask

    check = {"title": title, "level": "error"}
    if not EventSource.objects.filter(active=True, source_type__in=source_types).exists():
        return check | {"level": "unknown", "detail": "No active sources of this kind."}

    task = PeriodicTask.objects.filter(name=task_name).first()
    if task is None:
        return check | {"detail": "This daily job is missing from the schedule."}
    if not task.enabled:
        return check | {"detail": "This daily job is switched off under Periodic Tasks."}

    last_try = (
        SourceRun.objects.filter(source__source_type__in=source_types)
        .exclude(trigger="probe")
        .aggregate(at=Max("started_at"))["at"]
    )
    # With polling spread over several days, a day with no source due is normal.
    quiet_limit = JOB_LATE_AFTER + timedelta(days=_assumed_shard_count() - 1)
    if last_try is None or now - last_try > quiet_limit:
        seen = f"since {last_try:%b %-d, %Y}" if last_try else "yet"
        return check | {"detail": f"No site has been checked {seen}. The worker may be down."}
    if task.last_run_at is None or now - task.last_run_at > JOB_LATE_AFTER:
        return check | {"detail": "The scheduler has not started this job in over a day."}
    return check | {"level": "ok", "detail": f"Last checked a site {last_try:%b %-d, %Y}."}


def _backlog_check(title: str, stage: str, waiting: int, oldest, now) -> dict:
    error = _ai_error(stage)
    why = f" Last error: {error['error']}" if error else ""
    if oldest is not None and now - oldest > STUCK_AFTER:
        return {
            "title": title,
            "level": "error",
            "detail": f"{_plural(waiting, 'event')} waiting, the oldest since "
            f"{oldest:%b %-d, %Y}.{why}",
        }
    if error:
        return {
            "title": title,
            "level": "warn",
            "detail": f"{_plural(error['failed'], 'event')} failed on {error['at']:%b %-d}.{why}",
        }
    if waiting:
        detail = f"{_plural(waiting, 'event')} waiting for the next daily run."
    else:
        detail = "Nothing is waiting."
    return {"title": title, "level": "ok", "detail": detail}


def _publish_check(now) -> dict:
    check = {"title": "Put events on the site"}
    unpublished = StagedEvent.objects.filter(
        status="approved", published_event__isnull=True, updated_at__lt=now - STUCK_AFTER
    ).count()
    if unpublished:
        return check | {
            "level": "error",
            "detail": f"{_plural(unpublished, 'approved event')} never went live. "
            "Use Publish Approved in the menu.",
        }
    newest = StagedEvent.objects.filter(
        published_event__isnull=False, raw_event__isnull=False
    ).aggregate(at=Max("created_at"))["at"]
    if newest is None:
        return check | {"level": "warn", "detail": "No event from a source is live."}
    # A day or two with nothing new is ordinary; a week across every source is not.
    level = "error" if now - newest > timedelta(days=7) else "ok"
    return check | {"level": level, "detail": f"Newest event added {newest:%b %-d, %Y}."}


def _review_check() -> dict:
    held = StagedEvent.objects.filter(status="pending", safety_score__isnull=False).count()
    no_town = StagedEvent.objects.filter(status="skipped_no_town").count()
    parts = []
    if held:
        parts.append(f"{_plural(held, 'event')} held by the safety check, waiting for you")
    if no_town:
        parts.append(f"{_plural(no_town, 'event')} left out because we couldn't match their town")
    return {
        "title": "Waiting for a person",
        "level": "warn" if held or no_town >= _NO_TOWN_WORTH_A_LOOK else "ok",
        "detail": f"{'; '.join(parts)}." if parts else "Nothing needs a decision.",
    }


def _source_reports(now) -> list[dict]:
    sources = list(EventSource.objects.exclude(source_type__in=("direct", "email")))
    ids = [s.id for s in sources]
    signals = source_signals("default", ids, now)
    imports = last_imports("default", ids)

    runs: dict[int, list] = {sid: [] for sid in ids}
    for run in (
        SourceRun.objects.filter(source_id__in=ids, started_at__gte=now - timedelta(days=60))
        .exclude(trigger="probe")
        .exclude(status="skipped")
        .order_by("-started_at")
        .values("source_id", "status", "started_at", "finished_at", "error_message")
    ):
        if len(runs[run["source_id"]]) < _RECENT_RUNS_PER_SOURCE:
            runs[run["source_id"]].append(run)

    upcoming = dict(
        Event.objects.filter(date__gte=now).values_list("source_name").annotate(n=Count("pk"))
    )

    reports = []
    for source in sources:
        last_import = max(
            filter(None, (signals[source.id]["last_import_dt"], imports.get(source.id))),
            default=None,
        )
        # Zero-raw and zero-published windows are the monitor's own drill-down;
        # here the quiet and stuck rules cover the same ground, so they are off.
        row = {
            "active": source.active,
            "source_type": source.source_type,
            "poll_interval_hours": source.poll_interval_hours,
            "last_polled_dt": source.last_polled,
            "created_at": source.created_at,
            "raw_count": 1,
            "funnel": {"published": 1},
            "blocked_reason": source.blocked_reason,
            "blocked_since": source.blocked_since,
            **signals[source.id],
            "last_import_dt": last_import,
        }
        health = source_health(row, runs[source.id], now)
        latest = runs[source.id][0] if runs[source.id] else None
        failed = latest is not None and latest["status"] in ("failed", "refused")
        summary = _hint(latest["error_message"]) if latest and failed else ""
        if (
            source.active
            and source.source_type in ("http", "scraper")
            and get_scraper(source.scraper_key) is None
        ):
            health["level"] = "error"
            summary = _hint("unknown_scraper_key")
        reports.append(
            {
                "id": source.id,
                "name": source.name,
                "url": redact_urls(source.url),
                "level": health["level"],
                "summary": summary,
                # The summary already says what the hint in brackets says.
                "reasons": [
                    reason.replace(f" ({summary})", "") if summary else reason
                    for reason in health["reasons"]
                ],
                "last_import": last_import,
                "upcoming": upcoming.get(source.name, 0),
            }
        )
    reports.sort(key=lambda r: (_HEALTH_RANK[r["level"]], r["name"].lower()))
    return reports


def pipeline_report(now=None) -> dict:
    """Everything the Ingestion health page shows. Queries only when the page is opened."""
    now = now or timezone.now()
    raw_waiting = RawEvent.objects.filter(processed=False).aggregate(
        n=Count("id"), oldest=Min("created_at")
    )
    unscored = StagedEvent.objects.filter(status="pending", safety_score__isnull=True).aggregate(
        n=Count("id"), oldest=Min("created_at")
    )
    steps = [
        _job_check("Check websites", "scrape-sources-daily", ("http", "scraper"), now),
        _job_check("Check calendar feeds", "ingest-events-daily", ("ics",), now),
        _backlog_check(
            "Clean up events with AI", "standardize", raw_waiting["n"], raw_waiting["oldest"], now
        ),
        _backlog_check("Safety check", "safety", unscored["n"], unscored["oldest"], now),
        _publish_check(now),
        _review_check(),
    ]
    sources = _source_reports(now)
    bad = ("error", "warn", "quarantined")
    return {
        "now": now,
        "steps": steps,
        "sources": sources,
        "broken_steps": sum(s["level"] in bad for s in steps),
        "broken_sources": sum(s["level"] in bad for s in sources),
        "active_sources": sum(s["level"] != "inactive" for s in sources),
        "upcoming": Event.objects.filter(date__gte=now).count(),
    }
