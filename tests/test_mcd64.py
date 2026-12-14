import struct
import unittest
import zlib
from datetime import date

import verify_fire_mcd64 as V
from agews import mcd64


def tiny_hdf4(values, ny=4, nx=4, cy=2, cx=2, linked=False):
    """ملف HDF4 مصغّر ببنية MCD64A1: طبقة Burn Date مقطّعة ومضغوطة deflate."""
    elems = []                                          # (tag, ref, bytes)
    name = b"Burn Date"
    elems.append((1965, 32, struct.pack(">H", 1) + struct.pack(">H", 702) + struct.pack(">H", 5)
                  + struct.pack(">H", len(name)) + name + b"\x00\x06Var0.0"))
    sd = struct.pack(">HiBiiiiHHHHi", 5, 59, 0, 3, ny * nx, cy * cx, 2, 1962, 6, 1, 0, 2)
    sd += struct.pack(">iii", 0, ny, cy) + struct.pack(">iii", 0, nx, cx)
    elems.append((0x4000 | 702, 5, sd))
    table, ref = b"", 1
    for oy in range(ny // cy):
        for ox in range(nx // cx):
            vals = [values[(oy * cy + y) * nx + ox * cx + x] for y in range(cy) for x in range(cx)]
            raw = struct.pack(f">{cy * cx}h", *vals)
            elems.append((0x4000 | 61, ref, struct.pack(">HHiHHH", 3, 0, len(raw), 100 + ref, 0, 4)))
            elems.append((40, 100 + ref, zlib.compress(raw)))
            table += struct.pack(">iiHH", oy, ox, 61, ref)
            ref += 1
    if linked:                                          # جدول المقاطع كتلتان مرتبطتان
        half = 12
        elems.append((0x4000 | 1963, 6, struct.pack(">HiiiH", 1, len(table), 4096, 16, 200)))
        elems.append((20, 200, struct.pack(">3H", 0, 201, 202)))
        elems.append((20, 201, table[:half]))
        elems.append((20, 202, table[half:] + bytes(64)))
    else:
        elems.append((1963, 6, table))
    off = 4 + 6 + 12 * len(elems)
    dds, body = b"", b""
    for tag, r, b in elems:
        dds += struct.pack(">HHii", tag, r, off + len(body), len(b))
        body += b
    return b"\x0e\x03\x13\x01" + struct.pack(">hi", len(elems), 0) + dds + body


class Reader(unittest.TestCase):
    def test_burn_date_roundtrip(self):
        vals = [0, -1, 152, 0, -2, 160, 0, 0, 0, 0, 181, 0, 1, 0, 0, 366]
        for linked in (False, True):
            g = mcd64.burn_date(tiny_hdf4(vals, linked=linked))
            self.assertEqual(list(g), vals)
            self.assertEqual(mcd64.burned_pixels(g, n=4), [(0, 2, 152), (1, 1, 160), (2, 2, 181), (3, 0, 1), (3, 3, 366)])

    def test_rejects_non_hdf(self):
        with self.assertRaises(mcd64.Mcd64Error):
            mcd64.burn_date(b"<html>login</html>")


class Projection(unittest.TestCase):
    def test_tile_corners(self):
        lon, lat = mcd64.pixel_lonlat(21, 5, 0, 0)
        self.assertAlmostEqual(lat, 40.0, delta=0.01)
        self.assertAlmostEqual(lon, 39.16, delta=0.02)
        lon, lat = mcd64.pixel_lonlat(22, 6, 2399, 2399)
        self.assertAlmostEqual(lat, 20.0, delta=0.01)

    def test_baghdad_tile(self):
        # بغداد (44.4، 33.3) في h21v05
        h, v = mcd64.tile_hv("h21v05")
        lon, lat = mcd64.pixel_lonlat(h, v, int((40 - 33.3) / 10 * 2400), 0)
        self.assertLess(lon, 44.4)


class FakeArea:
    def governorate(self, x, y):
        return "baghdad" if x < 42 else None

    def is_cropland(self, g, x, y):
        return y > 35


class Aggregate(unittest.TestCase):
    def test_counts_by_gov_day_and_cropland(self):
        grid = [0] * (mcd64.N * mcd64.N)
        grid[0] = 152                                      # شمال غرب h21v05: داخل "baghdad" وزراعي
        grid[1] = 152
        grid[mcd64.N * 2000] = 153                         # جنوباً: غير زراعي
        out = mcd64.aggregate(grid, "h21v05", 2021, FakeArea())
        self.assertEqual(out, {"baghdad": {"2021-06-01": [2, 2], "2021-06-02": [1, 0]}})
        self.assertEqual(mcd64.merge({"baghdad": {"2021-06-01": [1, 1]}}, out)["baghdad"]["2021-06-01"], [3, 3])

    def test_catalog_keeps_iraq_tiles(self):
        def get(url, params):
            return {"feed": {"entry": [
                {"title": "MCD64A1.A2021152.h21v05.061.2021309114151",
                 "links": [{"href": "s3://x.hdf"}, {"href": "https://e/a.hdf"}]},
                {"title": "MCD64A1.A2021152.h20v05.061.2021309114151", "links": [{"href": "https://e/b.hdf"}]}]}}
        self.assertEqual(mcd64.catalog("2021-06-01", "2021-06-30", get=get), {("2021-06", "h21v05"): "https://e/a.hdf"})


class Metrics(unittest.TestCase):
    def test_levels_follow_thresholds(self):
        thr = {"g": {str(m): [2, 5, 10] for m in range(1, 13)}}
        live = {"g": {date(2021, 6, 1): 1, date(2021, 6, 2): 6, date(2021, 6, 3): 12}}
        self.assertEqual(list(V.levels(thr, live)["g"].values()), [0, 2, 3])

    def test_burned_window_uses_cropland_column(self):
        counts = {"g": {"2021-06-01": [9, 2], "2021-06-03": [5, 1]}}
        self.assertEqual(V.burned(counts, "g", date(2021, 6, 3), 2), 3)
        self.assertEqual(V.burned(counts, "g", date(2021, 6, 2), 0, 1), 1)

    def test_spearman(self):
        self.assertEqual(V.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertEqual(V.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertIsNone(V.spearman([1, 1, 1], [1, 2, 3]))

    def test_skill_tables_shape(self):
        d0 = date(2021, 6, 1)
        lv = {"g": {date(2021, 6, i): (2 if i == 5 else 0) for i in range(1, 31)}}
        counts = {"g": {"2021-06-05": [3, 3]}}
        t = V.skill_tables(lv, counts, {"2021-06"})
        sw = t["same_window"]["1"]["1"]
        self.assertEqual((sw["hits"], sw["false_alarms"]), (1, 0))
        self.assertEqual(sw["misses"], 2)                  # الحدث يبقى في نافذة 72 ساعة يومين بعده
        self.assertEqual(t["tolerant"]["1"]["1"]["pod"], 1.0)
        self.assertEqual(t["tolerant"]["1"]["3"]["alerts"], 0)
        self.assertEqual(d0.month, 6)


if __name__ == "__main__":
    unittest.main()
