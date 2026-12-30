"""Fill every supported calendar form with the real browser extension, and
screenshot the result, without being able to submit anything.

    scripts/qa-stack.sh up                             # serves the test poster
    cd backendServer
    uv run python manage.py qa_broadcast_fill          # every recipe-enabled site
    uv run python manage.py qa_broadcast_fill --site visit_raleigh
    uv run python manage.py qa_broadcast_fill --self-test   # local mock form only

Loads broadcastExtension/ unpacked into Chromium, sends it each adapter's recipe
from the SPA's origin (the same "fill" port broadcastWeb uses), then reads every
field back. Writes <site>.jpg, results.json and broadcast-qa.html (one file with
the screenshots inside, easy to send) to --out.

It loads third-party sites, so it runs on purpose only, never in CI. Nothing can
be submitted: broadcast/qa_guard/ is a second extension that blocks every
POST/PUT/PATCH/DELETE in the browser and cancels form submits; plain GETs still
load. Playwright's own request interception is not enough, because it does not see
tabs that an extension opens. Each run first proves both halves of the guard on
the local mock form, and stops if anything gets through.
"""

import base64
import html
import json
import pathlib
import re
import shutil
import tempfile
import urllib.request
from datetime import datetime, timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from broadcast.adapters import _helpers as h
from broadcast.adapters import enabled_adapters
from broadcast.runner import CHROMIUM_ARGS
from broadcast.schema import CanonicalEvent

GUARD_DIR = pathlib.Path(__file__).resolve().parents[2] / "qa_guard"
EXTENSION_DIR = pathlib.Path(__file__).resolve().parents[4] / "broadcastExtension"
SPA_ORIGIN = "http://localhost:5173"
API_ORIGIN = "http://localhost:8000"
POSTER_URL = f"{API_ORIGIN}/media/qa-poster.jpg"
FILL_TIMEOUT_MS = 120_000

# Same handshake as broadcastWeb: open a "fill" port, wait for "fill-complete".
SEND_FILL_JS = """
([id, recipe, timeout]) => new Promise((resolve) => {
  const port = chrome.runtime.connect(id, { name: "fill" });
  const timer = setTimeout(
    () => resolve({ ok: false, error: "the extension never reported back" }), timeout);
  const done = (result) => { clearTimeout(timer); resolve(result); };
  port.onMessage.addListener((msg) => {
    if (msg.type === "fill-complete") done(msg.summary);
    if (msg.type === "dispatch-error") done({ ok: false, error: msg.error });
  });
  port.onDisconnect.addListener(() => done({ ok: false, error: "extension disconnected" }));
  port.postMessage({ type: "fill", payload: recipe });
})
"""

# What a person would see in each field. null = the field isn't on the page.
READ_BACK_JS = """
(fields) => fields.map(({ selector, type }) => {
  let el = document.querySelector(selector);
  if (!el) return null;
  if (el.tagName === "LABEL") {
    el = document.getElementById(el.getAttribute("for"))
      || el.querySelector("input, textarea, select") || el;
  }
  if (["radio", "checkbox", "terms"].includes(type)) return el.checked ? "checked" : "";
  if (type === "file") return el.files && el.files.length ? el.files[0].name : "";
  if (type === "select_multi") return [...el.selectedOptions].map((o) => o.value).join();
  if (type.startsWith("select2")) return el.nextElementSibling?.innerText || "";
  if (type === "react_select") {
    return (el.closest("[class*='control']") || el.parentElement).innerText;
  }
  if (type === "froala") {
    const frame = el.parentElement.querySelector("iframe.fr-iframe");
    return frame ? frame.contentDocument.body.innerText : el.value || el.innerText;
  }
  return el.value === undefined ? el.innerText : el.value;
})
"""


def sample_event() -> CanonicalEvent:
    """Realistic event that exercises every optional field, always in the future."""
    start = (datetime.now() + timedelta(days=45)).replace(
        hour=19, minute=0, second=0, microsecond=0
    )
    return CanonicalEvent(
        title="QA Test Evening of Music",
        description="Test event used to check form filling.\nIt is never submitted.",
        start_datetime=start,
        end_datetime=start + timedelta(hours=3),
        venue_name="QA Test Hall",
        address_line1="1 Main St",
        city="Raleigh",
        zip="27601",
        locality=["raleigh", "pittsboro"],
        categories=["music", "arts", "food-drink"],
        event_url="https://example.com/qa-event",
        ticket_url="https://example.com/qa-tickets",
        price="12",
        image_url=POSTER_URL,
        organizer_name="QA Test Organizer",
        contact_email="qa@example.com",
        contact_phone="919-555-0100",
    )


