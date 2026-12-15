import struct
import unittest

import verify_flood_dfo as V


def wkb_polygon(ring):
    b = struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(ring))
    for x, y in ring:
        b += struct.pack("<dd", x, y)
    return b


def gpkg_blob(wkb):
    return b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", 4326) + wkb      # بلا مغلّف، little-endian


SQUARE = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]


class Geometry(unittest.TestCase):
    def test_gpkg_polygon_and_inside(self):
        polys = V.gpkg_polys(gpkg_blob(wkb_polygon(SQUARE)))
        self.assertEqual(len(polys), 1)
        self.assertTrue(V.inside(0.5, 0.5, polys))
        self.assertFalse(V.inside(1.5, 0.5, polys))

    def test_hole_excluded(self):
        polys = [[SQUARE, [(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75), (0.25, 0.25)]]]
        self.assertFalse(V.inside(0.5, 0.5, polys))
        self.assertTrue(V.inside(0.1, 0.1, polys))

    def test_share_of_governorate_inside_event(self):
        gov = {"g": V.grid([[SQUARE]], step=0.1)}
        half = [[[(0, 0), (0.5, 0), (0.5, 1), (0, 1), (0, 0)]]]
        self.assertAlmostEqual(V.shares(gov, half)["g"], 0.5, places=2)


class Stats(unittest.TestCase):
    def test_wilson(self):
        self.assertEqual(V.wilson(0, 0), None)
        lo, hi = V.wilson(24, 35)
        self.assertTrue(lo < 24 / 35 < hi)
        self.assertEqual(V.wilson(10, 10)[1], 1.0)

    def test_poisson_binomial(self):
        self.assertAlmostEqual(V.p_at_least(1, [0.5, 0.5]), 0.75)
        self.assertAlmostEqual(V.p_at_least(0, [0.3]), 1.0)
        self.assertAlmostEqual(V.p_at_least(2, [0.5, 0.5]), 0.25)


class Events(unittest.TestCase):
    def test_emdat_match_with_margin(self):
        floods = [("2018-11-22", "2018-11-23", "EM-DAT 2018-0427-IRQ")]
        self.assertEqual(V.emdat_match({"start": "2018-11-25", "end": "2018-11-27"}, floods), "2018-0427-IRQ")
        self.assertIsNone(V.emdat_match({"start": "2018-12-05", "end": "2018-12-06"}, floods))

    def test_gov_events_threshold(self):
        dfo = [{"id": "DFO 1", "start": "2019-03-24", "end": "2019-04-02"}]
        sh = {"DFO 1": {"a": 0.9, "b": 0.2}}
        self.assertEqual([e["governorate_id"] for e in V.gov_events(dfo, sh, 0.25)], ["a"])
        self.assertEqual(len(V.gov_events(dfo, sh, 0.10)), 2)

    def test_summarize(self):
        rows = [{"id": "x", "max_level": 2, "chance_L2": 0.5}, {"id": "x", "max_level": 0, "chance_L2": 0.5},
                {"id": "y", "max_level": 3, "chance_L2": None}]
        s = V.summarize(rows, 2)
        self.assertEqual((s["caught"], s["governorate_events"], s["chance_share"]), (1, 2, 0.5))


if __name__ == "__main__":
    unittest.main()
