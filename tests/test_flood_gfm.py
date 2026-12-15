import unittest
import zlib
from datetime import date

import verify_flood_gfm as V
from agews import cog

AS_WKT = ('PROJCS["Azimuthal_Equidistant",GEOGCS["WGS 84"],PROJECTION["Azimuthal_Equidistant"],'
          'PARAMETER["false_easting",4340913.84808],PARAMETER["false_northing",4812712.92347],'
          'PARAMETER["longitude_of_center",94.0],PARAMETER["latitude_of_center",47.0],UNIT["metre",1]]')


class Projection(unittest.TestCase):
    def test_geodesic_known_distance(self):
        # بغداد ← البصرة: نحو 448 كم على المجسّم
        s, _ = V.geodesic(33.34, 44.39, 30.51, 47.84)
        self.assertAlmostEqual(s / 1000, 456, delta=15)

    def test_equi7_asia_tile(self):
        # بلاطة AS020M_E000N042T3 (x 0–300 كم، y 4200–4500 كم) غلافها الجغرافي في STAC: 45.87–50.07 شرقاً، 30.29–33.86 شمالاً
        p = V.aeqd_params(AS_WKT)
        x, y = V.project(48.0, 32.0, p)
        self.assertTrue(0 <= x < 300000 and 4200000 <= y < 4500000)
        x, y = V.project(45.5, 32.0, p)
        self.assertLess(x, 0)

    def test_wkt_must_be_equi7(self):
        with self.assertRaises(ValueError):
            V.aeqd_params('PROJCS["WGS 84 / UTM zone 38N"]')

    def test_box_points_match_mcdwd_grid(self):
        pts = V.box_points(33.0, 44.0)
        self.assertEqual(len(pts), 201 * 201)
        self.assertAlmostEqual(min(p[0] for p in pts), 43.75)


class Sampling(unittest.TestCase):
    def test_passes_group_slices(self):
        items = [{"properties": {"datetime": t}} for t in ("2019-04-16T15:08:11Z", "2019-04-16T15:07:42Z", "2019-04-17T03:10:42Z")]
        p = V.passes(items)
        self.assertEqual(sorted(p), ["2019-04-16T15", "2019-04-17T03"])
        self.assertEqual(len(p["2019-04-16T15"]), 2)

    def test_candidates_nearest_to_15th_within_month(self):
        keys = ["2019-04-01T03", "2019-04-13T02", "2019-04-16T15", "2019-05-15T03"]
        c = V.candidates(keys, date(2019, 4, 15), date(2019, 4, 1), date(2019, 4, 30))
        self.assertEqual(c, ["2019-04-16T15", "2019-04-13T02", "2019-04-01T03"])

    def test_targets_monthly_and_events(self):
        t = V.targets([(date(2019, 3, 24), date(2019, 4, 2))])
        self.assertEqual(len(t), 12 * (V.LAST - V.FIRST + 1) + 1)
        ev = t[-1]
        self.assertEqual(ev[1], date(2019, 3, 28))
        self.assertEqual((ev[3] - ev[2]).days, 2 * V.EVENT_DAYS)

    def test_as_days_keeps_observed_only(self):
        store = {"govs": {"g": {"2019-04": {"day": "2019-04-13", "c": [30, 0, 900, 1000]}, "2019-05": {"day": None, "c": None}}}}
        self.assertEqual(V.as_days(store), {"days": {"2019-04-13": {"g": [30, 0, 900, 1000]}}})


class PassReading(unittest.TestCase):
    def test_any_slice_observes_and_any_flags_flood(self):
        r = V.Reader([(0, 0)] * 4)
        r.indices = lambda it: [(k, k, 0) for k in range(4)]
        layers = {"a": ([1, 0, 255, 0], [0, 0, 255, 1]), "b": ([255, 255, 0, 255], [255, 255, 0, 255])}
        r.values = lambda url, cells: layers[url[0]][0 if url[1] == "f" else 1]
        items = [{"assets": {V.FLOOD: {"href": n + "f"}, V.EXCL: {"href": n + "e"}}} for n in layers]
        # النقطة 0 فيضان، 1 مرصودة، 2 رصدها المقطع الثاني، 3 مستبعدة
        self.assertEqual(r.read_pass(items), [1, 0, 3, 4])


class Zstd(unittest.TestCase):
    def test_zstd_decode_or_clear_error(self):
        try:
            import zstandard
        except ImportError:
            with self.assertRaises(cog.COGError):
                cog.zstd_decode(b"\x28\xb5\x2f\xfd")
            return
        raw = bytes(range(256)) * 4
        self.assertEqual(cog.zstd_decode(zstandard.ZstdCompressor().compress(raw)), raw)
        self.assertEqual(zlib.decompress(zlib.compress(raw)), raw)


if __name__ == "__main__":
    unittest.main()
