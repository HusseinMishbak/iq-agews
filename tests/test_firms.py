"""الحرائق الزراعية من FIRMS: الطلب وحماية المفتاح، والتصفية، واستبعاد الشعلات الغازية. بلا شبكة ولا مفتاح حقيقي."""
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

from agews import firms  # noqa: E402

KEY = "abcdef0123456789abcdef0123456789"
HEAD = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
SQUARE = [[[[44.0, 33.0], [45.0, 33.0], [45.0, 34.0], [44.0, 34.0], [44.0, 33.0]]]]       # محافظة وهمية


class Resp(io.BytesIO):
    status, headers = 200, {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_returning(body, seen=None):
    def op(req):
        if seen is not None:
            seen.append(req.full_url)
        if isinstance(body, Exception):
            raise body
        return Resp(body.encode())
    return op


def row(lat, lon, conf="n", day="2027-05-20", frp=5.0, **kw):
    return {"latitude": str(lat), "longitude": str(lon), "confidence": conf, "acq_date": day, "acq_time": "1030",
            "satellite": "N", "frp": str(frp), **kw}


class FetchTest(unittest.TestCase):
    def test_url_and_parsing(self):
        seen = []
        rows = firms.fetch("VIIRS_SNPP_NRT", 2, date(2027, 5, 20), key=KEY,
                           opener=opener_returning(HEAD + "33.5,44.5,330,0.4,0.4,2027-05-20,1030,N,VIIRS,n,2.0NRT,290,6.1,D\n", seen))
        self.assertEqual(seen[0], f"{firms.API}/{KEY}/VIIRS_SNPP_NRT/38.7,28.9,48.7,37.4/2/2027-05-20")
        self.assertEqual((rows[0]["confidence"], rows[0]["frp"]), ("n", "6.1"))

    def test_key_never_appears_in_errors(self):
        for body in (urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(f"Invalid MAP_KEY {KEY}".encode())),
                     f"Invalid MAP_KEY: {KEY}"):                                 # نص خطأ بحالة 200
            with self.assertRaises(firms.FirmsError) as e:
                firms.fetch("VIIRS_SNPP_NRT", key=KEY, opener=opener_returning(body))
            self.assertNotIn(KEY, str(e.exception))

    def test_range_is_split_in_five_day_batches(self):
        seen = []
        firms.fetch_range("VIIRS_SNPP_SP", date(2027, 5, 1), date(2027, 5, 12), key=KEY, opener=opener_returning(HEAD, seen))
        self.assertEqual([u.rsplit("/", 2)[1:] for u in seen], [["5", "2027-05-01"], ["5", "2027-05-06"], ["2", "2027-05-11"]])
        with self.assertRaises(firms.FirmsError):
            firms.fetch("VIIRS_SNPP_NRT", 6, key=KEY, opener=opener_returning(HEAD))

    def test_missing_or_exposed_key(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FIRMS_MAP_KEY", None)
            p = Path(d) / "k"
            self.assertIsNone(firms.map_key(p))
            seen = []
            with mock.patch.object(firms, "map_key", return_value=None), self.assertRaisesRegex(firms.FirmsError, "لا مفتاح"):
                firms.fetch("VIIRS_SNPP_NRT", opener=opener_returning(HEAD, seen))
            self.assertEqual(seen, [])                                             # لا طلب بلا مفتاح
            p.write_text(KEY)
            os.chmod(p, 0o644)
            with self.assertRaisesRegex(firms.FirmsError, "chmod 600"):
                firms.map_key(p)
            os.chmod(p, 0o600)
            self.assertEqual(firms.map_key(p), KEY)


class FilterTest(unittest.TestCase):
    def area(self):
        # أرض زراعية في خلايا 0.1° حول (44.5, 33.5) فقط
        return firms.Area(boundaries={"g": SQUARE}, cropland={"g": [[44.5, 33.5], [44.6, 33.5]]}, steps={"g": 0.1})

    def test_four_filters_and_reasons(self):
        rows = [row(33.5, 44.5), row(33.52, 44.61, "h"),              # زراعي، يُقبل
                row(33.5, 44.5, "l"),                                     # ثقة منخفضة
                row(35.0, 44.5),                                          # خارج المحافظة
                row(33.9, 44.9),                                          # داخلها، ليس زراعياً
                row(33.5, 44.5, type="2"),                                # مصدر ثابت حسب أرشيف SP
                {"latitude": "x", "longitude": "44"}]
        out, dropped = firms.agricultural(rows, self.area())
        self.assertEqual(len(out["g"]), 2)
        self.assertEqual(dropped, {"confidence": 1, "outside": 1, "not_cropland": 1, "static": 1, "invalid": 1})

    def test_recurring_hotspot_is_a_static_source(self):
        flare = [row(33.501, 44.501, day=f"2026-{m:02d}-{d:02d}") for m in range(1, 13) for d in (5, 15, 25)]   # 36 يوماً
        once = [row(33.55, 44.55, day="2026-06-01")]
        static = firms.static_cells(flare + once)
        self.assertIn(firms._cell(44.501, 33.501), static)
        self.assertNotIn(firms._cell(44.55, 33.55), static)
        out, dropped = firms.agricultural([row(33.5012, 44.5013), row(33.55, 44.55)], self.area(), static)
        self.assertEqual((len(out["g"]), dropped["static"]), (1, 1))

    def test_indicators_count_last_three_days(self):
        det = [{"frp": 5.0, "date": "2027-05-20"}, {"frp": 2.5, "date": "2027-05-18"}, {"frp": 9.0, "date": "2027-05-17"}]
        self.assertEqual(firms.indicators(det, date(2027, 5, 20)), {"fire_count_72h": 2, "fire_frp_72h": 7.5})

    def test_real_boundaries_place_points(self):
        a = firms.Area()
        self.assertEqual((a.governorate(44.4, 33.3), a.governorate(47.8, 30.5), a.governorate(40.0, 40.0)), ("baghdad", "basra", None))


if __name__ == "__main__":
    unittest.main()
