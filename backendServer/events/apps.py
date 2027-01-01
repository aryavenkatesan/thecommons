from django.apps import AppConfig
from django.db.models.signals import post_migrate


class EventsConfig(AppConfig):
    name = "events"

    def ready(self):
        from . import signals  # registers cache-invalidation receivers

        post_migrate.connect(signals.invalidate_after_migrate, sender=self)
