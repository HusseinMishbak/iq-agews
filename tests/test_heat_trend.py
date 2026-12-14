"""تحليل اتجاه الإجهاد الحراري وعدد النشرة المحدَّث: نتائج محفوظة، وحد THI هو حد المنظومة نفسه، والعدد صالح."""
import json
import unittest
from pathlib import Path

from agews import indicators as I, outlook

ROOT = Path(__file__).resolve().parent.parent


class HeatTrendTest(unittest.TestCase):
    def test_uses_the_system_thi_floor_and_covers_all_zones(self):
        d = json.loads((ROOT / "config/heat_stress_trend.json").read_text("utf-8"))
        self.assertEqual(d["thi_floor"], I.THI_FLOORS[2])
        self.assertEqual(set(d["zones"]), {"national", "north_rainfed", "central", "south"})
        for z in d["zones"].values():
            self.assertEqual(list(z), ["1991-2000", "2001-2010", "2011-2020", "2021-2026"])

    def test_december_issue_now_reads_arabcof(self):
        issues, errors = outlook.load()
        self.assertEqual(errors, [])
        a = next(s for s in issues[0]["sources"] if s["id"] == "arabcof")
        self.assertNotEqual(a["status"], "not_checked")
        self.assertIn("لا يذكر العراق", a["summary_ar"])


if __name__ == "__main__":
    unittest.main()