def self_test_recipe(ev: CanonicalEvent) -> dict:
    """Recipe for the DEBUG-only mock form, so the tool can be checked offline."""

    def field(selector: str, kind: str, value: str, label: str) -> dict:
        return {"selector": selector, "type": kind, "value": value, "label": label}

    return {
        "site_key": "mock_site",
        "name": "Mock calendar (self-test)",
        "url": f"{API_ORIGIN}/broadcast/mock-form",
        "submit_selector": "button[type='submit']",
        "fields": [
            field("#title", "text", ev.title, "Title"),
            field("#description", "textarea", ev.description, "Description"),
            field("#start-date", "date", h.format_date(ev.start_datetime), "Start date"),
            field("#start-time", "time", h.format_time(ev.start_datetime), "Start time"),
            field("#image", "file", ev.image_url, "Image"),
        ],
    }


def _squash(value: str) -> str:
    return "".join(value.lower().split())


def check_field(field: dict, actual: str | None, unmatched: set[str]) -> dict:
    """Compare what the recipe asked for with what the page now shows."""
    wanted, kind = field["value"], field["type"]
    if actual is None:
        status = "missing"
    elif kind == "manual_widget" or (not wanted and kind == "file"):
        status = "by hand"
    elif kind in ("radio", "checkbox", "terms", "file"):
        status = "ok" if actual else "empty"
    elif not wanted:
        status = "ok"
    elif not actual.strip():
        status = "empty"
    elif kind in ("select2", "select2_multi", "react_select"):
        terms = [wanted] if kind == "select2" else wanted.split(",")
        shown = all(_squash(t) in _squash(actual) for t in terms if t.strip() not in unmatched)
        status = "ok" if shown else "different"
    elif kind == "select_multi":
        status = "ok" if set(wanted.split(",")) == set(actual.split(",")) else "different"
    elif kind == "froala":
        status = "ok" if _squash(wanted) in _squash(actual) else "different"
    else:
        status = "ok" if _squash(wanted) == _squash(actual) else "different"
    return {
        "label": field.get("label") or field["selector"],
        "wanted": wanted,
        "actual": (actual or "").strip(),
        "status": status,
    }


def verdict(ack: dict, fields: list[dict]) -> str:
    if ack.get("error") or not fields or all(f["status"] == "missing" for f in fields):
        return "failed"
    clean = all(f["status"] in ("ok", "by hand") for f in fields)
    if clean and ack.get("ok") and not ack.get("unmatchedTerms"):
        return "filled"
    return "needs a look"


