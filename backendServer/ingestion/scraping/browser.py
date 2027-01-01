"""Sync-Playwright page render: renders a JS-heavy page and returns its HTML.

Runs inside a Celery worker / management command (plain sync code — no
asyncio, no ORM). Per-site scrapers in later tickets call `render_page` and
parse the returned HTML string themselves.

No Django ORM inside `sync_playwright()` blocks — see broadcast/runner.py
for why (Playwright keeps an asyncio loop on the thread, which the ORM's
async-aware connection locals mishandle). This module takes plain args and
returns a plain str, so that guardrail is moot here, but the discipline
(one browser per call, always closed) is kept for the same memory-safety
reasons on the 6 GB VM.
"""

import logging

from django.conf import settings
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

logger = logging.getLogger("ingestion")

# Conservative flags for the 6 GB ARM64 VM. Bundled Chromium only —
# never set a branded Chrome channel (unsupported on arm64 Linux).
CHROMIUM_ARGS = ["--disable-dev-shm-usage"]


# A list longer than this is cut off, with a warning. One page a second is slow enough
# not to bother the site.
MAX_LIST_PAGES = 40
_PAGE_PAUSE_MS = 1000

# Which items are showing. Their links, not their text: Visit Raleigh changes the old
# items' text while the next page loads.
_ITEM_LINKS_JS = (
    "sel => [...document.querySelectorAll(sel)]"
    ".map(e => e.querySelector('a[href]')?.href || '').join(' ').trim()"
)


def _following_pages(page, item_selector: str, next_selector: str, timeout_ms: int) -> str:
    """Click through a list that swaps its items in place; return the later pages' items.

    A page that fails to load ends the list early and keeps what was read: the events
    are in date order, so the next run picks up the rest.
    """
    html = ""
    for _ in range(MAX_LIST_PAGES - 1):
        link = page.query_selector(next_selector)
        if link is None:
            return html
        before = page.evaluate(_ITEM_LINKS_JS, item_selector)
        page.wait_for_timeout(_PAGE_PAUSE_MS)
        try:
            # A script click, so a cookie banner over the link can't block it.
            link.evaluate("e => e.click()")
            page.wait_for_function(
                f"([sel, before]) => {{ const now = ({_ITEM_LINKS_JS})(sel);"
                " return now && now !== before; }",
                arg=[item_selector, before],
                timeout=timeout_ms,
            )
        except PlaywrightError:
            logger.warning("Stopped early in the list at %s", page.url, exc_info=True)
            return html
        html += page.eval_on_selector_all(
            item_selector, "items => items.map(e => e.outerHTML).join('')"
        )
    if page.query_selector(next_selector) is not None:
        logger.warning("%s has more than %d pages; the rest was not read", page.url, MAX_LIST_PAGES)
    return html


def render_page(
    url: str,
    *,
    wait_selector: str | None = None,
    next_selector: str | None = None,
    timeout_ms: int | None = None,
) -> str:
    """Render a page with headless Chromium and return its HTML. Returns "" on any error.

    `next_selector` (a list's "next page" link, used with `wait_selector`) also reads the
    pages behind it; their items are added to the end of the returned HTML.
    """
    effective_timeout = timeout_ms if timeout_ms is not None else settings.INGEST_SCRAPER_TIMEOUT_MS
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=settings.INGEST_SCRAPER_HEADLESS, args=CHROMIUM_ARGS
            )
            try:
                context = browser.new_context(user_agent=settings.INGEST_SCRAPER_USER_AGENT)
                page = context.new_page()
                # "domcontentloaded", not "networkidle": ad/analytics-heavy sites
                # (WordPress especially) keep firing background requests that never
                # settle, so networkidle reliably times out and we lose the page.
                # For content that needs JS/XHR, pass `wait_selector` instead.
                page.goto(url, wait_until="domcontentloaded", timeout=effective_timeout)
                if wait_selector:
                    page.wait_for_selector(wait_selector, timeout=effective_timeout)
                html = page.content()
                if wait_selector and next_selector:
                    html += _following_pages(page, wait_selector, next_selector, effective_timeout)
                return html
            finally:
                browser.close()
    except Exception:
        logger.exception("render_page failed for %s", url)
        return ""
