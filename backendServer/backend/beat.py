"""Beat scheduler that loads every enabled task, whatever hour it runs at."""

from django_celery_beat.schedulers import DatabaseScheduler


class AllTasksScheduler(DatabaseScheduler):
    """DatabaseScheduler minus its "due within two hours" filter.

    The stock query only loads crontab tasks whose hour is within two hours of now,
    which assumes beat re-reads the table every few minutes. Ours sleeps for up to
    CELERY_BEAT_MAX_LOOP_INTERVAL (6h) so Neon can too, so a task outside that window
    was not loaded when it came due and ran at the next wake-up instead: the 18:00 ET
    weekly digest went out at 19:00 or 20:00 ET.
    """

    def enabled_models_qs(self):
        return self.Model.objects.enabled()