class Command(BaseCommand):
    help = "Fill live calendar forms with the extension and screenshot them. Cannot submit."

    def add_arguments(self, parser):
        parser.add_argument("--site", action="append", help="site_key; repeat for several")
        parser.add_argument("--out", default="/tmp/commons-qa/broadcast", help="output folder")
        parser.add_argument("--headed", action="store_true", help="show the browser")
        parser.add_argument("--self-test", action="store_true", help="local mock form only")

    def handle(self, *args, **options):
        try:
            urllib.request.urlopen(POSTER_URL, timeout=10).close()
        except OSError as exc:
            raise CommandError(
                f"{POSTER_URL} is not reachable. Run scripts/qa-stack.sh up."
            ) from exc

        recipes, skipped = self._recipes(options)
        out = pathlib.Path(options["out"])
        out.mkdir(parents=True, exist_ok=True)

        results = []
        with sync_playwright() as p, tempfile.TemporaryDirectory() as profile:
            self._prove_network_rule(p)
            context = p.chromium.launch_persistent_context(
                profile,
                channel="chromium",  # full Chromium: the headless shell can't load extensions
                headless=not options["headed"],
                viewport={"width": 1280, "height": 900},
                args=[
                    *CHROMIUM_ARGS,
                    f"--disable-extensions-except={EXTENSION_DIR},{GUARD_DIR}",
                    f"--load-extension={EXTENSION_DIR},{GUARD_DIR}",
                ],
            )
            try:
                blocked: list[str] = []
                context.on("requestfailed", lambda request: self._note_blocked(request, blocked))
                context.route(
                    f"{SPA_ORIGIN}/**",
                    lambda route: route.fulfill(content_type="text/html", body="<title>QA</title>"),
                )
                worker = (
                    context.service_workers[0]
                    if context.service_workers
                    else context.wait_for_event("serviceworker")
                )
                extension_id = worker.url.split("/")[2]
                spa = context.new_page()
                spa.goto(SPA_ORIGIN)
                mock = self._fill(context, spa, extension_id, self_test_recipe(sample_event()), out)
                self._prove_guard(context.pages[-1])
                if mock["verdict"] != "filled":
                    raise CommandError(f"self-test: the mock form was not filled: {mock}")
                self.stdout.write("guard self-test passed: submitting is blocked")
                if options["self_test"]:
                    results.append({**mock, "blocked_requests": sorted(set(blocked))})
                for recipe in recipes:
                    blocked.clear()
                    result = self._fill(context, spa, extension_id, recipe, out)
                    result["blocked_requests"] = sorted(set(blocked))
                    results.append(result)
                    self.stdout.write(f"{result['site_key']}: {result['verdict']}")
                    for page in context.pages:
                        if page != spa:
                            page.close()
            finally:
                context.close()

        report = {"sites": results, "not_supported_yet": skipped}
        (out / "results.json").write_text(json.dumps(report, indent=2))
        (out / "broadcast-qa.html").write_text(render(report, out))
        self.stdout.write(f"wrote {out}/broadcast-qa.html")
        if any(r["verdict"] == "failed" for r in results):
            raise CommandError("at least one site could not be filled")

    def _recipes(self, options) -> tuple[list[dict], list[str]]:
        ev = sample_event()
        if options["self_test"]:
            return [], []
        adapters = [a for a in enabled_adapters() if a.key != "mock_site"]
        with_recipe = {a.key: a for a in adapters if a.recipe_fields}
        wanted = options["site"] or list(with_recipe)
        unknown = [key for key in wanted if key not in with_recipe]
        if unknown:
            raise CommandError(f"no extension recipe for {unknown}. Known: {sorted(with_recipe)}")
        skipped = [a.name for a in adapters if a.key not in with_recipe]
        return [with_recipe[key].recipe(ev) for key in wanted], skipped

    @staticmethod
    def _decline_cookies(page) -> None:
        """Clear a cookie banner off the screenshot. Only looks inside the banner,
        so it can't press a button that belongs to the filled form."""
        banner = page.locator(
            ", ".join(f"[{a}*='{w}' i]" for a in ("id", "class") for w in ("cookie", "consent"))
        )
        button = banner.get_by_role("button", name=re.compile("decline|reject", re.I)).first
        if button.is_visible():
            button.click(timeout=2000)

    @staticmethod
    def _note_blocked(request, blocked: list[str]) -> None:
        # Worth reporting: a site that loads its choices with POST would otherwise
        # just look like it has empty fields.
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            blocked.append(f"{request.method} {request.url.split('?')[0]}")

    @staticmethod
    def _prove_guard(page) -> None:
        """`page` is the mock form, in a tab the extension opened, like a real site."""
        page.click("button[type='submit']")
        if page.locator("#confirmation").is_visible():
            raise CommandError("guard self-test: the submit button was not blocked")
        post_got_through = page.evaluate(
            "fetch('/broadcast/submit', { method: 'POST' }).then(() => true, () => false)"
        )
        if post_got_through:
            raise CommandError("guard self-test: a POST got through")

    @staticmethod
    def _prove_network_rule(p) -> None:
        """Submit a real form with the guard's page script removed, so only the
        network rule stands between it and the server."""
        with tempfile.TemporaryDirectory() as tmp:
            guard = pathlib.Path(tmp, "guard")
            shutil.copytree(GUARD_DIR, guard)
            manifest = json.loads((guard / "manifest.json").read_text())
            del manifest["content_scripts"]
            (guard / "manifest.json").write_text(json.dumps(manifest))
            context = p.chromium.launch_persistent_context(
                str(pathlib.Path(tmp, "profile")),
                channel="chromium",
                args=[
                    *CHROMIUM_ARGS,
                    f"--disable-extensions-except={guard}",
                    f"--load-extension={guard}",
                ],
            )
            try:
                page = context.new_page()
                page.goto(f"{API_ORIGIN}/broadcast/mock-form")
                with page.expect_event("requestfailed", lambda r: r.method == "POST", timeout=5000):
                    page.evaluate(
                        """() => {
                          const form = document.createElement("form");
                          form.method = "post";
                          form.action = "/broadcast/submit";
                          document.body.append(form);
                          form.submit();
                        }"""
                    )
            except PlaywrightError as exc:
                raise CommandError("guard self-test: a form POST was not blocked") from exc
            finally:
                context.close()

    def _fill(self, context, spa, extension_id: str, recipe: dict, out: pathlib.Path) -> dict:
        ack: dict[str, Any] = {}
        fields: list[dict] = []
        screenshot = ""
        try:
            with context.expect_page() as opened:
                ack = spa.evaluate(SEND_FILL_JS, [extension_id, recipe, FILL_TIMEOUT_MS])
            page = opened.value
            self._decline_cookies(page)
            page.wait_for_timeout(1000)
            actual = page.evaluate(READ_BACK_JS, recipe["fields"])
            unmatched = {u["term"] for u in ack.get("unmatchedTerms", [])}
            fields = [
                check_field(field, value, unmatched)
                for field, value in zip(recipe["fields"], actual, strict=True)
            ]
            screenshot = f"{recipe['site_key']}.jpg"
            # The review banner floats over whatever field is behind it.
            page.add_style_tag(content="#commons-broadcast-banner { display: none !important }")
            page.screenshot(path=out / screenshot, full_page=True, type="jpeg", quality=80)
        except PlaywrightError as exc:
            ack = {**ack, "ok": False, "error": ack.get("error") or exc.message.splitlines()[0]}
        return {
            "site_key": recipe["site_key"],
            "name": recipe["name"],
            "url": recipe["url"],
            "verdict": verdict(ack, fields),
            "screenshot": screenshot,
            "extension": ack,
            "fields": fields,
        }


