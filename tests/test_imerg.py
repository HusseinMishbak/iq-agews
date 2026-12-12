"""IMERG عبر OPeNDAP: الروابط، وقراءة الإخراج النصي، وحماية الرمز، ومتوسط الأراضي الزراعية. بلا شبكة ولا رمز حقيقي."""
import calendar
import io
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import alerts as AL, i18n, imerg as IM, net  # noqa: E402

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
        u = IM.data_url(IM.MONTHLY, 2024, "f.HDF5")
        self.assertTrue(u.startswith(f"{IM.BASE}/GPM_3IMERGM.07/2024/f.HDF5.ascii?precipitation%5B0:0%5D%5B"))

    def test_catalog_takes_the_real_file_name_whatever_the_release(self):
        names = ["3B-DAY-L.MS.MRG.3IMERG.20260101-S000000-E235959.V07B.nc4", "3B-DAY-L.MS.MRG.3IMERG.20260601-S000000-E235959.V07C.nc4"]
        html = "".join(f'<a href="{n}.dmr.html">{n}</a>' for n in names).encode()
        self.assertEqual(IM.catalog(IM.DAILY_LATE, "2026/06", opener=lambda r: Resp(html)), {"2026-01-01": names[0], "2026-06-01": names[1]})

        def missing(req):
            self.assertIsNone(req.get_header("Authorization"))               # الفهرس عام
            raise urllib.error.HTTPError("u", 404, "x", {}, io.BytesIO(b""))
        self.assertEqual(IM.catalog(IM.DAILY_LATE, "2027/01", opener=missing), {})

    def test_parse_ascii_and_nodata(self):
        (x0, _), (y0, _) = IM.bbox_slices()
        g = IM.parse_ascii(ascii_for([[0.1, 0.2, -9999.9], [0.3, 0.4, 0.5]]))
        self.assertEqual((g[(x0, y0)], g[(x0 + 1, y0 + 2)], g[(x0, y0 + 2)]), (0.1, 0.5, None))
        with self.assertRaises(IM.ImergError):
            IM.parse_ascii("Error { message = \"denied\" }")

    def test_parse_both_real_row_formats(self):
        """صفوف كما أعادها GES DISC في 2026-12-12، لصندوق 44.0–44.2 شرقاً و33.0–33.1 شمالاً."""
        box = (44.0, 33.0, 44.2, 33.1)
        (x0, _), (y0, _) = IM.bbox_slices(box)
        monthly = "Dataset: a.HDF5\nprecipitation[0][0], 0.069\nprecipitation[0][1], 0.058\n"
        daily = ("Dataset: b.nc4\nprecipitation.lat, 33.05\n"
                 "precipitation.precipitation[precipitation.time=17104][precipitation.lon=43.95], 2.915\n"
                 "precipitation.precipitation[precipitation.time=17104][precipitation.lon=44.05], 2.46\n")
        self.assertEqual(IM.parse_ascii(monthly, box), {(x0, y0): 0.069, (x0 + 1, y0): 0.058})
        self.assertEqual(IM.parse_ascii(daily, box), {(x0, y0): 2.915, (x0 + 1, y0): 2.46})

    def test_token_is_protected_and_required(self):
        def deny(req):
            self.assertEqual(req.get_header("Authorization"), f"Bearer {TOK}")
            raise urllib.error.HTTPError("u", 401, "x", {}, io.BytesIO(TOK.encode()))
        with self.assertRaises(IM.ImergError) as e:
            IM.fetch("https://x.test/a", tok=TOK, opener=deny)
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

    def test_cropland_mean_and_monthly_total(self):
        (x0, _), (y0, _) = IM.bbox_slices()
        lon0, lat0 = IM.LON0 + x0 * IM.RES, IM.LAT0 + y0 * IM.RES
        g = {(x0, y0): 0.2, (x0 + 1, y0): 0.4, (x0, y0 + 1): None}
        self.assertEqual(IM.cropland_mean(g, [[lon0, lat0], [lon0 + 0.1, lat0]]), 0.3)
        self.assertIsNone(IM.cropland_mean(g, [[lon0, lat0 + 0.1], [lon0 + 5, lat0]]))       # أقل من نصف القيم صالحة
        self.assertEqual(IM.monthly_total_mm(0.1, date(2024, 1, 1)), 74.4)                    # 0.1 ملم/ساعة × 744 ساعة


