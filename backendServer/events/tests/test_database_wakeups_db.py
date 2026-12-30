"""Timed jobs must not wake the paid database more often than they need to, and
sleeping longer must not make scheduled tasks late."""

import io
from datetime import timedelta
from unittest.mock import patch

from celery import current_app
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, tag
from django.utils import timezone
from django_celery_beat.models import CrontabSchedule, PeriodicTask

from events.management.commands import healthcheck


@tag("db")
class BeatLoadsEveryTaskTests(TestCase):
    def test_task_due_hours_from_now_is_loaded(self):
        self.assertEqual(current_app.conf.beat_scheduler, "backend.beat:AllTasksScheduler")
        from backend.beat import AllTasksScheduler

        # Four hours ahead: inside beat's 6h sleep, outside the stock 2h filter.
        due = timezone.now() + timedelta(hours=4)
        crontab = CrontabSchedule.objects.create(minute="0", hour=str(due.hour), timezone="UTC")
        PeriodicTask.objects.create(name="due-in-4h", task="events.tasks.ping", crontab=crontab)
        PeriodicTask.objects.create(
            name="switched-off", task="events.tasks.ping", crontab=crontab, enabled=False
        )

        loaded = AllTasksScheduler(current_app, lazy=True).all_as_schedule()

        self.assertIn("due-in-4h", loaded)
        self.assertNotIn("switched-off", loaded)


@tag("db")
class HealthcheckReuseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        PeriodicTask.objects.update(last_run_at=timezone.now())

    def _run(self, *args):
        out = io.StringIO()
        ok = (healthcheck.OK, "stub", "ok")
        with (
            patch.object(healthcheck.Command, "_check_redis_broker", return_value=ok),
            patch.object(healthcheck.Command, "_check_celery_worker", return_value=ok),
            patch.object(healthcheck.Command, "_check_email", return_value=ok),
        ):
            try:
                call_command("healthcheck", *args, stdout=out)
            except SystemExit:
                pass
        return out.getvalue()

    def test_second_run_reuses_passing_results(self):
        self.assertIn("OK|db|", self._run("--reuse-db-results"))
        with self.assertNumQueries(0):
            second = self._run("--reuse-db-results")
        self.assertIn("OK|db|SELECT 1 ok (checked 00m ago)", second)
        self.assertIn("beat:ingest-events-daily", second)

    def test_manual_run_is_always_live(self):
        self._run("--reuse-db-results")
        self.assertNotIn("ago)", self._run())

    def test_failures_are_never_reused(self):
        PeriodicTask.objects.filter(name="ingest-events-daily").update(enabled=False)
        self._run("--reuse-db-results")
        self.assertIsNone(cache.get(healthcheck.DB_RESULTS_CACHE_KEY))

    def test_results_expire_when_the_next_task_is_due(self):
        soon = timezone.now() + timedelta(hours=1)
        crontab = CrontabSchedule.objects.create(
            minute=str(soon.minute), hour=str(soon.hour), timezone="UTC"
        )
        PeriodicTask.objects.create(
            name="due-soon", task="events.tasks.ping", crontab=crontab, last_run_at=timezone.now()
        )
        with patch.object(healthcheck.cache, "set", wraps=cache.set) as spy:
            self._run("--reuse-db-results")
        kept_for = next(
            call.args[2]
            for call in spy.call_args_list
            if call.args[0] == healthcheck.DB_RESULTS_CACHE_KEY
        )
        self.assertLessEqual(kept_for, 3600 + healthcheck.crontab_grace_seconds())
