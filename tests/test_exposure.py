"""نسبة الأراضي الزراعية المجهدة، بلا شبكة."""
import unittest
from datetime import date

from agews import asis, exposure as EX
from tests.test_scenarios import GCFG
from assess_exposure import auc

TODAY, BASE = date(2026, 12, 12), [1991, 2020]
N = {"g": 100}


def series(share, n=None):
    return {"method": "cropland_mask_adm1", "vhi_stress": {"g": share}, "vhi_n": {"g": n or {m: 100 for m in share}}}


class ExposureTest(unittest.TestCase):
    def run_ctx(self, s):
        return EX.context(s, "g", TODAY, BASE, N)

    def test_compares_with_the_same_month_only(self):
        share = {f"{y}-11": float(y - 1991) for y in range(1991, 2021)} | {f"{y}-07": 99.0 for y in range(1991, 2021)}
        e = self.run_ctx(series({**share, "2026-11": 20.0}))
        self.assertEqual((e["month"], e["pct"], e["usual_pct"], e["ref_years"]), ("2026-11", 20.0, 14.5, 30))
        self.assertEqual(e["years_below_pct"], 67)          # 20 من 30 سنة أقل من 20%
        self.assertFalse(e["stale"])

    def test_low_coverage_future_and_old_months(self):
        s = series({"2026-08": 10.0, "2026-11": 80.0, "2027-01": 90.0}, {"2026-08": 70, "2026-11": 69, "2027-01": 100})
        e = self.run_ctx(s)
        self.assertEqual((e["month"], e["stale"]), ("2026-08", True))
        self.assertIsNone(e["usual_pct"])                   # لا سنوات مرجعية كافية: لا مقارنة مختلقة
        self.assertIsNone(self.run_ctx(series({"2026-11": 80.0}, {"2026-11": 10})))

    def test_needs_the_cropland_archive(self):
        self.assertIsNone(self.run_ctx({**series({"2026-11": 5.0}), "method": "centroid_grid_5x5"}))
        self.assertIsNone(EX.context(None, "g", TODAY, BASE, N))

    def test_interval(self):
        self.assertEqual(EX.wilson(0.0, 50), [0, 7])
        self.assertEqual(EX.wilson(50.0, 100), [40, 60])

    def test_known_boundary_problem_is_attached_to_the_governorate(self):
        govs = {g["id"]: g for g in GCFG["governorates"]}
        self.assertIn("boundary_issue_ar", govs["baghdad"])

    def test_archive_exposes_sample_size(self):
        self.assertIn("vhi_n", asis.monthly_series())

    def test_auc(self):
        self.assertEqual(auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(auc([1], [1]), 0.5)


if __name__ == "__main__":
    unittest.main()
