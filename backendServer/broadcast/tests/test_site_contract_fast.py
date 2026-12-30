"""A calendar site is declared in four places: the adapter, the extension
manifest, the extension's field handlers, and the operator SPA. Nothing at
runtime reports a mismatch — the form just doesn't fill — so these tests
compare the files directly.
"""

import json
import pathlib
import re
from urllib.parse import urlparse

from django.test import SimpleTestCase, tag

from broadcast.adapters import registry
from broadcast.adapters._generic import ExtensionOnlyAdapter
from broadcast.adapters.base import RECIPE_FIELD_TYPES, RecipeField
from broadcast.management.commands.check_recipes import SAMPLE_EVENT
from broadcast.routing import CATEGORIES, LOCALITIES

REPO = pathlib.Path(__file__).resolve().parents[3]
EXTENSION = REPO / "broadcastExtension"
SPA = REPO / "broadcastWeb" / "src"


def _block(text: str, start: str, end: str) -> str:
    """The slice of `text` after `start` up to the next `end`."""
    _, found, rest = text.partition(start)
    if not found or end not in rest:
        raise AssertionError(f"could not find {start!r} … {end!r}; update this test's parser")
    return rest.partition(end)[0]


def _manifest() -> dict:
    return json.loads((EXTENSION / "manifest.json").read_text())


@tag("fast")
class SiteContractTest(SimpleTestCase):
    def setUp(self):
        self.with_recipe = {k: a for k, a in registry().items() if a.recipe_fields}
        self.without_recipe = set(registry()) - set(self.with_recipe)

    def test_extension_may_open_every_recipe_site(self):
        allowed = set(_manifest()["host_permissions"])
        for key, adapter in self.with_recipe.items():
            url = urlparse(adapter.submission_url)
            self.assertIn(
                f"{url.scheme}://{url.netloc}/*",
                allowed,
                f"{key}: add this host to host_permissions in broadcastExtension/manifest.json",
            )

    def test_spa_greys_out_exactly_the_sites_without_a_recipe(self):
        source = (SPA / "components" / "SitePicker.tsx").read_text()
        coming_soon = set(re.findall(r'"(\w+)"', _block(source, "COMING_SOON = new Set([", "])")))
        self.assertEqual(
            coming_soon,
            self.without_recipe,
            "COMING_SOON in broadcastWeb SitePicker.tsx must list the sites with no recipe_fields",
        )

    def test_field_types_agree_across_backend_extension_and_spa(self):
        content_js = (EXTENSION / "content.js").read_text()
        handlers = set(re.findall(r"(\w+):", _block(content_js, "const HANDLERS = {", "};")))
        self.assertEqual(handlers, RECIPE_FIELD_TYPES, "content.js HANDLERS")

        models_ts = (SPA / "models" / "broadcastModels.ts").read_text()
        ts_types = set(re.findall(r'"(\w+)"', _block(models_ts, "type RecipeFieldType =", ";")))
        self.assertEqual(ts_types, RECIPE_FIELD_TYPES, "broadcastModels.ts RecipeFieldType")

    def test_every_recipe_is_well_formed(self):
        for key, adapter in self.with_recipe.items():
            recipe = adapter.recipe(SAMPLE_EVENT)
            self.assertTrue(recipe["submit_selector"], f"{key}: missing submit_selector")
            self.assertTrue(recipe["fields"], f"{key}: no fields")
            for field in recipe["fields"]:
                self.assertTrue(field["selector"], f"{key}: empty selector")
                self.assertIn(field["type"], RECIPE_FIELD_TYPES, key)

    def test_spa_vocabulary_matches_routing(self):
        models_ts = (SPA / "models" / "broadcastModels.ts").read_text()
        for name, expected in (("LOCALITIES", LOCALITIES), ("CATEGORIES", CATEGORIES)):
            block = _block(models_ts, f"export const {name} = [", "] as const")
            self.assertEqual(set(re.findall(r'value: "([\w-]+)"', block)), expected, name)

    def test_extension_trusts_the_same_origins_in_both_places(self):
        background = (EXTENSION / "background.js").read_text()
        allowed = set(re.findall(r'"([^"]+)"', _block(background, "ALLOWED_ORIGINS = [", "]")))
        matches = {m.removesuffix("/*") for m in _manifest()["externally_connectable"]["matches"]}
        self.assertEqual(allowed, matches)

    def test_extension_stays_dormant_on_normal_browsing(self):
        self.assertNotIn("content_scripts", _manifest())
        self.assertNotIn("<all_urls>", _manifest()["host_permissions"])


@tag("fast")
class ExtensionOnlyAdapterTest(SimpleTestCase):
    def test_server_path_hands_off_without_touching_the_page(self):
        class Example(ExtensionOnlyAdapter):
            key = "example"
            name = "Example"
            submission_url = "https://example.com/add"
            recipe_fields = [RecipeField("#title", "text", lambda ev: ev.title)]

        # page=None: any browser call would raise.
        result = Example().fill_and_submit(None, SAMPLE_EVENT, None)
        self.assertEqual(result.status, "needs_manual")
        self.assertEqual(Example().recipe(SAMPLE_EVENT)["fields"][0]["selector"], "#title")
