import json
import unittest
from datetime import date, timedelta

import verify_dust_merra2 as V

ASCII = """Dataset: MERRA2_400.tavg1_2d_aer_Nx.20230501.nc4
DUSMASS.lon, 38.75, 39.375
DUSMASS.DUSMASS[DUSMASS.time=0][DUSMASS.lat=29], 1e-07, 2e-07
DUSMASS.DUSMASS[DUSMASS.time=1][DUSMASS.lat=29], 3e-07, 1e-07
DUSMASS.DUSMASS[DUSMASS.time=0][DUSMASS.lat=29.5], 5e-08, -9e+14
"""


class Parse(unittest.TestCase):
    def test_daily_max_in_micrograms(self):
        g = V.parse(ASCII)
        self.assertAlmostEqual(g[(238, 350)], 300.0)
        self.assertAlmostEqual(g[(238, 351)], 200.0)
        self.assertAlmostEqual(g[(239, 350)], 50.0)
        self.assertNotIn((239, 351), g)                     # قيمة مفقودة سالبة

    def test_cell_indices(self):
        self.assertEqual(V.cell(29.0, 38.75), (238, 350))
        self.assertEqual(V.cell(37.5, 48.75), (255, 366))

    def test_granules_by_day(self):
        doc = {"feed": {"entry": [{"title": "M2T1NXAER.5.12.4:MERRA2_401.tavg1_2d_aer_Nx.20210601.nc4"}]}}
        self.assertEqual(V.granules("2021-06", get=lambda p: doc), {"2021-06-01": "M2T1NXAER.5.12.4:MERRA2_401.tavg1_2d_aer_Nx.20210601.nc4"})


class Levels(unittest.TestCase):
    def test_same_rule_and_window(self):
        cfg = json.load(open(V.ROOT / "config/hazards.json", encoding="utf-8"))
        d0 = date(2022, 8, 4)
        days = {(d0 + timedelta(days=i)).isoformat(): {"g": 10.0 + (i % 50)} for i in range(5 * 365)}
        days[(d0 + timedelta(days=1000)).isoformat()]["g"] = 1000.0
        lv = V.merra_levels({"days": days}, "g", cfg["hazards"]["dust"], cfg["indicators"])
        self.assertEqual(lv[(d0 + timedelta(days=1000)).isoformat()], 3)
        self.assertEqual(lv[(d0 + timedelta(days=997)).isoformat()], 3)     # نافذة 4 أيام
        self.assertEqual(lv[(d0 + timedelta(days=996)).isoformat()], 0)

    def test_compare(self):
        cams = {"g": {"2023-01-01": 2, "2023-01-02": 0, "2023-01-03": 3}}
        merra = {"g": {"2023-01-01": 2, "2023-01-02": 2, "2023-01-03": 0}}
        s = V.compare(cams, merra)["2"]
        self.assertEqual((s["hits"], s["misses"], s["false_alarms"]), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
