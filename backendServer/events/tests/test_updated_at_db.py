from datetime import UTC, datetime

from django.core.cache import cache
from django.test import TestCase, tag
from django.urls import reverse

from events.models import Event
from events.serializers import EventSerializer

from .factories import make_event

LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)


@tag("db")
class EventUpdatedAtTests(TestCase):
    def setUp(self):
        cache.clear()
        self.event = make_event()
        Event.objects.update(updated_at=LONG_AGO)
        self.event.refresh_from_db()

    def test_saving_changes_it_and_reading_does_not(self):
        resp = self.client.get(reverse("one-event", args=[self.event.uuid]))
        self.assertEqual(datetime.fromisoformat(resp.data["updated_at"]), LONG_AGO)
        self.event.refresh_from_db()
        self.assertEqual(self.event.updated_at, LONG_AGO)

        self.event.title = "New title"
        self.event.save()
        self.event.refresh_from_db()
        self.assertGreater(self.event.updated_at, LONG_AGO)

    def test_clients_cannot_set_it(self):
        serializer = EventSerializer(
            self.event, data={"updated_at": "2030-01-01T00:00:00Z"}, partial=True
        )
        serializer.is_valid(raise_exception=True)
        self.assertNotIn("updated_at", serializer.validated_data)
