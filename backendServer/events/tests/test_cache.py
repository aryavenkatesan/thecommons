import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, tag
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from events import cache as events_cache
from events.models import Event, Tag
from events.signals import invalidate_after_migrate

from .factories import make_event, make_town


@tag("db")
class EventCacheTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.town = make_town("carrboro", "Carrboro")

    def test_list_is_cached_then_invalidated_on_event_write(self):
        make_event("First", town=self.town)

        first = self.client.get(reverse("events"))
        self.assertEqual(first.data["count"], 1)

        # bulk_create bypasses post_save, so the cache is NOT invalidated.
        Event.objects.bulk_create(
            [
                Event(
                    title="Hidden",
                    town=self.town,
                    date=timezone.now() + timedelta(days=1),
                    venue="V",
                    description="d",
                ),
            ]
        )
        cached = self.client.get(reverse("events"))
        self.assertEqual(cached.data["count"], 1, "second call should be served from cache")

        # A normal create fires post_save -> invalidates the list version.
        make_event("Third", town=self.town)
        fresh = self.client.get(reverse("events"))
        self.assertEqual(fresh.data["count"], 3, "list should repopulate after invalidation")

    def test_towns_cache_invalidated_on_town_write(self):
        # Migration 0004 seeds some towns, so assert a relative increment: a town
        # write must bust the cache so the next read reflects the new row.
        baseline = len(self.client.get(reverse("towns")).data)
        make_town("a-brand-new-town", "Brand New Town")
        self.assertEqual(len(self.client.get(reverse("towns")).data), baseline + 1)


@tag("db")
class NoQueriesWhenWarmTests(TestCase):
    """Public pages must not query Postgres on a warm cache: any query keeps the
    paid database awake for another five minutes."""

    def setUp(self):
        cache.clear()
        self.town = make_town("carrboro", "Carrboro")
        self.event = make_event("Show", town=self.town)
        self.event.tags.add(Tag.objects.create(name="music"))
        self.client.get(reverse("events"))
        self.client.get(reverse("towns"))

    def test_public_endpoints_run_no_queries(self):
        later = (timezone.now() + timedelta(days=180)).isoformat()
        requests = [
            (reverse("events"), {}),
            (reverse("events"), {"tag": "music", "town": "carrboro"}),
            (reverse("events"), {"before": later}),
            (reverse("events"), {"window": "past"}),
            (reverse("event-facets"), {}),
            (reverse("towns"), {}),
            (reverse("one-event", args=[self.event.uuid]), {}),
        ]
        with self.assertNumQueries(0):
            for url, params in requests:
                self.assertEqual(self.client.get(url, params).status_code, 200, (url, params))

    def test_unknown_event_is_404_without_a_query(self):
        with self.assertNumQueries(0):
            response = self.client.get(reverse("one-event", args=[uuid.uuid4()]))
        self.assertEqual(response.status_code, 404)

    def test_new_process_reads_redis_not_postgres(self):
        with patch.object(events_cache, "_local", None), self.assertNumQueries(0):
            self.assertEqual(self.client.get(reverse("events")).data["count"], 1)


@tag("db")
class SnapshotInvalidationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.town = make_town("carrboro", "Carrboro")
        self.event = make_event("Show", town=self.town)
        self._detail()

    def _detail(self):
        return self.client.get(reverse("one-event", args=[self.event.uuid])).data

    def test_tags_set_after_the_event_was_saved_appear(self):
        # Publishing saves the event first and sets its tags second.
        self.event.tags.add(Tag.objects.create(name="music"))
        self.assertEqual(self._detail()["tag_names"], ["music"])

    def test_renamed_tag_and_town_appear(self):
        music = Tag.objects.create(name="music")
        self.event.tags.add(music)
        self._detail()
        music.name = "live-music"
        music.save()
        self.town.slug = "carrboro-nc"
        self.town.save()
        self.assertEqual(self._detail()["tag_names"], ["live-music"])
        self.assertEqual(self._detail()["town"], "carrboro-nc")

    def test_edit_and_delete_appear(self):
        self.event.title = "Renamed"
        self.event.save()
        self.assertEqual(self._detail()["title"], "Renamed")
        url = reverse("one-event", args=[self.event.uuid])
        self.event.delete()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_commit_invalidates_what_was_cached_mid_transaction(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.event.save()
            mid_transaction = events_cache.get_snapshot().version
        self.assertNotEqual(events_cache.get_snapshot().version, mid_transaction)

    def test_migrate_invalidates(self):
        before = events_cache.get_snapshot().version
        invalidate_after_migrate(sender=None)
        self.assertNotEqual(events_cache.get_snapshot().version, before)


@tag("db")
class DateParamTests(TestCase):
    def setUp(self):
        cache.clear()
        make_event("Show", town=make_town("carrboro", "Carrboro"))

    def test_dates_without_a_time_zone_are_accepted(self):
        response = self.client.get(reverse("events"), {"after": "2020-01-01T00:00:00"})
        self.assertEqual(response.data["count"], 1)
