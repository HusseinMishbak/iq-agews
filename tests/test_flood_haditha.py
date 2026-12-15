import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import verify_flood_haditha as V


def days(n, start=date(2000, 1, 1)):
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


class Haditha(unittest.TestCase):
    def test_load_obs_raw_column_only(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "o.csv"
            p.write_text("Date,Water_Level,Discharge,Discharge_imputed_flag\n2000-01-01,140,500,x\n2000-01-02,140,,y\n"
                         "2000-01-03,140,-5,\n2000-01-04,140,NaN,\n02/01/2001,140,612.5,\n", "utf-8")
            self.assertEqual(V.load_obs(p), {"2000-01-01": 500.0, "2001-01-02": 612.5})

    def test_load_obs_refuses_ambiguous_column(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "o.csv"
            p.write_text("date,discharge_in,discharge_out\n2000-01-01,1,2\n", "utf-8")
            with self.assertRaises(ValueError):
                V.load_obs(p)

    def test_scores_same_day_tolerance_and_chance(self):
        ks = days(10)
        obs = {ks[2], ks[7]}
        mod = {ks[2], ks[4]}
        s = V.scores(ks, obs, mod, tol=1)
        self.assertEqual((s["obs_days"], s["glofas_days"], s["hits_same_day"], s["hits_tol"]), (2, 2, 1, 1))
        self.assertEqual((s["pod_same_day"], s["far_same_day"], s["csi_same_day"]), (0.5, 0.5, round(1 / 3, 3)))
        self.assertEqual(s["chance_same_day"], 0.2)
        self.assertEqual(s["chance_tol"], 0.5)          # 5 أيام من 10 (1–5) قرب تجاوز

    def test_compare_identical_series(self):
        ks = days(400)
        s = {k: float(i % 50) for i, k in enumerate(ks)}
        c = V.compare(s, dict(s))
        self.assertEqual((c["pearson_daily"], c["spearman_daily"], c["bias"], c["bias_pct"]), (1.0, 1.0, 0.0, 0.0))
        self.assertEqual(c["exceedance"]["3"], "TBD")     # أقل من 10 سنوات: لا rp5
        self.assertEqual(c["exceedance"]["2"]["pod_same_day"], 1.0)

    def test_pair_respects_period(self):
        a = {"1990-12-31": 1.0, "2000-01-01": 2.0, "2025-01-01": 3.0}
        self.assertEqual(V.pair(a, dict(a))[0], ["2000-01-01"])


if __name__ == "__main__":
    unittest.main()
