"""مؤشرات أداء المنظومة وسجل التفعيلات: محسوبة من السجلات الآلية، ولا تعرض سجلاً حقيقياً في بيئة الاختبار."""
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import daily
import publish_pages
import sandbox
from agews import kpi

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "agews" / "assets"
JS = (ASSETS / "kpi.js").read_text("utf-8")


def run(day, ok=True, minutes=1.0):
    s = datetime.fromisoformat(f"{day}T06:00:00")
    return {"started": s.isoformat(), "finished": s.replace(minute=int(minutes)).isoformat(), "ok": ok,
            "steps": {"run.py": ok, "publish_pages.py": ok}}


class RunHistoryTest(unittest.TestCase):
    def test_history_is_appended_trimmed_and_has_no_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "run_history.json"
            for i in range(kpi.KEEP + 5):
                kpi.record_run(run("2026-12-01") | {"backup": "/Users/someone/backup"}, p)
            h = json.loads(p.read_text("utf-8"))
            self.assertEqual(len(h), kpi.KEEP)
            self.assertNotIn("/Users", p.read_text("utf-8"))
            self.assertEqual(set(h[0]), {"started", "ok", "minutes", "published"})

    def test_daily_run_records_history(self):
        self.assertIn("kpi.record_run(res, data / \"run_history.json\")", Path(daily.__file__).read_text("utf-8"))

    def test_operations_count_the_window_only(self):
        hist = [{"started": f"2026-11-{d:02d}T06:00:00", "ok": d % 5 != 0, "minutes": 1.0, "published": True}
                for d in range(1, 31)]
        o = kpi.operations(hist, datetime(2026, 11, 30, 12), days=10)
        self.assertEqual((o["runs"], o["ok"], o["days_with_ok_run"]), (10, 8, 8))
        self.assertEqual(o["since"], "2026-11-01")


class ActivationsTest(unittest.TestCase):
    LOG = [{"time": "2027-01-10T06:00", "gov": "واسط", "hazard": "الجفاف الزراعي", "hazard_id": "drought", "from": 1, "to": 2},
           {"time": "2027-01-11T06:00", "gov": "واسط", "hazard": "الجفاف الزراعي", "hazard_id": "drought", "from": 2, "to": 1},
           {"time": "2027-01-12T06:00", "gov": "بابل", "hazard": "الغبار", "hazard_id": "dust", "from": 0, "to": 1}]
    TASKS = [{"kind": "confirm", "gov": "واسط", "hazard_id": "drought", "level": 2, "opened": "2027-01-10T06:00",
              "status": "مفتوح", "due": "2027-01-12T06:00", "overdue": True, "closed": None}]

    def test_only_rises_to_warning_or_higher_are_listed_with_their_confirmation(self):
        a = kpi.activations(self.LOG, self.TASKS)
        self.assertEqual(len(a), 1)
        self.assertEqual((a[0]["gov"], a[0]["level"], a[0]["confirm"], a[0]["overdue"]), ("واسط", 2, "مفتوح", True))

    def test_activation_without_a_task_is_still_listed(self):
        self.assertIsNone(kpi.activations(self.LOG, [])[0]["confirm"])


class BuildTest(unittest.TestCase):
    def test_targets_stay_unset_until_an_agency_sets_them(self):
        t = kpi.targets(ROOT / "config")
        self.assertGreater(t["total"], 0)
        self.assertEqual(t["set"], 0)

    def test_science_is_marked_in_sample(self):
        self.assertTrue(kpi.science(ROOT / "config")["in_sample"])

    def test_sandbox_never_shows_the_real_run_history(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "h.json"
            kpi.record_run(run("2027-01-14"), p)
            data = {"generated": "2027-01-15T06:00", "results": [], "sandbox": "winter"}
            self.assertEqual(kpi.build(data, history=p)["operations"]["runs"], 0)
            self.assertEqual(kpi.build({**data, "sandbox": None}, history=p)["operations"]["runs"], 1)


class KpiPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sandbox.build(out=Path(cls.tmp.name), log=lambda *_: None)
        cls.site = Path(cls.tmp.name) / next(iter(sandbox.SIM))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_page_is_built_and_required_for_publishing(self):
        self.assertRegex((self.site / "kpi.html").read_text("utf-8"), r'src="kpi\.js\?v=\d')
        self.assertIn("kpi.html", publish_pages.REQUIRED)
        s = (self.site / "data.js").read_text("utf-8")
        self.assertIn('"kpi":', s)

    def test_every_key_exists_in_arabic_and_english(self):
        keys = {k for k in re.findall(r"t\('([^']+)'", JS) if k.startswith("kpi.") and not k.endswith("_")}
        keys |= {f"kpi.f_{s}" for s in ("fresh", "stale", "expired", "missing")} | {"ref.kpi_title", "ref.kpi"}
        for lang in ("ar", "en"):
            d = json.loads((ASSETS / "i18n" / f"{lang}.json").read_text("utf-8"))
            self.assertEqual(sorted(k for k in keys if not d.get(k)), [], lang)


if __name__ == "__main__":
    unittest.main()