class StoreTest(unittest.TestCase):
    """خادم وهمي: النهائي حتى 2025-09، وLate يزيد 25% على النهائي، و2026 بنصف الهطول المعتاد."""
    def server(self, fail_after=None):
        self.calls = []

        def op(req):
            u = req.full_url
            if u.endswith("contents.html"):
                p = u.split("/")
                if "GPM_3IMERGM" in u:
                    y = int(p[-2])
                    n = 12 if y < 2025 else 9 if y == 2025 else 0
                    return Resp("".join(f"<a>3B-MO.MS.MRG.3IMERG.{y}{m:02d}01-S000000-E235959.{m:02d}.V07B.HDF5</a>" for m in range(1, n + 1)).encode())
                y, m = int(p[-3]), int(p[-2])
                last = 10 if (y, m) == (2026, 12) else calendar.monthrange(y, m)[1]
                return Resp("".join(f"<a>3B-DAY-L.MS.MRG.3IMERG.{y}{m:02d}{d:02d}-S000000-E235959.V07C.nc4</a>" for d in range(1, last + 1)).encode())
            self.calls.append(u)
            if fail_after and len(self.calls) > fail_after:
                raise urllib.error.HTTPError("u", 401, "x", {}, io.BytesIO(b""))
            v = 0.05 if "3B-MO" in u else 0.05 * 24 * 1.25 * (0.5 if "/2026/" in u else 1)
            return Resp(ascii_for([[v, v]]).encode())
        return op

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (x0, _), (y0, _) = IM.bbox_slices()
        self.pts = {"g": [[IM.LON0 + x0 * IM.RES, IM.LAT0 + y0 * IM.RES]]}

    def run_import(self, op):
        return IM.import_all(date(2026, 12, 12), self.pts, tok=TOK, opener=op, cache=self.d, log=lambda m: None, sleep=lambda s: None)

    def test_late_is_corrected_before_comparison_with_the_final_climatology(self):
        with mock.patch.object(IM.cropmask, "outdated", lambda *a: set()):
            r = self.run_import(self.server())
            self.assertEqual((r["months"], r["last_final"], r["last_day"]), (24 * 12 + 9, "2025-09", "2026-12-10"))
            s = IM.series(self.d)["g"]
            self.assertEqual(s["factor"], 0.8)
            c = IM.context(s, "2026-11")
            self.assertEqual((c["pct_normal"], c["pct_uncorrected"], c["late"]), (50, 62, True))           # بلا تصحيح كانت ستظهر 62%
            self.assertIsNone(IM.context(s, "2026-12"))                          # شهر لم يكتمل
            self.assertIsNone(IM.context(s, "2026-05"))                          # خارج المجلوب
            self.assertIsNone(IM.context(s, "2026-11", min_clim_mm=500))         # موسم جاف
            self.assertIsNone(IM.context({**s, "factor": None}, "2026-11"))      # بلا تداخل كافٍ
            self.assertIsNone(IM.context(None, "2026-11"))
            self.run_import(self.server())
            self.assertEqual(self.calls, [])                                     # لا طلب لما خُزن
        self.assertNotIn(TOK, (self.d / "imerg.json").read_text())

    def test_failure_stops_and_keeps_what_was_read(self):
        with mock.patch.object(IM.cropmask, "outdated", lambda *a: set()):
            with self.assertRaises(IM.ImergError):
                self.run_import(self.server(fail_after=5))
            self.assertEqual(len(self.calls), 6)                                 # لا مئات الطلبات المرفوضة
            self.assertEqual(len(IM._load_store(self.d)["done_months"]), 5)
            self.assertEqual(IM.series(self.d)["g"]["factor"], None)

    def test_changed_cropland_points_restart_the_record(self):
        IM._save_store({"monthly": {"g": {"2001-01": 1}}, "daily": {}, "done_months": ["2001-01"], "done_days": []}, self.d)
        with mock.patch.object(IM.cropmask, "outdated", lambda *a: {"g"}):
            self.assertEqual(IM.series(self.d), {})
            self.run_import(self.server())
        self.assertIn("2001-01", IM._load_store(self.d)["done_months"])
        self.assertNotEqual(IM._load_store(self.d)["monthly"]["g"]["2001-01"], 1)


class ConfidenceTest(unittest.TestCase):
    def vote(self, spi=None, pct=None, level=2):
        h = {"level": level}
        if spi is not None:
            h["chirps"] = {"spi3": spi, "month": "2026-11"}
        if pct is not None:
            h["imerg"] = {"pct_normal": pct, "month": "2026-11"}
        return AL.satellite_rain(h)

    def test_two_satellite_sources_count_once(self):
        self.assertEqual(self.vote(pct=70)[0], 1)
        self.assertEqual(self.vote(pct=85), (0, []))
        self.assertEqual(self.vote(pct=100)[0], -1)
        self.assertEqual(self.vote(spi=-1.5, pct=40)[0], 1)                      # اتفاقهما لا يُحسب مرتين
        self.assertEqual(self.vote(spi=0.5, pct=130)[0], -1)
        v, why = self.vote(spi=0.5, pct=40)
        self.assertEqual((v, len(why)), (0, 3))                                  # تعارض: لا أثر، ويُذكر
        self.assertEqual(self.vote(spi=-2, pct=10, level=0), (0, []))

    def test_verdict_must_hold_with_and_without_the_late_correction(self):
        def vote(a, b):
            return AL.satellite_rain({"level": 1, "imerg": {"pct_normal": a, "pct_uncorrected": b, "month": "2026-11"}})[0]
        self.assertEqual([vote(50, 62), vote(60, 90), vote(120, 110), vote(105, 95)], [1, 0, -1, 0])

    def test_reasons_have_english(self):
        for spi, pct in ((0.5, 40), (-1.5, 130)):
            for r in self.vote(spi, pct)[1]:
                self.assertIsNone(i18n.AR.search(i18n.tx(r)), r)


class RedirectTest(unittest.TestCase):
    def test_token_is_not_sent_to_another_host(self):
        h = net._SafeRedirect()
        req = urllib.request.Request("https://a.test/x", headers={"Authorization": f"Bearer {TOK}"})
        self.assertIsNone(h.redirect_request(req, None, 302, "", {}, "https://b.test/y").get_header("Authorization"))
        self.assertIsNone(h.redirect_request(req, None, 302, "", {}, "http://a.test/y").get_header("Authorization"))
        self.assertIsNotNone(h.redirect_request(req, None, 302, "", {}, "https://a.test/y").get_header("Authorization"))


if __name__ == "__main__":
    unittest.main()
