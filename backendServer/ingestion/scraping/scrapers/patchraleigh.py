"""Patch.com Raleigh, NC calendar scraper.

Extraction is shared by every Patch city via `PatchScraper` in `patch.py`.
"""

from ingestion.scraping.scrapers.patch import PatchScraper


class PatchraleighScraper(PatchScraper):
    key = "patchraleigh"
    url = "https://patch.com/north-carolina/raleigh/calendar"
    name = "Patch Raleigh"