def render(report: dict, out: pathlib.Path) -> str:
    """One self-contained review page, screenshots embedded."""
    e = html.escape
    sections = []
    for site in report["sites"]:
        rows = "".join(
            f'<tr class="{e(f["status"].replace(" ", "-"))}"><td>{e(f["label"])}</td>'
            f"<td>{e(f['wanted'])}</td><td>{e(f['actual'])}</td><td>{e(f['status'])}</td></tr>"
            for f in site["fields"]
        )
        notes = [site["extension"].get("error") or ""]
        notes += [
            f"Not in the site's list: {u['term']}"
            for u in site["extension"].get("unmatchedTerms", [])
        ]
        notes += [f"Blocked while testing: {b}" for b in site["blocked_requests"]]
        items = "".join(f"<li>{e(n)}</li>" for n in notes if n)
        shot = ""
        if site["screenshot"]:
            encoded = base64.b64encode((out / site["screenshot"]).read_bytes()).decode()
            shot = f"data:image/jpeg;base64,{encoded}"
        image = (
            f'<img src="{shot}" alt="{e(site["name"])} form after filling">'
            if shot
            else "<p>No screenshot: the form did not open.</p>"
        )
        sections.append(
            f"<section><h2>{e(site['name'])} <span>{e(site['verdict'])}</span></h2>"
            f'<p><a href="{e(site["url"])}">Open the live form</a></p>{image}'
            f"<div class=scroll><table><tr><th>Field</th><th>Expected</th><th>On the page</th>"
            f"<th>Result</th></tr>{rows}</table></div><ul>{items}</ul></section>"
        )
    skipped = ", ".join(report["not_supported_yet"])
    footer = f"<p>Not covered, no autofill yet: {e(skipped)}.</p>" if skipped else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Broadcast QA screenshots</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ font: 16px/1.5 Georgia, serif; background: #f5f0e6; color: #1b1b1b;
  max-width: 960px; margin: 0 auto; padding: 24px 16px; }}
a {{ color: inherit; }}
section {{ border-top: 2px solid #1b1b1b; margin-top: 32px; }}
h2 span {{ font-size: 16px; font-weight: normal; border: 1px solid;
  padding: 2px 8px; margin-left: 8px; }}
img {{ display: block; width: 100%; border: 1px solid #1b1b1b; }}
.scroll {{ overflow-x: auto; margin-top: 16px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
th, td {{ border-bottom: 1px solid #bbb3a3; padding: 6px 8px;
  text-align: left; vertical-align: top; }}
.missing, .empty, .different {{ background: #f3d9d3; }}
</style></head><body>
<h1>Broadcast QA screenshots</h1>
<p>Each form was filled by the extension with a made-up event. Nothing was submitted.</p>
{"".join(sections)}{footer}
</body></html>
"""
