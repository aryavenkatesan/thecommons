# Ingestion rules

Pulls events in from other websites: source → `RawEvent` → `StagedEvent` → `Event`. Walkthrough: [docs/ingestion-pipeline.md](../../docs/ingestion-pipeline.md).

- To add a website we **read** events from, use the `source-creation` skill. (A website we **send** events to is a broadcast site: use `add-broadcast-site`.)
- One scraper per file in `scraping/scrapers/`, registered in its `__init__.py`.
- Every step must be safe to run twice. The pipeline retries from the top, and `(source, source_uid)` is what prevents duplicates, so keep `source_uid` stable.
- Towns are rows in the `Town` table. An event whose town has no row is held back, not published. Add a town with a data migration.
- Only `auto_publish_safe_events` and `publish_all_approved` create public `Event` rows. Do not publish from anywhere else, because that skips the safety score.
- To fix one source's odd output, change that source's prompt suffix, not the shared prompt.
