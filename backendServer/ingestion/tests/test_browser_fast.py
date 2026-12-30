from unittest import mock

from django.test import SimpleTestCase, tag

from ingestion.scraping import browser as browser_module
from ingestion.scraping.browser import PlaywrightError, render_page

SENTINEL_HTML = "<html><body>rendered</body></html>"


def _mock_sync_playwright(page):
    """Build a MagicMock standing in for `sync_playwright()` whose `with` block
    yields a fake `p` such that `p.chromium.launch(...).new_context(...).new_page()`
    returns `page`.
    """
    browser = mock.MagicMock()
    browser.new_context.return_value.new_page.return_value = page

    p = mock.MagicMock()
    p.chromium.launch.return_value = browser

    sp = mock.MagicMock()
    sp.__enter__.return_value = p
    return mock.MagicMock(return_value=sp), browser


@tag("fast")
class RenderPageTests(SimpleTestCase):
    def test_returns_rendered_html(self):
        page = mock.MagicMock()
        page.content.return_value = SENTINEL_HTML
        sync_playwright_mock, browser = _mock_sync_playwright(page)

        with mock.patch("ingestion.scraping.browser.sync_playwright", sync_playwright_mock):
            result = render_page("https://example.com")

        self.assertEqual(result, SENTINEL_HTML)
        page.goto.assert_called_once()
        browser.close.assert_called_once()

    def test_error_returns_empty_string_and_closes_browser(self):
        page = mock.MagicMock()
        page.goto.side_effect = RuntimeError("boom")
        sync_playwright_mock, browser = _mock_sync_playwright(page)

        with mock.patch("ingestion.scraping.browser.sync_playwright", sync_playwright_mock):
            result = render_page("https://example.com")

        self.assertEqual(result, "")
        browser.close.assert_called_once()


class _ListPage:
    """A list that swaps its items in place, the way Visit Chapel Hill's does."""

    url = "https://example.com"

    def __init__(self, pages, fails_after=None):
        self.pages, self.at, self.fails_after = pages, 0, fails_after

    def goto(self, *args, **kwargs):
        pass

    wait_for_selector = wait_for_timeout = goto

    def content(self):
        return self.pages[0]

    def query_selector(self, selector):
        if self.at + 1 == len(self.pages):
            return None
        return mock.Mock(evaluate=lambda js: setattr(self, "at", self.at + 1))

    def evaluate(self, js, arg):
        return self.pages[self.at]

    def wait_for_function(self, js, arg, timeout):
        if self.fails_after == self.at:
            raise PlaywrightError("timed out")

    def eval_on_selector_all(self, selector, js):
        return self.pages[self.at]


@tag("fast")
class FollowingPagesTests(SimpleTestCase):
    def _render(self, page, **kwargs):
        sync_playwright_mock, _ = _mock_sync_playwright(page)
        with mock.patch("ingestion.scraping.browser.sync_playwright", sync_playwright_mock):
            return render_page(page.url, wait_selector=".item", **kwargs)

    def test_reads_every_page_only_when_asked(self):
        self.assertEqual(self._render(_ListPage(["a", "b", "c"]), next_selector=".next"), "abc")
        self.assertEqual(self._render(_ListPage(["a", "b", "c"])), "a")

    def test_keeps_what_it_read_when_a_later_page_fails(self):
        with self.assertLogs("ingestion", "WARNING"):
            html = self._render(_ListPage(["a", "b", "c"], fails_after=2), next_selector=".next")
        self.assertEqual(html, "ab")

    def test_stops_at_the_cap_and_says_so(self):
        with (
            mock.patch.object(browser_module, "MAX_LIST_PAGES", 2),
            self.assertLogs("ingestion", "WARNING") as logs,
        ):
            html = self._render(_ListPage(["a", "b", "c"]), next_selector=".next")
        self.assertEqual(html, "ab")
        self.assertIn("more than 2 pages", logs.output[0])
