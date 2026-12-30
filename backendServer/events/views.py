from collections import Counter
from datetime import timedelta

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import UserProfile
from backend.permissions import BearerTokenAuthentication, HasCommonsAPIKeyOrUser
from ingestion.models import StagedEvent

from . import cache as events_cache
from .models import Event, Town

PAGE_SIZE = 30


class EventsPagination(PageNumberPagination):
    page_size = PAGE_SIZE
    page_size_query_param = "page_size"
    max_page_size = 100


@api_view(["GET"])
def get_towns(request):
    data = cache.get(events_cache.TOWNS_CACHE_KEY)
    if data is None:
        towns = Town.objects.all().order_by("name")
        data = [{"slug": t.slug, "name": t.name} for t in towns]
        cache.set(events_cache.TOWNS_CACHE_KEY, data, events_cache.SNAPSHOT_TTL)
    return Response(data)


def _parse_aware(value):
    parsed = parse_datetime(value)
    if parsed and timezone.is_naive(parsed):
        return timezone.make_aware(parsed)
    return parsed


def _filtered_events(request):  # noqa: C901  # query-param filtering; complexity is inherent
    """
    Shared window/date filtering for the events list and facet-count endpoints.

    Filters the cached snapshot (see cache.py), so it never queries the database
    on a warm cache. Returns `(events, is_past_window)`, soonest event first.

    Query params (applied in priority order — after/before/include_past override window):
      after        ISO datetime — events on or after this datetime
      before       ISO datetime — events on or before this datetime
      include_past bool        — include all past events (no lower bound)
      window       default | past | future
                   default: now <= date <= now + 90 days if ≥30 events exist there,
                            otherwise date >= now (fills page from all future events)
                   past:    date < now
                   future:  date > now + 90 days
      tag          repeatable (?tag=a&tag=b) — AND within the group: an event must
                   carry every requested tag, not just one of them
      town         repeatable (?town=a&town=b) — OR within the group
    """
    now = timezone.now()
    ninety_days_out = now + timedelta(days=90)

    events = events_cache.get_snapshot().events

    include_past = request.query_params.get("include_past", "").lower() == "true"
    after_param = request.query_params.get("after")
    before_param = request.query_params.get("before")
    window = request.query_params.get("window", "").lower()
    is_past_window = False  # only set by the unqualified window=past branch below

    # after/before/include_past are explicit overrides; window applies only when none are set
    if after_param or before_param or include_past:
        if after_param:
            after_dt = _parse_aware(after_param)
            if after_dt:
                events = [e for e in events if e.date >= after_dt]
        elif not include_past:
            events = [e for e in events if e.date >= now]

        if before_param:
            before_dt = _parse_aware(before_param)
            if before_dt:
                events = [e for e in events if e.date <= before_dt]
    elif window == "past":
        events = [e for e in events if e.date < now]
        is_past_window = True
    elif window == "future":
        events = [e for e in events if e.date > ninety_days_out]
    else:  # 'default' or unset — 90-day cap unless fewer than PAGE_SIZE events exist there
        events = [e for e in events if e.date >= now]
        within_90 = [e for e in events if e.date <= ninety_days_out]
        if len(within_90) >= PAGE_SIZE:
            events = within_90

    # Known mismatch (accepted, not a bug): the sidebar's per-tag facet counts are
    # computed independently per tag, so a 2-tag AND selection can legitimately return
    # fewer events than either individual facet count suggests.
    tags = set(request.query_params.getlist("tag"))
    if tags:
        events = [e for e in events if tags <= e.tags]

    towns = set(request.query_params.getlist("town"))
    if towns:
        events = [e for e in events if e.town in towns]

    return events, is_past_window


@api_view(["GET"])
def get_all(request):
    """
    List published events (paginated, page_size=30).

    See `_filtered_events` for the supported query params.
    """
    events, is_past_window = _filtered_events(request)
    if is_past_window:
        events = events[::-1]

    paginator = EventsPagination()
    page = paginator.paginate_queryset(events, request)
    return paginator.get_paginated_response([e.data for e in page])


@api_view(["GET"])
def get_facets(request):
    """
    Facet counts (towns, tags) over the full filtered event set — unpaginated.

    Accepts the same window/date query params as `get_all`. Used by the
    frontend sidebar so counts reflect the whole filtered result, not just the
    current page.
    """
    events, _is_past_window = _filtered_events(request)
    return Response(
        {
            "towns": Counter(e.town for e in events if e.town),
            "tags": Counter(tag for e in events for tag in e.tags),
        }
    )


