import unittest

import verify_drought_ndvi as V
from agews import mcd64
from tests.test_mcd64 import tiny_hdf4


class Peaks(unittest.TestCase):
    def test_peak_is_max_of_complete_seasons(self):
        store = {"sums": {"g": {"2010-02": [3000, 1], "2010-03": [5000, 1], "2010-04": [4000, 1],
                                "2011-02": [2000, 1], "2011-03": [2500, 1]}}}
        self.assertEqual(V.peaks(store), {"g": {2010: 0.5}})            # 2011 ناقص نيسان

    def test_tile_means_skip_fill(self):
        grid = [5000, -3000, 3000, 9000]
        self.assertEqual(V.tile_means(grid, [(0, "a"), (1, "a"), (2, "a"), (3, "b")]), {"a": [8000, 2], "b": [9000, 1]})


class Events(unittest.TestCase):
    def test_lowest_quintile(self):
        an = {2000 + i: float(i) for i in range(10)}
        self.assertEqual(V.quintile_events(an), {2000, 2001})
        self.assertEqual(V.quintile_events({2000: 1.0}), set())

    def test_contingency(self):
        levels = {"g": {2001: 2, 2002: 0, 2003: 3, 2004: 0}}
        events = {"g": {"years": {2001, 2002, 2003, 2004}, "dry": {2001, 2002}}}
        c = V.contingency(levels, events, 2)
        self.assertEqual((c["hits"], c["misses"], c["false_alarms"], c["correct_negatives"]), (1, 1, 1, 1))
        self.assertEqual((c["pod"], c["far"]), (0.5, 0.5))


class Reader(unittest.TestCase):
    def test_sds_reads_named_layer(self):
        vals = list(range(16))
        data = tiny_hdf4(vals)
        self.assertEqual(list(mcd64.sds(data, b"Burn Date")), vals)
        with self.assertRaises(mcd64.Mcd64Error):
            mcd64.sds(data, b"1 km monthly NDVI")


if __name__ == "__main__":
    unittest.main()
