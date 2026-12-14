import unittest

import verify_ndvi_irrigation as V


class Classify(unittest.TestCase):
    def test_majority_of_samples(self):
        self.assertEqual(V.classify([10, 11, 12, 200, 20]), "rainfed")
        self.assertEqual(V.classify([20, 20, 20, 10, 0]), "irrigated")
        self.assertIsNone(V.classify([10, 20, 200, 200, 190]))
        self.assertIsNone(V.classify([10, 10, 20, 20, 200]))


class FakeCog(V.Cog):
    def __init__(self):
        self.x0, self.y0, self.dx, self.dy, self.tw = 40.0, 37.0, 0.5, 0.5, 4


class Locate(unittest.TestCase):
    def test_tile_and_position(self):
        c = FakeCog()
        self.assertEqual(c.locate(40.1, 36.9), ((0, 0), 0))
        self.assertEqual(c.locate(42.6, 34.6), ((1, 1), 1))      # x=5 وy=4: البلاطة (1، 1)، الصف 0 والعمود 1


class Analyse(unittest.TestCase):
    def test_peaks_by_class_and_zone(self):
        sums = {}
        for y in range(2001, 2016):
            v = 2000 if y == 2008 else 5000
            for m in ("02", "03", "04"):
                sums.setdefault("g", {})[f"{y}-{m}"] = [v * 100, 100]
        store = {"sums": {"rainfed": sums}}
        levels = {"g": {y: (3 if y == 2008 else 0) for y in range(2001, 2016)}}
        seasons = {"g": {f"{y - 1}-{str(y)[2:]}": lv for y, lv in levels["g"].items()}}
        r = V.analyse(store, seasons, levels, {"g": "north_rainfed"})["rainfed"]
        self.assertEqual(r["governorates"], 1)
        self.assertEqual(r["contingency_L2"]["hits"], 1)
        self.assertEqual(r["contingency_L2"]["false_alarms"], 0)


if __name__ == "__main__":
    unittest.main()
