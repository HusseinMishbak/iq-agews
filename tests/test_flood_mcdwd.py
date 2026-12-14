import unittest
from datetime import date

import verify_flood_mcdwd as V
from agews import mcd64


class Geometry(unittest.TestCase):
    def test_pixel_roundtrip(self):
        t, r, c = V.lonlat_pixel(43.14, 36.34)
        h, v = mcd64.tile_hv(t)
        lon, lat = mcd64.pixel_lonlat(h, v, r, c, V.N250)
        self.assertEqual(t, "h21v05")
        self.assertAlmostEqual(lon, 43.14, delta=0.01)
        self.assertAlmostEqual(lat, 36.34, delta=0.01)

    def test_box_size(self):
        b = V.boxes([{"id": "g", "river_point": [33.0, 44.0]}, {"id": "x", "river_point": None}])
        self.assertEqual(list(b), ["g"])
        self.assertGreater(sum(len(v) for v in b["g"].values()), 30000)


class Logic(unittest.TestCase):
    def test_observed_needs_valid_share(self):
        self.assertTrue(V.observed([30, 0, 600, 1000]))
        self.assertFalse(V.observed([10, 0, 600, 1000]))
        self.assertIsNone(V.observed([30, 0, 400, 1000]))
        self.assertTrue(V.observed([0, 40, 600, 1000], kind=1))

    def test_covered_by_previous_30_days(self):
        lv = {"2020-03-01": 2}
        self.assertTrue(V.covered(lv, date(2020, 3, 30)))
        self.assertFalse(V.covered(lv, date(2020, 3, 31)))
        self.assertFalse(V.covered(lv, date(2020, 2, 28)))

    def test_sample_days_include_events(self):
        d = V.sample_days(2019, 2019, [(date(2019, 3, 24), date(2019, 4, 2))])
        self.assertEqual(len(d), 13)
        self.assertIn(date(2019, 3, 28), d)

    def test_compare(self):
        store = {"days": {"2020-03-15": {"g": [30, 0, 900, 1000]}, "2020-06-15": {"g": [0, 0, 900, 1000]}}}
        s = V.compare(store, {"g": {"2020-03-01": 2}})["2"]
        self.assertEqual((s["hits"], s["misses"], s["false_alarms"]), (1, 0, 0))
        self.assertEqual(s["alerted_share"], 0.5)


if __name__ == "__main__":
    unittest.main()
