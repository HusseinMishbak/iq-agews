"""قارئ COG وموصل WaPOR، بلا شبكة: ملف TIFF صغير يُبنى في الاختبار."""
import io
import json
import struct
import sys
import tempfile
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import cog, wapor as W  # noqa: E402


def lzw_encode(data):
    """مرمّز LZW بصيغة TIFF للاختبار (عرض الرمز يزيد مبكراً بواحد)."""
    bits, width, table = [], 9, {bytes([i]): i for i in range(256)}
    nxt = 258

    def put(code):
        bits.append(format(code, f"0{width}b"))
    put(256)
    w = b""
    for b in data:
        c = w + bytes([b])
        if c in table:
            w = c
            continue
        put(table[w])
        table[c] = nxt
        nxt += 1
        if nxt == 4095:
            put(256)
            table, nxt, width = {bytes([i]): i for i in range(256)}, 258, 9
        elif nxt in (512, 1024, 2048):
            width += 1
        w = bytes([b])
    if w:
        put(table[w])
    put(257)
    s = "".join(bits)
    s += "0" * (-len(s) % 8)
    return int(s, 2).to_bytes(len(s) // 8, "big")


def tiff(vals, size, comp):
    """BigTIFF مربع ببلاطة واحدة Int16، أصله (40E, 34N) وبكسله 0.1°."""
    raw = struct.pack(f"<{size * size}h", *vals)
    tile = {1: raw, 5: lzw_encode(raw), 8: zlib.compress(raw)}[comp]
    scale, tie, nod = struct.pack("<3d", .1, .1, 0), struct.pack("<6d", 0, 0, 0, 40, 34, 0), b"-9999\0"
    entries = 13
    data_at = 16 + 8 + entries * 20 + 8
    p_scale, p_tie = data_at, data_at + len(scale)
    p_tile = p_tie + len(tie)
    e = [(256, 3, 1, size), (257, 3, 1, size), (258, 3, 1, 16), (259, 3, 1, comp), (317, 3, 1, 1), (322, 3, 1, size),
         (323, 3, 1, size), (324, 16, 1, p_tile), (325, 16, 1, len(tile)), (339, 3, 1, 2), (33550, 12, 3, p_scale),
         (33922, 12, 6, p_tie)]
    out = b"II" + struct.pack("<HHHQ", 43, 8, 0, 16) + struct.pack("<Q", entries)
    for tag, typ, n, v in e:
        out += struct.pack("<HHQQ", tag, typ, n, v)
    out += struct.pack("<HHQ", 42113, 2, len(nod)) + nod.ljust(8, b"\0") + struct.pack("<Q", 0)
    return out + scale + tie + tile


def opener_for(blob):
    def op(req):
        a, b = req.get_header("Range")[6:].split("-")
        r = io.BytesIO(blob[int(a):int(b) + 1])
        r.status = 206
        return r
    return op


class CogTest(unittest.TestCase):
    def test_lzw_crosses_code_widths(self):
        import random
        rnd = random.Random(1)
        for data in (b"", b"A", b"ABABABABAB" * 50, bytes(rnd.randrange(256) for _ in range(20000))):
            self.assertEqual(cog.lzw_decode(lzw_encode(data)), data)

    def test_sample_for_each_compression(self):
        vals = list(range(256))
        vals[17] = -9999
        for comp in (1, 5, 8):
            c = cog.COG("https://x.test/a.tif", opener=opener_for(tiff(vals, 16, comp)))
            self.assertEqual(c.nodata, -9999)
            got = c.sample([[40.05, 33.95], [40.25, 33.95], [40.05, 33.85], [40.15, 33.85], [10, 10]])
            self.assertEqual(got, [0, 2, 16, -9999, None], comp)

    def test_truncated_tile_is_an_error_not_zeros(self):
        blob = tiff([5] * 256, 16, 1)[:-100]
        with self.assertRaises(cog.COGError):
            cog.COG("https://x.test/a.tif", opener=opener_for(blob)).sample([[40.05, 33.95]])

    def test_https_only(self):
        with self.assertRaises(cog.COGError):
            cog.COG("http://x.test/a.tif")


class WaporTest(unittest.TestCase):
    def test_catalogue_pages_start_at_zero(self):
        def item(p):
            return {"code": f"WAPOR-3.L2-AETI-M.{p}", "downloadUrl": "https://x.test/" + p, "scale": .1}
        pages = {0: {"items": [item("2026-02"), item("2018-01")], "hasNext": True}, 1: {"items": [item("2026-01")], "hasNext": False}}
        r = W.rasters("L2-AETI-M", get=lambda u: {"response": pages[int(u.split("page=")[1])]})
        self.assertEqual(sorted(r), ["2018-01", "2026-01", "2026-02"])

    def test_summary_drops_nodata_and_sparse_governorates(self):
        out = W.summarize([10, -9999, 20, None, None, 30], ["a", "a", "a", "b", "b", "b"], .1, 0, -9999)
        self.assertEqual(out, {"a": {"mean": 1.5, "n": 2}})

    def test_rsm_month_needs_three_dekads(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W, "CACHE", Path(d)):
            rec = {f"2026-01-D{i}": {"a": {"mean": i / 10}} for i in (1, 2, 3)}
            rec["2026-02-D1"] = {"a": {"mean": .9}}
            (Path(d) / "wapor_rsm.json").write_text(json.dumps(rec))
            self.assertEqual(W.monthly_series()["rsm"]["a"], {"2026-01": .2})

    def test_anomaly_uses_same_month_and_enough_years(self):
        s = {f"{y}-04": 10.0 for y in range(2021, 2026)}
        s.update({"2025-03": 99.0, "2026-04": 5.0})
        a = W.latest_anomaly(s)
        self.assertEqual((a["month"], a["pct_of_mean"], a["years"]), ("2026-04", 50.0, 5))
        del s["2021-04"]
        self.assertIsNone(W.latest_anomaly(s)["pct_of_mean"])

    def test_old_value_is_marked_stale(self):
        s = {"aeti": {"a": {"2026-04": 5.0}}}
        self.assertFalse(W.context(s, "a", date(2026, 7, 1))["aeti"]["stale"])
        self.assertTrue(W.context(s, "a", date(2026, 8, 1))["aeti"]["stale"])
        self.assertEqual(W.context({}, "a", date(2026, 8, 1)), {})

    def test_failed_raster_is_reported_and_retried_next_run(self):
        def reader(info, pts, owner):
            if info["url"].endswith("2026-01"):
                raise OSError("down")
            return {"a": {"mean": 1, "n": 1}}

        def get(u):
            return {"response": {"items": [{"code": f"x.{p}", "downloadUrl": "https://x.test/" + p} for p in ("2026-01", "2026-02")], "hasNext": False}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W, "CACHE", Path(d)):
            st = W.import_archive({"aeti": "L2-AETI-M"}, log=lambda *_: None, get=get, reader=reader,
                                  pool=ThreadPoolExecutor)
            self.assertEqual(st["aeti"]["failed"], ["2026-01"])
            self.assertEqual(list(W._load("aeti")), ["2026-02"])


if __name__ == "__main__":
    unittest.main()
