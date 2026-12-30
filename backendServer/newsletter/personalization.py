"""Digest personalization: learn from a reader's site activity, pick events for them.

Activity is folded into one decaying score per town / tag / venue. Which events
someone opened is deliberately never stored — the privacy policy promises that,
so don't add an event id here.
"""

from collections import Counter
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from newsletter.models import InterestScore, NewsletterSubscriber

ACTION_WEIGHTS = {"ticket": 3.0, "open": 2.0, "filter": 1.0}

HALF_LIFE_DAYS = 30
RETENTION = timedelta(days=90)

MIN_OPENS = 3
MAX_PICKS = 5

Kind = InterestScore.Kind


def _decayed(score: float, updated_at: datetime, now: datetime) -> float:
    age_days = max((now - updated_at).total_seconds(), 0) / 86400
    return score * 0.5 ** (age_days / HALF_LIFE_DAYS)


def should_record(profile) -> bool:
    """Only learn about people who get the digest and haven't switched this off."""
    return (
        profile.personalize_digest
        and NewsletterSubscriber.objects.filter(
            email__iexact=profile.user.email, is_active=True
        ).exists()
    )


def event_interests(event) -> list[tuple[str, str]]:
    interests: list[tuple[str, str]] = [(Kind.TAG, tag.name) for tag in event.tags.all()]
    if event.town:
        interests.append((Kind.TOWN, event.town.slug))
    venue = event.venue.strip().lower()
    if venue:
        interests.append((Kind.VENUE, venue))
    return interests


def record_activity(profile, action: str, interests: list[tuple[str, str]]) -> None:
    now = timezone.now()
    weights = {interest: ACTION_WEIGHTS[action] for interest in interests}
    if action == "open":
        weights[(Kind.OPENS, "")] = 1.0

    with transaction.atomic():
        # Sorted so two simultaneous requests lock rows in the same order.
        for (kind, key), weight in sorted(weights.items()):
            row, created = InterestScore.objects.select_for_update().get_or_create(
                profile=profile,
                kind=kind,
                key=key,
                defaults={"score": weight, "updated_at": now},
            )
            if created:
                continue
            # OPENS is a plain counter for the MIN_OPENS threshold, so it doesn't decay.
            previous = row.score if kind == Kind.OPENS else _decayed(row.score, row.updated_at, now)
            row.score = previous + weight
            row.updated_at = now
            row.save(update_fields=["score", "updated_at"])


def forget_activity(profile) -> None:
    InterestScore.objects.filter(profile=profile).delete()


def purge_stale_scores() -> int:
    return InterestScore.objects.filter(updated_at__lt=timezone.now() - RETENTION).delete()[0]


def _affinities(profile) -> tuple[dict[str, dict[str, float]], float]:
    """Return ({kind: {key: share of that kind's total}}, number of opens)."""
    now = timezone.now()
    scores: dict[str, dict[str, float]] = {Kind.TOWN: {}, Kind.TAG: {}, Kind.VENUE: {}}
    opens = 0.0
    for row in InterestScore.objects.filter(profile=profile, updated_at__gte=now - RETENTION):
        if row.kind == Kind.OPENS:
            opens = row.score
        else:
            scores[row.kind][row.key] = _decayed(row.score, row.updated_at, now)

    for by_key in scores.values():
        total = sum(by_key.values())
        for key in by_key:
            by_key[key] /= total
    return scores, opens


def _rank_by_activity(events: list, affinities: dict[str, dict[str, float]]) -> list:
    # A tag most of this digest carries (e.g. "evenings") says little about taste.
    tag_counts = Counter(tag.name for event in events for tag in event.tags.all())

    def score(event) -> float:
        total = 0.0
        for kind, key in event_interests(event):
            weight = 1 - tag_counts[key] / len(events) if kind == Kind.TAG else 1.0
            total += weight * affinities[kind].get(key, 0.0)
        return total

    scored = [(score(event), event) for event in events]
    matching = [(value, event) for value, event in scored if value > 0]
    # Stable sort: equal scores stay in date order.
    return [event for _, event in sorted(matching, key=lambda pair: -pair[0])]


def split_picks(events: list, profile) -> tuple[list, list, str]:
    """Split date-ordered events into (picks, the rest, why they were picked).

    Nothing is ever dropped: picks + rest is always every event passed in.
    """
    if profile is None or not profile.personalize_digest:
        return [], events, ""

    affinities, opens = _affinities(profile)
    if opens >= MIN_OPENS:
        ranked = _rank_by_activity(events, affinities)
        reason = "activity"
    else:
        ranked = [e for e in events if e.town and e.town.slug == profile.primary_city]
        reason = "town"

    # At most half, so a short digest isn't swallowed by its own highlights.
    limit = min(MAX_PICKS, len(events) // 2)
    picks: list = []
    seen_titles = set()
    for event in ranked:
        if len(picks) == limit:
            break
        title = event.title.strip().lower()
        if title not in seen_titles:  # a daily recurring event gets one slot, not five
            seen_titles.add(title)
            picks.append(event)

    if not picks:
        return [], events, ""
    picked_ids = {event.pk for event in picks}
    picks.sort(key=lambda event: event.date)
    return picks, [e for e in events if e.pk not in picked_ids], reason
