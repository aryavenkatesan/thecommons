"""Patch.com Morrisville, NC calendar scraper.

The `/morrisville-nc` landing page has no event data; only its `/calendar` page does.

Extraction is shared by every Patch city via `PatchScraper` in `patch.py`.
"""

from ingestion.scraping.scrapers.patch import PatchScraper


class PatchmorrisvilleScraper(PatchScraper):
    key = "patchmorrisville"
    url = "https://patch.com/north-carolina/morrisville-nc/calendar"
    name = "Patch Morrisville"