@api_view(["GET", "DELETE"])
@authentication_classes([BearerTokenAuthentication])
def get_one(request, event_id):
    if request.method == "DELETE":
        event = get_object_or_404(Event, uuid=event_id)
        if not getattr(request.user, "is_authenticated", False):
            return Response(
                {"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED
            )
        if event.created_by_id != request.user.id:
            return Response(
                {"error": "You can only delete your own events."}, status=status.HTTP_403_FORBIDDEN
            )
        event.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    cached = events_cache.get_snapshot().by_uuid.get(str(event_id))
    if cached is None:
        raise NotFound("No Event matches the given query.")
    return Response(cached.data)


def _coerce_price(value):
    """Normalize a submitted price, keeping 0 (free) distinct from "no price given".

    A plain `value or None` collapses 0 to NULL, which loses the difference between a
    deliberately free event and one whose price was never entered.
    """
    if value is None or value == "":
        return None
    return value


@api_view(["GET", "PATCH", "DELETE"])
@authentication_classes([BearerTokenAuthentication])
@permission_classes([IsAuthenticated])
def manage_staged_event(request, event_id):  # noqa: C901  # multi-method CRUD view; complexity is inherent
    staged = get_object_or_404(StagedEvent, id=event_id, submitted_by=request.user)

    if request.method == "DELETE":
        staged.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    if request.method == "GET":
        return Response(
            {
                "id": staged.id,
                "title": staged.title,
                "venue": staged.location_name,
                "town": staged.town,
                "date": staged.start_datetime.isoformat() if staged.start_datetime else None,
                "description": staged.description,
                "price": str(staged.price) if staged.price is not None else "",
                "link": staged.link,
                "tags": staged.tags,
                "status": staged.status,
            }
        )

    # PATCH
    data = request.data
    if "title" in data:
        staged.title = data["title"]
    if "venue" in data:
        staged.location_name = data["venue"]
    if "town" in data:
        staged.town = data["town"]
    if "date" in data:
        dt = parse_datetime(data["date"])
        if dt:
            staged.start_datetime = dt
    if "description" in data:
        staged.description = data["description"]
    if "price" in data:
        staged.price = _coerce_price(data["price"])
    if "link" in data:
        staged.link = data["link"]
    if "tags" in data:
        staged.tags = data["tags"]
    staged.save()
    return Response({"id": staged.id, "status": staged.status})


@api_view(["POST"])
@authentication_classes([BearerTokenAuthentication])
@permission_classes([HasCommonsAPIKeyOrUser])
def create_event(request):
    data = request.data

    required = ["title", "town", "venue", "date", "description"]
    missing = [f for f in required if not data.get(f)]
    if missing:
        return Response(
            {"error": f"Missing fields: {', '.join(missing)}"}, status=status.HTTP_400_BAD_REQUEST
        )

    submitted_by = request.user if getattr(request.user, "is_authenticated", False) else None

    staged = StagedEvent.objects.create(
        title=data["title"],
        town=data["town"],
        location_name=data["venue"],
        start_datetime=data["date"],
        description=data["description"],
        price=_coerce_price(data.get("price")),
        link=data.get("link", ""),
        tags=data.get("tags", []),
        status="pending",
        submitted_by=submitted_by,
    )

    return Response({"id": staged.id, "status": staged.status}, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@authentication_classes([BearerTokenAuthentication])
@permission_classes([IsAuthenticated])
def get_my_events(request):
    user = request.user

    staged_qs = StagedEvent.objects.filter(submitted_by=user).order_by("-created_at")
    published_qs = Event.objects.filter(created_by=user).order_by("-date")

    results = []

    for s in staged_qs:
        results.append(
            {
                "id": str(s.id),
                "title": s.title,
                "date": s.start_datetime.isoformat() if s.start_datetime else None,
                "venue": s.location_name,
                "status": s.status,
            }
        )

    for e in published_qs:
        results.append(
            {
                "id": str(e.uuid),
                "title": e.title,
                "date": e.date.isoformat() if e.date else None,
                "venue": e.venue,
                "status": "published",
            }
        )

    results.sort(key=lambda x: x["date"] or "", reverse=True)

    return Response(results)


@api_view(["GET"])
@authentication_classes([BearerTokenAuthentication])
@permission_classes([IsAuthenticated])
def get_my_profile(request):
    profile = UserProfile.objects.filter(user_id=request.user.id).select_related("user").first()
    if profile is None:
        return Response({"detail": "Profile not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(
        {
            "id": profile.user.id,
            "email": profile.user.email,
            "business_name": profile.user.name,
            "user_type": profile.user_type,
            "primary_city": profile.primary_city,
            "address": profile.address,
            "email_preference": profile.email_preference,
        }
    )
