from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import UserProfile
from backend.permissions import BearerTokenAuthentication
from events.models import Event, Tag, Town
from newsletter.email_service import send_newsletter_welcome
from newsletter.personalization import event_interests, record_activity, should_record

from .models import InterestScore, NewsletterSubscriber


@api_view(["POST"])
def subscribe(request):
    email = request.data.get("email", "").strip().lower()
    frequency = request.data.get("frequency", "WEEKLY").upper()

    if not email:
        return Response({"error": "email is required"}, status=status.HTTP_400_BAD_REQUEST)

    if frequency not in ("WEEKLY", "MONTHLY"):
        return Response(
            {"error": "frequency must be WEEKLY or MONTHLY"}, status=status.HTTP_400_BAD_REQUEST
        )

    subscriber, created = NewsletterSubscriber.objects.update_or_create(
        email=email,
        defaults={"frequency": frequency, "is_active": True},
    )

    send_newsletter_welcome(subscriber.email, subscriber.manage_token)

    return Response(
        {"email": subscriber.email, "frequency": subscriber.frequency},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["GET", "PATCH"])
def newsletter_manage(request):
    token = request.query_params.get("token")

    subscriber = None
    if token:
        try:
            subscriber = NewsletterSubscriber.objects.filter(manage_token=token).first()
        except ValidationError:
            subscriber = None

    if subscriber is None:
        return Response({"error": "Unknown or invalid token."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "PATCH":
        frequency = (request.data.get("frequency") or "").upper()
        if frequency not in ("WEEKLY", "MONTHLY", "NEVER"):
            return Response(
                {"error": "frequency must be WEEKLY, MONTHLY, or NEVER"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if frequency == "NEVER":
            subscriber.is_active = False
        else:
            subscriber.frequency = frequency
            subscriber.is_active = True
        subscriber.save()

    return Response(
        {
            "email": subscriber.email,
            "frequency": subscriber.frequency,
            "is_active": subscriber.is_active,
        }
    )


def _activity_interests(data) -> list[tuple[str, str]] | None:
    """Resolve the request to known interests; None when it names nothing real."""
    if data.get("action") in ("open", "ticket"):
        try:
            event = (
                Event.objects.select_related("town")
                .prefetch_related("tags")
                .get(uuid=data.get("event"))
            )
        except (Event.DoesNotExist, ValidationError):
            return None
        return event_interests(event)

    if data.get("action") == "filter":
        town, tag = data.get("town"), data.get("tag")
        if isinstance(town, str) and Town.objects.filter(slug=town).exists():
            return [(InterestScore.Kind.TOWN, town)]
        if isinstance(tag, str) and Tag.objects.filter(name=tag).exists():
            return [(InterestScore.Kind.TAG, tag)]
    return None


@api_view(["POST"])
@authentication_classes([BearerTokenAuthentication])
@permission_classes([IsAuthenticated])
def record_reader_activity(request):
    """Fold one event open, ticket click or filter into the reader's digest interests.

    Answers 204 whether or not anything was recorded, so the site doesn't need
    to know who subscribes or has personalization switched off.
    """
    interests = _activity_interests(request.data)
    if interests is None:
        return Response({"error": "Unknown activity."}, status=status.HTTP_400_BAD_REQUEST)

    profile = UserProfile.objects.filter(user_id=request.user.id).select_related("user").first()
    if profile is not None and should_record(profile):
        record_activity(profile, request.data["action"], interests)
    return Response(status=status.HTTP_204_NO_CONTENT)
