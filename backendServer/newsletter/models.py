import uuid

from django.db import models


class NewsletterSubscriber(models.Model):
    class Frequency(models.TextChoices):
        WEEKLY = "WEEKLY", "Weekly"
        MONTHLY = "MONTHLY", "Monthly"

    email = models.EmailField(unique=True)
    frequency = models.CharField(max_length=10, choices=Frequency.choices, default=Frequency.WEEKLY)
    is_active = models.BooleanField(default=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)
    manage_token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, db_index=True)

    class Meta:
        db_table = "events_newslettersubscriber"

    def __str__(self):
        return f"{self.email} ({self.frequency})"


def digest_frequency(email: str) -> str:
    """What this address actually receives: WEEKLY, MONTHLY or NEVER.

    UserProfile.email_preference can lag behind, since the public form and the
    manage link only change the subscriber row.
    """
    subscriber = NewsletterSubscriber.objects.filter(
        email__iexact=(email or "").strip(), is_active=True
    ).first()
    return subscriber.frequency if subscriber else "NEVER"


class InterestScore(models.Model):
    """How much one reader's recent activity leans toward a town, tag or venue.

    Aggregates only — never store which events were opened (see personalization.py).
    """

    class Kind(models.TextChoices):
        TOWN = "TOWN", "Town"
        TAG = "TAG", "Tag"
        VENUE = "VENUE", "Venue"
        OPENS = "OPENS", "Events opened"

    profile = models.ForeignKey(
        "accounts.UserProfile", on_delete=models.CASCADE, related_name="interest_scores"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    key = models.CharField(max_length=200, blank=True)
    score = models.FloatField()
    updated_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "kind", "key"], name="unique_interest_per_profile"
            )
        ]

    def __str__(self):
        return f"{self.kind}:{self.key} ({self.score:.1f})"
