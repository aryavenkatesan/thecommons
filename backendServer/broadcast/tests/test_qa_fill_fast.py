import json
import unittest

from django.test import tag

from broadcast.management.commands.qa_broadcast_fill import GUARD_DIR, check_field, verdict


def _status(kind, wanted, actual, unmatched=()):
    field = {"selector": "#x", "type": kind, "value": wanted}
    return check_field(field, actual, set(unmatched))["status"]


@tag("fast")
class QaFillTests(unittest.TestCase):
    def test_guard_blocks_every_write_including_page_navigations(self):
        """Chrome skips main_frame unless it is listed, and that is how a form posts."""
        (rule,) = json.loads((GUARD_DIR / "rules.json").read_text())
        self.assertEqual(rule["action"]["type"], "block")
        self.assertEqual(
            set(rule["condition"]["requestMethods"]), {"post", "put", "patch", "delete"}
        )
        self.assertLessEqual(
            {"main_frame", "sub_frame", "xmlhttprequest", "ping"},
            set(rule["condition"]["resourceTypes"]),
        )

    def test_field_results(self):
        self.assertEqual(_status("time", "4:00 PM", "4:00pm"), "ok")
        self.assertEqual(_status("date", "02/12/2027", "12/30/2026"), "different")
        self.assertEqual(_status("text", "Hall", ""), "empty")
        self.assertEqual(_status("text", "Hall", None), "missing")
        self.assertEqual(_status("file", "http://x/a.jpg", ""), "empty")
        self.assertEqual(_status("manual_widget", "", ""), "by hand")
        self.assertEqual(_status("select2_multi", "Music, Art", "×Music", ["Art"]), "ok")
        self.assertEqual(_status("select2_multi", "Music, Art", "×Music"), "different")

    def test_verdict_needs_a_clean_fill(self):
        ok, bad, gone = {"status": "ok"}, {"status": "empty"}, {"status": "missing"}
        self.assertEqual(verdict({"ok": True}, [ok]), "filled")
        self.assertEqual(verdict({"ok": True}, [ok, bad]), "needs a look")
        self.assertEqual(verdict({"ok": True, "unmatchedTerms": [{}]}, [ok]), "needs a look")
        self.assertEqual(verdict({"ok": True}, [gone]), "failed")
        self.assertEqual(verdict({"ok": False, "error": "no reply"}, []), "failed")
