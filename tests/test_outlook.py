"""النشرة الشهرية غير الرسمية: الأعداد تُتحقق قبل النشر، والصفحة تُبنى، ولا يدخل شيء منها في حساب المستويات."""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

import publish_pages
import sandbox
from agews import outlook

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
JS = (ASSETS / "outlook.js").read_text("utf-8")
ISSUE = json.loads((outlook.DIR / "2026-12.json").read_text("utf-8"))


class IssueValidationTest(unittest.TestCase):
    def test_every_published_issue_is_valid(self):
        issues, errors = outlook.load()
        self.assertEqual(errors, [])
        self.assertTrue(issues)
        self.assertEqual([i["month"] for i in issues], sorted((i["month"] for i in issues), reverse=True))

    def bad(self, change):
        x = copy.deepcopy(ISSUE)
        change(x)
        return outlook.validate(x, "2026-12.json")

    def test_must_be_marked_unofficial(self):
        self.assertTrue(self.bad(lambda x: x.update(status="official")))

    def test_file_name_must_match_month(self):
        self.assertTrue(outlook.validate(ISSUE, "2026-11.json"))

    def test_read_source_needs_date_and_both_summaries(self):
        self.assertTrue(self.bad(lambda x: x["sources"][0].update(summary_en="")))
        self.assertTrue(self.bad(lambda x: x["sources"][0].update(issue_date=None)))

    def test_unread_source_may_be_empty_but_still_needs_link_and_licence(self):
        unread = next(s for s in ISSUE["sources"] if s["status"] == "not_checked")
        self.assertEqual((unread["summary_ar"], unread["summary_en"]), ("", ""))
        self.assertTrue(self.bad(lambda x: next(s for s in x["sources"] if s["status"] == "not_checked").update(url="http://x")))

    def test_cross_check_refers_to_known_zones_and_sources(self):
        self.assertTrue(self.bad(lambda x: x["cross_check"][0].update(zone="nowhere")))
        self.assertTrue(self.bad(lambda x: x["cross_check"][0]["signals"][0].update(source="unknown")))
        self.assertTrue(self.bad(lambda x: x["cross_check"][0]["signals"][0].update(signal="good")))

    def test_bad_file_is_reported_not_silently_dropped(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "2026-12.json").write_text(json.dumps({**ISSUE, "status": "official"}), "utf-8")
            (Path(d) / "2026-11.json").write_text("{", "utf-8")
            issues, errors = outlook.load(d)
            self.assertEqual(issues, [])
            self.assertEqual(len([e for e in errors if e.startswith("2026-11.json")]), 1)
            self.assertTrue(any(e.startswith("2026-12.json") for e in errors))


class OutlookPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        cls.site = Path(cls.tmp.name) / next(iter(sandbox.SIM))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_page_is_built_published_and_carries_the_issues(self):
        html = (self.site / "outlook.html").read_text("utf-8")
        self.assertRegex(html, r'src="outlook\.js\?v=\d')
        self.assertIn("outlook.html", publish_pages.REQUIRED)
        s = (self.site / "data.js").read_text("utf-8")
        payload = json.loads(s[s.index("{"):s.rindex("}") + 1])
        self.assertEqual(payload["outlook"]["issues"][0]["month"], "2026-12")

    def test_every_key_exists_in_arabic_and_english(self):
        keys = {k for k in re.findall(r"t\('([^']+)'", JS) if k.startswith("out.") and not k.endswith("_")}   # out.st_ + الحالة تُضاف أدناه
        keys |= {f"out.st_{s}" for s in outlook.STATUSES} | {f"out.sig_{s}" for s in outlook.SIGNALS}
        for lang in ("ar", "en"):
            d = json.loads((ASSETS / "i18n" / f"{lang}.json").read_text("utf-8"))
            self.assertEqual(sorted(k for k in keys | {"ref.outlook_title", "ref.outlook"} if not d.get(k)), [], lang)

    def test_outlook_never_feeds_the_level_computation(self):
        for f in (ROOT / "agews").glob("*.py"):
            if f.name not in ("outlook.py", "report.py"):
                self.assertNotIn("outlook", f.read_text("utf-8"), f.name)


if __name__ == "__main__":
    unittest.main()
