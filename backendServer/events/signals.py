"""Cache invalidation on writes to the cached read models.

Registered in EventsConfig.ready(). The event snapshot embeds town slugs and tag
names, so town and tag writes invalidate it too.
"""

import logging

from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from . import cache as events_cache
from .models import Event, Tag, Town

logger = logging.getLogger(__name__)


@receiver([post_save, post_delete], sender=Event)
@receiver([post_save, post_delete], sender=Tag)
@receiver(m2m_changed, sender=Event.tags.through)
def invalidate_events(sender, **kwargs):
    events_cache.invalidate_events()


@receiver([post_save, post_delete], sender=Town)
def invalidate_towns_and_events(sender, **kwargs):
    events_cache.invalidate_towns()
    events_cache.invalidate_events()


def invalidate_after_migrate(sender, **kwargs):
    """Data migrations use historical models, which don't fire the signals above.
    Connected per-app in EventsConfig.ready()."""
    try:
        events_cache.invalidate_towns()
        events_cache.invalidate_events()
    except Exception:  # noqa: BLE001 — `migrate` must work without Redis
        logger.warning("Could not clear the event cache after migrate", exc_info=True)
