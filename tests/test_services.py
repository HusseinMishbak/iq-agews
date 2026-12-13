"""صفحة الخدمات التجريبية: تُنسخ مع البناء، ومفاتيح ترجمتها كاملة، وكل رابط داخلي فيها يصل إلى ملف موجود."""
import json
import re
import tempfile
import unittest
from pathlib import Path

import publish_pages
import sandbox
from agews import report

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
JS = (ASSETS / "services.js").read_text("utf-8")


class ServicesPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        cls.site = Path(cls.tmp.name) / next(iter(sandbox.SIM))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_page_is_built_with_versioned_scripts_and_required_for_publishing(self):
        html = (self.site / "services.html").read_text("utf-8")
        self.assertRegex(html, r'src="services\.js\?v=\d')
        self.assertTrue((self.site / "services.js").is_file())
        self.assertIn("services.html", publish_pages.REQUIRED)

    def test_every_key_exists_in_arabic_and_english(self):
        keys = {k for k in re.findall(r"t\('([^']+)'\)", JS) if k.split(".")[0] in ("svc", "res")}   # page.unofficial اختياري
        self.assertTrue({k for k in keys if k.startswith("svc.")})
        for lang in ("ar", "en"):
            d = json.loads((ASSETS / "i18n" / f"{lang}.json").read_text("utf-8"))
            self.assertEqual(sorted(k for k in keys if not d.get(k)), [], lang)

    def test_internal_links_reach_built_files(self):
        targets = set(re.findall(r"a\('([^']+)'", JS)) | set(re.findall(r"'(\w+_template\.csv)'", JS))
        targets = {x.split("?")[0] for x in targets if not x.startswith("http")} - {"archive/"}   # الأرشيف في gh-pages وحده
        self.assertTrue({"research.html", "bulletin.html", "index.html", "data.json"} <= targets)
        for x in targets:
            self.assertTrue((self.site / x).is_file(), x)

    def test_archive_link_is_hidden_for_synthetic_data(self):
        self.assertIn("R.synthetic ? '' : a('archive/'", JS)

    def test_request_form_exists_and_page_is_linked(self):
        self.assertIn("template=service_request.yml", JS)
        self.assertTrue((ROOT / ".github/ISSUE_TEMPLATE/service_request.yml").is_file())
        self.assertIn('href="services.html', (ASSETS / "research.js").read_text("utf-8"))
        self.assertIn('href="services.html"', (ASSETS / "app.js").read_text("utf-8"))

    def test_page_loads_only_its_own_scripts(self):
        html = (ASSETS / "services.html").read_text("utf-8")
        self.assertIn("script-src 'self';", html)
        self.assertNotRegex(html, r"<script>|onclick=")


if __name__ == "__main__":
    unittest.main()
