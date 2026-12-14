"""دليل تشغيل البروتوكولات وصفحتها: الدليل مطابق لملف الإعداد، ومترجم بالكامل، والصفحة تُبنى وتُنشر."""
import json
import re
import tempfile
import unittest
from pathlib import Path

import protocols_guide
import publish_pages
import sandbox

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
JS = (ASSETS / "protocols.js").read_text("utf-8")


class ProtocolsGuideTest(unittest.TestCase):
    def test_written_guides_match_the_config(self):
        for lang, dst in protocols_guide.OUT.items():
            self.assertEqual(dst.read_text("utf-8"), protocols_guide.render(lang),
                             f"{dst.name} قديم: شغّل python3 protocols_guide.py")

    def test_every_protocol_text_has_an_english_translation(self):
        self.assertEqual(protocols_guide.untranslated(), [])

    def test_english_guide_has_no_arabic_outside_the_language_link(self):
        text = protocols_guide.render("en").replace("[العربية](PROTOCOLS_GUIDE.md)", "")
        self.assertIsNone(re.search(r"[؀-ۿ]", text))

    def test_guide_says_it_is_a_draft_and_covers_every_action(self):
        P = json.loads((ROOT / "config/protocols.json").read_text("utf-8"))
        ar = protocols_guide.render("ar")
        self.assertIn(P["status"], ar)
        for spec in P["hazards"].values():
            for actions in spec["levels"].values():
                for x in actions:
                    self.assertIn(x["do"].replace("|", "\\|"), ar)

    def test_unfunded_actions_are_not_shown_as_funded(self):
        ar = protocols_guide.render("ar")
        P = json.loads((ROOT / "config/protocols.json").read_text("utf-8"))
        n = sum(1 for s in P["hazards"].values() for a in s["levels"].values() for x in a
                if x.get("finance") and not (x.get("funding") or {}).get("source"))
        self.assertEqual(ar.count(protocols_guide.L["ar"]["fund_yes"]), n)


class ProtocolsPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        cls.site = Path(cls.tmp.name) / next(iter(sandbox.SIM))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_page_is_built_with_versioned_script_and_required_for_publishing(self):
        html = (self.site / "protocols.html").read_text("utf-8")
        self.assertRegex(html, r'src="protocols\.js\?v=\d')
        self.assertTrue((self.site / "protocols.js").is_file())
        self.assertIn("protocols.html", publish_pages.REQUIRED)

    def test_every_key_exists_in_arabic_and_english(self):
        keys = {k for k in re.findall(r"t\('([^']+)'", JS) if k.startswith("pro.")}
        self.assertTrue(keys)
        for lang in ("ar", "en"):
            d = json.loads((ASSETS / "i18n" / f"{lang}.json").read_text("utf-8"))
            self.assertEqual(sorted(k for k in keys | {"ref.protocols_title", "ref.protocols"} if not d.get(k)), [], lang)

    def test_reference_page_links_to_the_protocols_page(self):
        self.assertIn("card('protocols.html'", (ASSETS / "app.js").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
