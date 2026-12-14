"""مدخل المرشد الزراعي: السبب من plain_reason نفسه، والرسالة غير رسمية وتذكر المستوى غير المؤكد، ولا نصائح من خارج المنظومة."""
import json
import re
import tempfile
import unittest
from pathlib import Path

import publish_pages
import sandbox
from agews import extension, mailer, protocols

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
JS = (ASSETS / "extension.js").read_text("utf-8")
H = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
CFG = {"levels": H["levels"], "hazards": H["hazards"]}


def result(level, hz="dust", ctx=False):
    z = {"level": level, "indicators": {}, "evidence": []}
    if ctx:
        z["context_only"] = True
    return {"id": "wasit", "name": "واسط", "hazards": {hz: z, "flood": {"level": 3, "context_only": True, "indicators": {}}}}


class BuildTest(unittest.TestCase):
    def test_only_watch_or_higher_and_never_context_only(self):
        out = extension.build({"results": [result(1)]}, CFG)["governorates"]["wasit"]
        self.assertEqual([x["hazard_id"] for x in out], ["dust"])
        self.assertEqual(extension.build({"results": [result(0)]}, CFG)["governorates"]["wasit"], [])

    def test_reason_is_the_same_plain_reason_as_the_bulletin(self):
        r = result(2)
        x = extension.build({"results": [r]}, CFG)["governorates"]["wasit"][0]
        self.assertEqual(x["why_ar"], mailer.plain_reason(r, "dust", "ar"))
        self.assertEqual(x["why_en"], mailer.plain_reason(r, "dust", "en"))

    def test_message_is_unofficial_and_flags_unconfirmed_warning(self):
        x = extension.build({"results": [result(2)]}, CFG)["governorates"]["wasit"][0]
        self.assertFalse(x["confirmed"])
        self.assertIn("غير رسمي", x["message_ar"])
        self.assertIn("لم تؤكده لجنة التفعيل", x["message_ar"])
        self.assertIn("unofficial", x["message_en"])
        self.assertIn("?lang=en", x["message_en"])

    def test_confirmed_warning_is_not_flagged(self):
        task = {"kind": "confirm", "closed": None, "status": protocols.DONE, "gov_id": "wasit", "hazard_id": "dust", "level": 2}
        x = extension.build({"results": [result(2)], "action_tasks": [task]}, CFG)["governorates"]["wasit"][0]
        self.assertTrue(x["confirmed"])
        self.assertNotIn("لم تؤكده", x["message_ar"])

    def test_watch_needs_no_confirmation(self):
        self.assertTrue(extension.build({"results": [result(1)]}, CFG)["governorates"]["wasit"][0]["confirmed"])

    def test_sandbox_is_marked_synthetic(self):
        self.assertTrue(extension.build({"results": [], "sandbox": "winter"}, CFG)["synthetic"])

    def test_page_shows_only_extension_actions_from_the_protocol(self):
        self.assertIn("const EXT = 'moa_ext'", JS)
        self.assertIn("a.lead === EXT || (a.support || []).includes(EXT)", JS)


class ExtensionPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        cls.site = Path(cls.tmp.name) / next(iter(sandbox.SIM))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_page_is_built_and_required_for_publishing(self):
        self.assertRegex((self.site / "extension.html").read_text("utf-8"), r'src="extension\.js\?v=\d')
        self.assertIn("extension.html", publish_pages.REQUIRED)
        s = (self.site / "data.js").read_text("utf-8")
        p = json.loads(s[s.index("{"):s.rindex("}") + 1])
        self.assertTrue(p["extension"]["synthetic"])
        self.assertTrue(any(p["extension"]["governorates"].values()))

    def test_every_key_exists_in_arabic_and_english(self):
        keys = {k for k in re.findall(r"t\('([^']+)'", JS) if k.startswith("ext.")} | {"ref.ext_title", "ref.ext"}
        for lang in ("ar", "en"):
            d = json.loads((ASSETS / "i18n" / f"{lang}.json").read_text("utf-8"))
            self.assertEqual(sorted(k for k in keys if not d.get(k)), [], lang)


if __name__ == "__main__":
    unittest.main()
