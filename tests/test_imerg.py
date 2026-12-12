"""IMERG عبر OPeNDAP: الروابط، وقراءة الإخراج النصي، وحماية الرمز، ومتوسط الأراضي الزراعية. بلا شبكة ولا رمز حقيقي."""
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import imerg as IM  # noqa: E402

TOK = "eyJ0ZXN0IjoidG9rZW4ifQ.fake.signature"


class Resp(io.BytesIO):
    status, headers = 200, {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ascii_for(values_by_lon):
    (x0, _), _ = IM.bbox_slices()
    lines = ["Dataset: 3B-MO.MS.MRG.3IMERG.20240101-S000000-E235959.01.V07B.HDF5", "precipitation.precipitation[1][101][86]"]
    for k, row in enumerate(values_by_lon):
        lines.append(f"precipitation.precipitation[0][{x0 + k}], " + ", ".join(str(v) for v in row))
    return "\n".join(lines)


class ImergTest(unittest.TestCase):
    def test_grid_index_and_urls(self):
        self.assertEqual(IM.index(-179.95, -89.95), (0, 0))
        self.assertEqual(IM.index(44.35, 33.35), (2243, 1233))
        u = IM.monthly_url(date(2024, 1, 1))
        self.assertTrue(u.startswith(f"{IM.BASE}/GPM_3IMERGM.07/2024/3B-MO.MS.MRG.3IMERG.20240101-S000000-E235959.01.V07B.HDF5.ascii?precipitation[0:0]["))
        self.assertIn("/GPM_3IMERGDL.07/2026/12/3B-DAY-L.MS.MRG.3IMERG.20261210-", IM.daily_late_url(date(2026, 12, 10)))

    def test_parse_ascii_and_nodata(self):
        (x0, _), (y0, _) = IM.bbox_slices()
        g = IM.parse_ascii(ascii_for([[0.1, 0.2, -9999.9], [0.3, 0.4, 0.5]]))
        self.assertEqual((g[(x0, y0)], g[(x0 + 1, y0 + 2)], g[(x0, y0 + 2)]), (0.1, 0.5, None))
        with self.assertRaises(IM.ImergError):
            IM.parse_ascii("Error { message = \"denied\" }")

    def test_token_is_protected_and_required(self):
        def deny(req):
            self.assertEqual(req.get_header("Authorization"), f"Bearer {TOK}")
            raise urllib.error.HTTPError("u", 401, "x", {}, io.BytesIO(TOK.encode()))
        with self.assertRaises(IM.ImergError) as e:
            IM.fetch(IM.monthly_url(date(2024, 1, 1)), tok=TOK, opener=deny)
        self.assertNotIn(TOK, str(e.exception))
        self.assertIn("GESDISC", str(e.exception))
        with self.assertRaisesRegex(IM.ImergError, "صفحة دخول"):
            IM.fetch("https://x.test/a", tok=TOK, opener=lambda r: Resp(b"<!DOCTYPE html><html>login</html>"))
        with mock.patch.object(IM, "token", return_value=None), self.assertRaisesRegex(IM.ImergError, "لا رمز"):
            IM.fetch("https://x.test/a")
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EARTHDATA_TOKEN", None)
            p = Path(d) / "t"
            p.write_text(TOK)
            os.chmod(p, 0o644)
            with self.assertRaisesRegex(IM.ImergError, "chmod 600"):
                IM.token(p)
            os.chmod(p, 0o600)
            self.assertEqual(IM.token(p), TOK)

    def test_cropland_mean_monthly_total_and_percent_of_normal(self):
        (x0, _), (y0, _) = IM.bbox_slices()
        lon0, lat0 = IM.LON0 + x0 * IM.RES, IM.LAT0 + y0 * IM.RES
        g = {(x0, y0): 0.2, (x0 + 1, y0): 0.4, (x0, y0 + 1): None}
        self.assertEqual(IM.cropland_mean(g, [[lon0, lat0], [lon0 + 0.1, lat0]]), 0.3)
        self.assertIsNone(IM.cropland_mean(g, [[lon0, lat0 + 0.1], [lon0 + 5, lat0]]))       # أقل من نصف القيم صالحة
        self.assertEqual(IM.monthly_total_mm(0.1, date(2024, 1, 1)), 74.4)                    # 0.1 ملم/ساعة × 744 ساعة
        self.assertEqual(IM.pct_normal(50, [100] * 20), 50)
        self.assertIsNone(IM.pct_normal(50, [100] * 10))                                      # مناخ قصير


if __name__ == "__main__":
    unittest.main()
