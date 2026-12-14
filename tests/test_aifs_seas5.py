"""قارئ GRIB1، ونتائج مقارنة AIFS وIFS ومهارة SEAS5: محفوظة، ولا تدخل في الحساب ولا تغيّر العتبات."""
import json
import struct
import tempfile
import unittest
from pathlib import Path

from agews import grib1 as G

ROOT = Path(__file__).resolve().parent.parent


def sm(v, n):
    """عدد بإشارة ومقدار."""
    return ((1 << (8 * n - 1)) | -v if v < 0 else v).to_bytes(n, "big")


def ibm(x):
    if x == 0:
        return b"\0\0\0\0"
    e = 64
    while x >= 1:
        x /= 16
        e += 1
    while x < 1 / 16:
        x *= 16
        e -= 1
    return ((e << 24) | int(x * 16777216)).to_bytes(4, "big")


def message(values, ni=2, nj=2, member=7, fmonth=2, ref=1.0, E=-2, bits=8):
    pds = bytearray(62)
    pds[0:3] = (62).to_bytes(3, "big")
    pds[7], pds[8] = 0x80, 228
    pds[12], pds[13], pds[14], pds[24] = 4, 11, 1, 21          # 2004-11-01
    pds[40] = 16
    pds[49:51] = member.to_bytes(2, "big")
    pds[60:62] = fmonth.to_bytes(2, "big")
    gds = bytearray(32)
    gds[0:3] = (32).to_bytes(3, "big")
    gds[5] = 0
    gds[6:8], gds[8:10] = ni.to_bytes(2, "big"), nj.to_bytes(2, "big")
    gds[10:13], gds[13:16] = sm(37000, 3), sm(38000, 3)
    gds[17:20], gds[20:23] = sm(36000, 3), sm(39000, 3)
    raw = [round((v - ref) / 2 ** E) for v in values]
    packed = bytes(raw)
    bds = bytearray(11) + packed
    bds[0:3] = len(bds).to_bytes(3, "big")
    bds[4:6], bds[6:10], bds[10] = sm(E, 2), ibm(ref), bits
    body = bytes(pds) + bytes(gds) + bytes(bds) + b"7777"
    return b"GRIB" + (len(body) + 8).to_bytes(3, "big") + b"\x01" + body


class Grib1Test(unittest.TestCase):
    def test_decodes_header_member_month_and_values(self):
        r = G.message(message([1.0, 1.25, 2.0, 3.5]))
        self.assertEqual((r["param"], r["date"], r["member"], r["forecast_month"]), (228, "2004-11-01", 7, 2))
        self.assertEqual([round(v, 4) for v in r["values"]], [1.0, 1.25, 2.0, 3.5])
        self.assertEqual((r["lat1"], r["lon1"], r["lat2"], r["lon2"]), (37.0, 38.0, 36.0, 39.0))

    def test_nearest_point(self):
        r = G.message(message([1.0, 1.25, 2.0, 3.5]))
        self.assertEqual(G.nearest(r, 36.1, 38.9), 3.5)
        self.assertEqual(G.nearest(r, 40, 30), 1.0)          # خارج الشبكة: أقرب حافة

    def test_read_file_with_several_messages(self):
        with tempfile.NamedTemporaryFile(suffix=".grib") as f:
            f.write(message([1, 1, 1, 1]) + message([2, 2, 2, 2], member=3))
            f.flush()
            self.assertEqual([m["member"] for m in G.read(f.name)], [7, 3])

    def test_refuses_unsupported_content(self):
        m = bytearray(message([1, 1, 1, 1]))
        m[7 + 8] = 0xC0                                       # خريطة نقاط
        with self.assertRaises(G.GribError):
            G.message(bytes(m))


class ResultsTest(unittest.TestCase):
    def test_aifs_comparison_covers_both_models_on_common_days(self):
        d = json.loads((ROOT / "config/aifs_verification.json").read_text("utf-8"))
        self.assertEqual(set(d["pooled"]), {"aifs", "ifs"})
        for k in d["pooled"]["aifs"]:
            self.assertEqual(d["pooled"]["aifs"][k]["n"], d["pooled"]["ifs"][k]["n"])
        self.assertEqual(d["governorates_n"], 18)

    def test_seas5_uses_leave_one_year_out_climatology(self):
        src = (ROOT / "seas5_skill.py").read_text("utf-8")
        self.assertIn("yy != y", src)
        d = json.loads((ROOT / "config/seas5_skill.json").read_text("utf-8"))
        self.assertEqual(d["dry_threshold_pct"], 80.0)
        self.assertTrue(d["national"])

    def test_rule_threshold_matches_the_working_rule(self):
        rule = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]["drought"]["forecast_rule"]
        self.assertEqual(rule["any"][0]["value"], 80)

    def test_scripts_never_write_thresholds(self):
        for f in ("verify_aifs.py", "seas5_skill.py"):
            s = (ROOT / f).read_text("utf-8")
            self.assertNotIn("hazards.json\").write", s)
            self.assertNotIn("threshold_register", s)


if __name__ == "__main__":
    unittest.main()
