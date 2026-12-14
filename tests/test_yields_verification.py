import csv
import tempfile
import unittest
from pathlib import Path

import verify_yields as V


class Yields(unittest.TestCase):
    def test_anomalies_need_enough_years_and_positive_values(self):
        self.assertEqual(V.anomalies({2001: 1.0, 2002: 2.0}), {})
        self.assertEqual(V.anomalies({y: 1.0 for y in range(2000, 2006)} | {2006: 0.0}), {})
        a = V.anomalies({y: 1.0 for y in range(2000, 2010)} | {2010: 0.5})
        self.assertEqual(a[2010], -50.0)

    def test_damaged_share_from_harvested_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "y.csv"
            with p.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["harvest_year", "governorate_id", "crop", "area_ha", "production_t", "source", "harvested_ha"])
                w.writerow([2021, "ninawa", "wheat", 100, 50, "x", 40])
                w.writerow([2022, "ninawa", "wheat", 100, 50, "x", ""])
            self.assertEqual(V.damaged(p), {("ninawa", "wheat"): {2021: 0.6}})

    def test_pooled_rank_and_levels(self):
        pairs = [(2000 + i, i % 4, -10.0 * (i % 4)) for i in range(20)]
        r = V.pooled(pairs)
        self.assertEqual(r["rho"], -1.0)
        self.assertEqual(r["mean_by_level"]["3"]["mean"], -30.0)
        self.assertIsNone(V.pooled(pairs[:5]))


if __name__ == "__main__":
    unittest.main()
