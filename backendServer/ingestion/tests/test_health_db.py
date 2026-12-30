"""Each case here is a failure that must not be reported as healthy."""

from datetime import timedelta
from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, tag
from django.urls import reverse
from django.utils import timezone
from django_celery_beat.models import PeriodicTask

from events.models import Event, Town
from ingestion.health import pipeline_report
from ingestion.importers.ics_importer import poll_all_ics_sources
from ingestion.importers.scraper_importer import poll_all_scraper_sources
from ingestion.models import EventSource, RawEvent, SourceRun, StagedEvent
from ingestion.safety_scorer import score_all_unscored
from ingestion.services import publish_all_approved
from ingestion.standardizer import standardize_all_unprocessed

EMPTY_ICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nEND:VCALENDAR\r\n"


def _response(status=200, text="", url="https://feed.test/cal"):
    response = requests.Response()
    response.status_code = status
    response._content = text.encode()
    response.url = url
    return response


@tag("db")
class PipelineReportTests(TestCase):
    def setUp(self):
        cache.clear()
        self.now = timezone.now()
        PeriodicTask.objects.filter(
            name__in=("scrape-sources-daily", "ingest-events-daily")
        ).update(last_run_at=self.now - timedelta(hours=1))
        self.source = EventSource.objects.create(
            name="Feed",
            source_type="ics",
            url="https://feed.test/cal",
            last_polled=self.now - timedelta(hours=1),
        )
        EventSource.objects.filter(pk=self.source.pk).update(
            created_at=self.now - timedelta(days=90)
        )

    def _run(self, *, days_ago=0, source=None, **fields):
        started = self.now - timedelta(days=days_ago, hours=3)
        defaults = {"status": "ok", "finished_at": started, "items_new": 1}
        return SourceRun.objects.create(
            source=source or self.source, started_at=started, **(defaults | fields)
        )

    def _raw(self, uid="1", *, age=timedelta(), source=None, **fields):
        raw = RawEvent.objects.create(
            source=source or self.source,
            source_uid=uid,
            raw_title="Concert",
            raw_start_datetime=self.now + timedelta(days=5),
            **fields,
        )
        RawEvent.objects.filter(pk=raw.pk).update(created_at=self.now - age)
        return raw

    def _staged(self, raw, **fields):
        return StagedEvent.objects.create(
            raw_event=raw,
            title="Concert",
            location_name="Hall",
            start_datetime=raw.raw_start_datetime,
            **({"town": "Carrboro"} | fields),
        )

    def _state(self, source=None):
        name = (source or self.source).name
        found = next(s for s in pipeline_report()["sources"] if s["name"] == name)
        return found["level"], " | ".join(found["reasons"])

    def _step(self, title):
        return next(s for s in pipeline_report()["steps"] if s["title"] == title)

    def test_working_source_is_ok(self):
        self._run()
        self.assertEqual(self._state(), ("ok", ""))

    def test_page_that_lists_nothing_is_flagged_on_the_next_run(self):
        EventSource.objects.update(last_polled=None)
        with mock.patch(
            "ingestion.importers.ics_importer.requests.get", return_value=_response(text=EMPTY_ICS)
        ):
            poll_all_ics_sources()
        level, why = self._state()
        self.assertEqual(level, "warn")
        self.assertIn("no upcoming events", why)

    def test_blocked_site_says_so(self):
        site = EventSource.objects.create(
            name="Site",
            source_type="http",
            url="https://visitpittsboro.com/x?key=secret",
            scraper_key="visitpittsboro",
        )
        with (
            mock.patch(
                "ingestion.importers.scraper_importer.requests.get",
                return_value=_response(403),
            ),
            mock.patch("ingestion.importers.scraper_importer._is_public_url", return_value=True),
        ):
            poll_all_scraper_sources()
        level, why = self._state(site)
        self.assertEqual(level, "error")
        self.assertIn("HTTP 403", why)
        report = next(s for s in pipeline_report()["sources"] if s["id"] == site.id)
        self.assertIn("refusing our server", report["summary"])
        self.assertNotIn("secret", why)
        self.assertNotIn("secret", SourceRun.objects.get(source=site).error_message)

    def test_run_killed_half_way_is_an_error(self):
        self._run(finished_at=None)
        self.assertEqual(self._state()[0], "error")

    def test_quiet_source_is_flagged_even_with_old_events_live(self):
        self._run(days_ago=40)
        self._run(items_new=0)
        level, why = self._state()
        self.assertEqual(level, "warn")
        self.assertIn("nothing new since", why)

    def test_good_probe_does_not_hide_a_failing_daily_run(self):
        self._run(days_ago=1, status="failed", error_message="boom")
        self._run(trigger="probe")
        self.assertEqual(self._state()[0], "error")

    def test_deleted_scraper_is_an_error(self):
        site = EventSource.objects.create(
            name="Gone", source_type="http", url="https://x.test", scraper_key="deleted"
        )
        self.assertEqual(self._state(site)[0], "error")

    def test_events_stuck_before_ai_cleanup(self):
        self._run()
        self._raw(age=timedelta(days=3))
        with mock.patch(
            "ingestion.standardizer.standardize_event", side_effect=RuntimeError("429 quota")
        ):
            standardize_all_unprocessed()
        step = self._step("Clean up events with AI")
        self.assertEqual(step["level"], "error")
        self.assertIn("1 event waiting", step["detail"])
        self.assertIn("429 quota", step["detail"])
        self.assertEqual(self._state()[0], "error")

    def test_events_stuck_before_safety_check(self):
        self._run()
        staged = self._staged(self._raw(age=timedelta(days=3), processed=True))
        StagedEvent.objects.filter(pk=staged.pk).update(created_at=self.now - timedelta(days=3))
        with mock.patch("ingestion.safety_scorer.score_event", side_effect=RuntimeError("no")):
            score_all_unscored()
        self.assertEqual(self._step("Safety check")["level"], "error")
        self.assertEqual(self._state()[0], "error")

    def test_one_source_going_through_does_not_erase_anothers_ai_failure(self):
        self._raw()
        with mock.patch("ingestion.standardizer.standardize_event", side_effect=RuntimeError("no")):
            standardize_all_unprocessed()
        with mock.patch("ingestion.standardizer.standardize_event"):
            standardize_all_unprocessed()
        self.assertEqual(self._step("Clean up events with AI")["level"], "warn")

    def test_events_without_a_town_are_flagged_then_recoverable(self):
        self._run()
        for i in range(5):
            self._staged(self._raw(str(i), processed=True), town="", status="skipped_no_town")
        self.assertIn("5 events left out", self._state()[1])

        self.source.default_town, _ = Town.objects.get_or_create(
            slug="cary", defaults={"name": "Cary"}
        )
        self.source.save()
        call_command("reopen_skipped_towns", stdout=mock.Mock())
        self.assertEqual(publish_all_approved()["published"], 5)
        self.assertEqual(Event.objects.filter(town__slug="cary").count(), 5)

    def test_scheduler_sent_the_job_but_no_worker_did_it(self):
        self._run(days_ago=20)
        self.assertEqual(self._step("Check calendar feeds")["level"], "error")
        self._run()
        self.assertEqual(self._step("Check calendar feeds")["level"], "ok")

    def test_scheduler_stopped(self):
        self._run()
        PeriodicTask.objects.filter(name="ingest-events-daily").update(
            last_run_at=self.now - timedelta(days=2)
        )
        self.assertEqual(self._step("Check calendar feeds")["level"], "error")

    def test_publish_marks_every_sources_rows(self):
        Town.objects.get_or_create(slug="carrboro", defaults={"name": "Carrboro"})
        other = EventSource.objects.create(name="B", source_type="ics", url="https://b.test")
        self._staged(self._raw(processed=True), status="approved")
        self._staged(self._raw(source=other, processed=True), status="approved")
        self.assertEqual(publish_all_approved()["removed"], 2)
        self.assertFalse(StagedEvent.objects.filter(status="approved").exists())


@tag("db")
class PipelineHealthPageTests(TestCase):
    def test_staff_only_and_not_green_when_broken(self):
        url = reverse("pipeline-health")
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(
            get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        )
        self.assertContains(self.client.get(url), "no active sources")

        EventSource.objects.create(
            name="Gone", source_type="http", url="https://x.test", scraper_key="deleted"
        )
        page = self.client.get(url)
        self.assertContains(page, "Needs attention: 1 of 1 active sources")
        self.assertNotContains(page, "Every source and every step is working")

    def test_run_action_queues_both_jobs(self):
        self.client.force_login(
            get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        )
        source = EventSource.objects.create(name="S", source_type="ics", url="https://x.test")
        with (
            mock.patch("ingestion.admin.scrape_all_sources_task.delay") as scrape,
            mock.patch("ingestion.admin.run_ingestion_pipeline.delay") as ingest,
        ):
            self.client.post(
                reverse("admin:ingestion_eventsource_changelist"),
                {"action": "run_ingestion_pipeline", "_selected_action": [source.pk]},
            )
        scrape.assert_called_once_with()
        ingest.assert_called_once_with()
