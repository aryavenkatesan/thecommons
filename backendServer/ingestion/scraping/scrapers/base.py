"""Per-site scraper contract: pure `html -> list[RawEventData]`.

Decoupled from the ORM row (like `broadcast/schema.py`'s CanonicalEvent) so
`extract()` can be unit-tested against a saved HTML fixture with no DB, no
browser, and no network.
"""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo


@dataclass
class RawEventData:
    title: str
    start: datetime  # tz-aware
    description: str = ""
    location: str = ""
    end: datetime | None = None
    source_url: str = ""
    source_uid: str = ""  # stable unique id per event


class Scraper:
    key: str
    # The single site this scraper targets. Each scraper is custom-built for one
    # page's markup, so the URL travels with the module and can auto-fill the UI.
    url: str = ""
    # Human-readable English name of the source site, used to attribute published
    # events (Event.source_name) — e.g. "Visit Pittsboro", not "visitpittsboro.com".
    name: str = ""
    # How the HTML this scraper parses has to be fetched, matching
    # EventSource.source_type: "http" when a plain `requests` GET already returns
    # the event markup (server-rendered pages), "scraper" when the markup is only
    # there after client-side JS runs and the page must go through Playwright.
    # Defaults to the browser path since that works for both, at the cost of speed.
    source_type: str = "scraper"
    # CSS selector `render_page` should wait for before snapshotting the DOM.
    # Only needed when the event markup itself is injected by a client-side
    # XHR that fires after "domcontentloaded" (e.g. a widget that calls a REST
    # API on mount) — plain server-rendered pages can leave this None.
    wait_selector: str | None = None
    # CSS selector for the list's "next page" link, for a list that swaps its items in
    # place. It must stop matching on the last page. Needs `wait_selector` to match the
    # items themselves.
    next_selector: str | None = None

    def more_urls(self, now: datetime) -> list[str]:
        """Extra pages to read after `url`, for a site that lists one month at a time."""
        return []

    def extract(self, html: str) -> list[RawEventData]:
        raise NotImplementedError


def next_month_url(base: str, now: datetime) -> str:
    """The Events Calendar (WordPress) address of the month after `now`.

    Its month page stops at the end of the month, so without this a source goes
    nearly empty in the last days of every month.
    """
    local = now.astimezone(ZoneInfo("America/New_York"))
    year, month = (local.year + 1, 1) if local.month == 12 else (local.year, local.month + 1)
    return f"{base}{year}-{month:02d}/"
