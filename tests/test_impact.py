"""مقارنة الجفاف بالغلة، والإنذار بسجل الأضرار."""
import tempfile
import unittest
from pathlib import Path

from agews import impact as IM


class ImpactTest(unittest.TestCase):
    def test_anomaly_removes_trend(self):
        y = {2000 + i: 1 + 0.1 * i for i in range(20)}
        y[2010] = 1.0
        a = IM.anomalies(y)
        self.assertAlmostEqual(a[2010], -47.4, delta=0.1)      # الوسيط 1.9 لأن السنة الشاذة نفسها في النافذة
        self.assertAlmostEqual(a[2008], 0, delta=6)

    def test_zero_median_year_is_left_out(self):
        # سلسلة فيها أصفار كثيرة (كشعير البصرة): الوسيط صفر فلا انحراف بالمئة
        y = {2000 + i: 0.0 for i in range(12)}
        y[2011] = 1.0
        a = IM.anomalies(y)
        self.assertEqual(a, {})
        r = IM.compare({2000 + i: 0.5 for i in range(12)}, a)     # المقارنة لا تتوقف
        self.assertEqual(r["n"], 0)
        self.assertIsNone(r["rho"])
        # سنة صفرية وسط سلسلة غير صفرية: الوسيط ليس صفراً، فتبقى بانحراف -100%
        z = {2000 + i: 2.0 for i in range(11)}
        z[2005] = 0.0
        self.assertEqual(IM.anomalies(z)[2005], -100.0)

    def test_rank_correlation(self):
        self.assertEqual(IM.spearman([1, 2, 3, 4], [40, 30, 20, 10]), -1.0)
        self.assertIsNone(IM.spearman([1, 1, 1], [1, 2, 3]))

    def test_season_maps_to_harvest_year(self):
        levels = {"a": {"2007-08": 3, "2008-09": 0}, "b": {"2007-08": 2, "2008-09": 1}}
        self.assertEqual(IM.drought_share(levels), {2008: 1.0, 2009: 0.0})

    def test_yield_file_rejects_bad_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "y.csv")
            p.write_text("harvest_year,governorate_id,crop,area_ha,production_t,source\n2020,ninawa,wheat,1000,2500,x\n"
                         "2021,nowhere,wheat,1000,2500,x\n2022,ninawa,wheat,0,2500,x\n2023,ninawa,wheat,1000,90000,x\n", "utf-8")
            y, bad = IM.load_yields(p, {"ninawa"})
        self.assertEqual(y, {("ninawa", "wheat"): {2020: 2.5}})
        self.assertEqual(len(bad), 3)

    def test_recorded_damage_preceded_by_warning(self):
        ev = [{"governorate_id": "a", "hazard": "heat", "start": "2025-07-10", "end": "2025-07-12"},
              {"governorate_id": "a", "hazard": "heat", "start": "2025-08-10", "end": "2025-08-12"},
              {"governorate_id": "b", "hazard": "heat", "start": "2025-08-10", "end": "2025-08-12"}]
        lv = {"heat": {"a": {"2025-07-05": 2, "2025-08-09": 1}}}
        r = IM.events_warned(ev, lv, lead_days=7)
        self.assertEqual(r["heat"], {"events": 2, "warned": 1, "no_data": 1})


if __name__ == "__main__":
    unittest.main()
