"""Patch.com Durham, NC calendar scraper.

Extraction is shared by every Patch city via `PatchScraper` in `patch.py`.
"""

from ingestion.scraping.scrapers.patch import PatchScraper


class PatchdurhamScraper(PatchScraper):
    key = "patchdurham"
    url = "https://patch.com/north-carolina/durham-nc/calendar"
    name = "Patch Durham"
