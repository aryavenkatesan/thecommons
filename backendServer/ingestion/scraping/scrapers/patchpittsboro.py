"""Patch.com Pittsboro, NC calendar scraper.

Extraction is shared by every Patch city via `PatchScraper` in `patch.py`.
"""

from ingestion.scraping.scrapers.patch import PatchScraper


class PatchpittsboroScraper(PatchScraper):
    key = "patchpittsboro"
    url = "https://patch.com/north-carolina/pittsboro-nc/calendar"
    name = "Patch Pittsboro"
