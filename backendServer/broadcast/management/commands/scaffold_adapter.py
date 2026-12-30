"""Step A of the adapter-scaffolding workflow (design doc §10): deterministic
capture of a site's form controls.

    uv run python manage.py scaffold_adapter --url <submission_url> --key <site_key> [--headed]

Writes broadcast/adapters/_scaffold/<site_key>/{schema.json,page.png,adapter.py.draft}.
Step B (turning the draft into a real adapter) is the scaffolding skill —
see broadcast/adapters/_scaffold/SKILL.md.
"""

import json
import pathlib

from django.core.management.base import BaseCommand, CommandError
from playwright.sync_api import sync_playwright

from broadcast.runner import CHROMIUM_ARGS

SCAFFOLD_DIR = pathlib.Path(__file__).resolve().parents[2] / "adapters" / "_scaffold"

CAPTURE_JS = """
() => {
  const controls = [];
  const labelFor = (el) => {
    if (el.id) {
      const lab = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lab) return lab.textContent.trim();
    }
    const wrapping = el.closest("label");
    if (wrapping) return wrapping.textContent.trim();
    return el.getAttribute("aria-label") || el.getAttribute("placeholder") || "";
  };
  const locatorFor = (el, label) => {
    if (label) return `page.get_by_label(${JSON.stringify(label)})`;
    if (el.id) return `page.locator("#" + ${JSON.stringify(el.id)})`;
    if (el.name) return `page.locator(${JSON.stringify(`[name='${el.name}']`)})`;
    return "";
  };
  document.querySelectorAll("input, textarea, select").forEach((el) => {
    if (el.type === "hidden") return;
    const label = labelFor(el);
    const control = {
      tag: el.tagName.toLowerCase(),
      type: el.type || "",
      name: el.name || "",
      id: el.id || "",
      label,
      required: el.required || false,
      locator: locatorFor(el, label),
      selector: el.id
        ? "#" + CSS.escape(el.id)
        : el.name
        ? `${el.tagName.toLowerCase()}[name=${JSON.stringify(el.name)}]`
        : "",
    };
    if (el.tagName === "SELECT") {
      control.options = Array.from(el.options).map((o) => o.textContent.trim());
      control.option_values = Array.from(el.options).map((o) => o.value);
      control.multiple = el.multiple;
    }
    controls.push(control);
  });
  return controls;
}
"""

DRAFT_TEMPLATE = """from broadcast.adapters._generic import ExtensionOnlyAdapter
from broadcast.adapters.base import RecipeField
from broadcast.routing import TRIANGLE, Eligibility


class {class_name}(ExtensionOnlyAdapter):
    key = "{key}"
    name = "TODO"
    submission_url = {url!r}
    # TODO: which towns/categories this calendar accepts (empty = any).
    eligibility = Eligibility(localities=TRIANGLE, categories=frozenset())
    submit_selector = "TODO"
    # TODO: keep the fields we have data for, delete the rest. Never fill a
    # hidden "leave this blank" spam-trap field.
    recipe_fields = [
{field_stubs}
    ]
"""


class Command(BaseCommand):
    help = "Capture a site's submission form (schema.json + page.png + adapter draft)."

    def add_arguments(self, parser):
        parser.add_argument("--url", required=True, help="submission form URL")
        parser.add_argument("--key", required=True, help="site_key for the new adapter")
        parser.add_argument("--headed", action="store_true", help="show the browser")

    def handle(self, *args, **options):
        key = options["key"]
        if not key.replace("_", "").isalnum():
            raise CommandError("--key must be a snake_case identifier")
        out_dir = SCAFFOLD_DIR / key
        out_dir.mkdir(parents=True, exist_ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=not options["headed"], args=CHROMIUM_ARGS)
            try:
                page = browser.new_context().new_page()
                page.goto(options["url"], timeout=60_000)
                page.wait_for_load_state("domcontentloaded")
                controls = page.evaluate(CAPTURE_JS)
                page.screenshot(path=str(out_dir / "page.png"), full_page=True)
            finally:
                browser.close()

        (out_dir / "schema.json").write_text(json.dumps(controls, indent=2))

        field_stubs = (
            "\n".join(
                f"        # {c['tag']}[{c['type']}] label={c['label']!r}\n"
                f'        # RecipeField({c["selector"]!r}, "text", lambda ev: ev.TODO, '
                f"{'required=True, ' if c['required'] else ''}label={c['label']!r}),"
                for c in controls
            )
            or "        # (no controls detected — the form may render via JS after interaction)"
        )
        class_name = "".join(part.capitalize() for part in key.split("_")) + "Adapter"
        (out_dir / "adapter.py.draft").write_text(
            DRAFT_TEMPLATE.format(
                field_stubs=field_stubs,
                class_name=class_name,
                key=key,
                url=options["url"],
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"captured {len(controls)} controls → {out_dir}/\n"
                "Next: run the scaffolding skill (broadcast/adapters/_scaffold/SKILL.md) "
                "to turn the draft into a real adapter, then verify with "
                f"check_recipes --live --site {key}."
            )
        )
