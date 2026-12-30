"""The event sources we want live, and how to recognise one that already is.

`EventSource` rows exist only in the database, so the code alone can't say which
sites we follow. This list is the code's side of that: `manage.py sync_sources`
compares it with the database and adds only what is missing. Sources already live
in production before this file existed are not listed -- adding a second row for
one would import every event twice.

To add a source: append an entry here, then follow docs/adding-sources.md.
"""

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from ingestion.models import EventSource
from ingestion.scraping.scrapers import get_scraper

# One host serving many unrelated calendars, so a host match says nothing about
# whether two rows are the same source.
_SHARED_HOSTS = {"calendar.google.com", "patch.com", "eventbrite.com", "lu.ma"}


@dataclass(frozen=True)
class CatalogSource:
    name: str
    source_type: str  # "ics" | "http" | "scraper"
    # Blank for http/scraper: the scraper class owns its URL.
    ics_url: str = ""
    scraper_key: str = ""
    # Town slug. Only for a source that covers a single town.
    default_town: str = ""
    # Extra instruction for the AI cleanup step, for a feed that leaves something out.
    prompt_suffix: str = ""

    @property
    def url(self) -> str:
        if self.source_type == "ics":
            return self.ics_url
        return get_scraper(self.scraper_key).url


CATALOG = [
    CatalogSource(
        name="Speakeasy Carrboro",
        source_type="ics",
        ics_url=(
            "https://calendar.google.com/calendar/ical/"
            "c_2c7c15deea70b1fcc8830b6fa63919fbb2d86735551fd446dadd68abf00f7c67"
            "%40group.calendar.google.com/public/basic.ics"
        ),
        default_town="carrboro",
        prompt_suffix=(
            "This is the calendar of Speakeasy, a music venue in Carrboro, NC. The feed "
            "leaves the location blank: use Speakeasy as the location and Carrboro as the town."
        ),
    ),
    CatalogSource(
        name="Downtown Raleigh Alliance",
        source_type="http",
        scraper_key="downtownraleigh",
        default_town="raleigh",
    ),
    CatalogSource(
        name="Durham Central Park",
        source_type="ics",
        ics_url="https://durhamcentralpark.org/events/?ical=1",
        default_town="durham",
    ),
    CatalogSource(
        name="City of Durham",
        source_type="ics",
        ics_url="https://www.durhamnc.gov/common/modules/iCalendar/iCalendar.aspx?catID=14&feed=calendar",
        default_town="durham",
    ),
    CatalogSource(
        name="Visit Chapel Hill",
        source_type="scraper",
        scraper_key="visitchapelhill",
    ),
]


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def normalize_url(url: str) -> tuple:
    """Comparable form of a URL: ignores scheme, `www.`, trailing slash and query order."""
    parts = urlsplit(url.strip())
    return (_host(url), parts.path.rstrip("/").lower(), tuple(sorted(parse_qsl(parts.query))))


def find_existing(entry: CatalogSource, sources: list[EventSource]) -> EventSource | None:
    """The row that already covers `entry`, if any.

    Errs towards finding one. A wrong match costs a source we can add by hand; a
    missed match publishes every one of its events twice.
    """
    host = _host(entry.url)
    for source in sources:
        if entry.scraper_key and source.scraper_key == entry.scraper_key:
            return source
        if normalize_url(source.url) == normalize_url(entry.url):
            return source
        if host not in _SHARED_HOSTS and _host(source.url) == host:
            return source
    return None
