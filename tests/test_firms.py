"""الحرائق الزراعية من FIRMS: الطلب وحماية المفتاح، والتصفية، واستبعاد الشعلات الغازية. بلا شبكة ولا مفتاح حقيقي."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import date, timedelta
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
        thr = {"5": [1, 2, 4]}
        one = {f"2027-05-{d}": 1 for d in range(15, 21)}
        self.assertEqual(firms.indicators(det, date(2027, 5, 20), one, thr),
                         {"fire_count_72h": 2, "fire_frp_72h": 7.5, "fire_ratio_1": 2.0, "fire_ratio_2": 1.0, "fire_ratio_3": 0.5})
        two = {d: 2 for d in one}                                                 # قمران رصدا العدد نفسه: النسبة نصفها
        self.assertEqual(firms.indicators(det, date(2027, 5, 20), two, thr)["fire_ratio_1"], 1.0)
        self.assertIsNone(firms.indicators(det, date(2027, 5, 20), {}, thr)["fire_ratio_1"])          # لا قمر عامل
        self.assertIsNone(firms.indicators(det, date(2027, 5, 20), one, {})["fire_ratio_1"])          # لا عتبات

    def test_window_ending_yesterday_covers_the_incomplete_day(self):
        det = [{"frp": 1.0, "date": "2027-05-17"}] * 6
        sats = {f"2027-05-{d}": 1 for d in range(15, 21)}
        self.assertEqual(firms.indicators(det, date(2027, 5, 20), sats, {"5": [3, 6, 12]})["fire_ratio_2"], 1.0)

    def test_real_boundaries_place_points(self):
        a = firms.Area()
        self.assertEqual((a.governorate(44.4, 33.3), a.governorate(47.8, 30.5), a.governorate(40.0, 40.0)), ("baghdad", "basra", None))


class CacheAndPipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name)
        firms._MEMO.clear()

    def area(self):
        return firms.Area(boundaries={"g": SQUARE}, cropland={"g": [[44.5, 33.5]]}, steps={"g": 0.1})

    @staticmethod
    def history(days=30, cells=()):
        return {(date(2027, 5, 20) - timedelta(days=i)).isoformat(): list(cells) for i in range(days)}

    def test_recent_history_is_backfilled_once(self):
        from datetime import datetime
        calls = []

        def op(req):
            calls.append(req.full_url)
            return Resp((HEAD + "33.5,44.5,330,0.4,0.4,2027-05-20,1030,N,VIIRS,h,2,290,8.0,D\n").encode())
        for _ in range(2):
            firms.update_cache(key=KEY, today=date(2027, 5, 20), opener=op, cache=self.cache, now=datetime(2027, 5, 20, 6))
        back = [u for u in calls if not u.endswith("/4/2027-05-17")]
        self.assertEqual(len(back), 6 * len(firms.NRT_SOURCES))                  # 26 يوماً ناقصة، مرة واحدة
        doc = json.loads((self.cache / "firms_nrt.json").read_text())
        self.assertEqual(len(doc["recent"]), 30)
        self.assertEqual(doc["recent"]["2027-05-20"], [list(firms._cell(44.5, 33.5))])

    def test_new_flare_is_masked_and_short_history_gives_no_evidence(self):
        from datetime import datetime
        firms.save_static([], "اختبار", cache=self.cache)
        rows = [row(33.5, 44.5, "h", day="2027-05-20")]
        cell = [list(firms._cell(44.5, 33.5))]

        def run(recent, at):
            (self.cache / "firms_nrt.json").write_text(json.dumps({"fetched_at": at, "rows": rows, "recent": recent}))
            return firms.by_governorate(datetime(2027, 5, 20, 6), cache=self.cache, area=self.area())
        self.assertEqual(len(run({**self.history(), **self.history(5, cell)}, "2027-05-20T05:00")[0]["g"]), 1)
        self.assertEqual(run({**self.history(), **self.history(6, cell)}, "2027-05-20T05:10")[0], {})
        dets, why = run(self.history(10), "2027-05-20T05:20")
        self.assertIsNone(dets)
        self.assertIn("ناقص", why)

    def test_climatology_covers_every_governorate_and_month(self):
        c = firms.climatology()
        self.assertEqual(set(c), set(firms.Area().crop))
        for months in c.values():
            self.assertEqual(set(months), {str(m) for m in range(1, 13)})
            for a, b, d in months.values():
                self.assertTrue(0 < a < b < d)

    def test_update_cache_keeps_working_sources_and_hides_key(self):
        from datetime import datetime
        calls = []

        def op(req):
            calls.append(req.full_url)
            if "NOAA21" in req.full_url:
                raise urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(KEY.encode()))
            return Resp((HEAD + "33.5,44.5,330,0.4,0.4,2027-05-20,1030,N,VIIRS,h,2,290,8.0,D\n").encode())
        with mock.patch("time.sleep"):
            n = firms.update_cache(key=KEY, today=date(2027, 5, 20), opener=op, cache=self.cache, now=datetime(2027, 5, 20, 6))
        doc = (self.cache / "firms_nrt.json").read_text()
        self.assertEqual(n, 2)
        self.assertTrue(any(u.endswith("/4/2027-05-17") for u in calls))                                # نافذتا 72 ساعة
        self.assertNotIn(KEY, doc)
        self.assertIn("VIIRS_NOAA21_NRT", doc)                                 # الخطأ مسجل باسم المصدر

    def test_no_mask_or_old_detections_means_no_evidence(self):
        from datetime import datetime
        dets, why = firms.by_governorate(datetime(2027, 5, 20, 6), cache=self.cache, area=self.area())
        self.assertIsNone(dets)
        self.assertIn("الشعلات", why)
        firms.save_static([], "اختبار", cache=self.cache)
        (self.cache / "firms_nrt.json").write_text('{"fetched_at": "2027-05-17T06:00", "rows": []}')
        dets, why = firms.by_governorate(datetime(2027, 5, 20, 6), cache=self.cache, area=self.area())
        self.assertIsNone(dets)
        self.assertIn("قديمة", why)

    def test_detections_reach_a_level_when_the_hazard_is_enabled(self):
        import json
        from datetime import datetime
        from agews.triggers import evaluate
        cfg = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
        self.assertFalse(cfg["hazards"]["fire"]["operational"])                   # معطّل حتى المفتاح والأرشيف
        firms.save_static([firms._cell(44.55, 33.55)], "اختبار", cache=self.cache)
        rows = [row(33.5 + i * 0.001, 44.5, "h", day="2027-05-20") for i in range(12)] + [row(33.55, 44.55, day=f"2027-05-{d}") for d in (18, 19, 20)]
        (self.cache / "firms_nrt.json").write_text(json.dumps({"fetched_at": "2027-05-20T05:00", "rows": rows, "recent": self.history()}))
        dets, why = firms.by_governorate(datetime(2027, 5, 20, 6), cache=self.cache, area=self.area())
        ind = firms.indicators(dets["g"], date(2027, 5, 20), why, {"5": [3, 10, 30]})
        self.assertEqual(ind["fire_count_72h"], 12)                              # الشعلة الثابتة مستبعدة
        self.assertEqual(evaluate(cfg["hazards"]["fire"], ind, cfg["indicators"])["level"], 2)


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name)

    def opener(self, calls):
        def op(req):
            if "data_availability" in req.full_url:
                return Resp(b"data_id,min_date,max_date\nVIIRS_SNPP_SP,2012-01-20,2026-08-31\n")
            calls.append(req.full_url)
            from datetime import timedelta
            n, day = req.full_url.rsplit("/", 2)[1:]
            d0 = date.fromisoformat(day)
            # شعلة ثابتة كل ليلة، وحريق حقل مرة واحدة
            body = HEAD + "".join(f"30.5,47.8,330,0.4,0.4,{d0 + timedelta(days=i)},0100,N,VIIRS,n,2,290,20.0,N\n" for i in range(int(n)))
            if day == "2026-06-06":
                body += f"30.9,47.0,330,0.4,0.4,{day},1030,N,VIIRS,h,2,290,9.0,D\n"
            return Resp(body.encode())
        return op

    def test_import_is_resumable_and_builds_the_flare_mask(self):
        calls = []
        n = firms.import_archive(date(2026, 5, 1), date(2026, 6, 30), sources=("VIIRS_SNPP_SP",), key=KEY,
                                 opener=self.opener(calls), cache=self.cache, log=lambda m: None)
        self.assertEqual(n, 2)
        first = len(calls)
        again = firms.import_archive(date(2026, 5, 1), date(2026, 6, 30), sources=("VIIRS_SNPP_SP",), key=KEY,
                                     opener=self.opener(calls), cache=self.cache, log=lambda m: None)
        self.assertEqual((again, len(calls)), (0, first))                       # الأشهر المكتملة لا تُطلب ثانية
        self.assertNotIn(KEY, (self.cache / "firms_archive.json").read_text())
        cells = firms.build_static_from_archive(date(2026, 7, 1), cache=self.cache)
        static = {tuple(c) for c in __import__("json").loads((self.cache / "firms_static.json").read_text())["cells"]}
        self.assertEqual(cells, 1)
        self.assertIn(firms._cell(47.8, 30.5), static)                           # الشعلة (كشف في كل دفعة)
        self.assertNotIn(firms._cell(47.0, 30.9), static)                        # حريق الحقل

    def test_old_months_keep_only_vegetation_fires(self):
        import json

        def op(req):
            if "data_availability" in req.full_url:
                return Resp(b"data_id,min_date,max_date\nVIIRS_SNPP_SP,2012-01-20,2026-08-31\n")
            day = req.full_url.rsplit("/", 1)[1]
            h = HEAD.strip() + ",type\n"
            return Resp((h + f"30.5,47.8,330,0.4,0.4,{day},0100,N,VIIRS,n,2,290,20.0,N,2\n"
                         f"30.9,47.0,330,0.4,0.4,{day},1030,N,VIIRS,h,2,290,9.0,D,0\n").encode())
        for start, end in ((date(2015, 6, 1), date(2015, 6, 30)), (date(2026, 6, 1), date(2026, 6, 30))):
            firms.import_archive(start, end, sources=("VIIRS_SNPP_SP",), key=KEY, opener=op, cache=self.cache, log=lambda m: None)
        rows = json.loads((self.cache / "firms_archive.json").read_text())["rows"]
        self.assertEqual({c[5] for c in rows if c[0] < "2016"}, {"0"})
        self.assertEqual({c[5] for c in rows if c[0] > "2026"}, {"0", "2"})          # سنة القناع كاملة

    def test_months_beyond_the_archive_are_not_marked_complete(self):
        import json
        calls = []
        firms.import_archive(date(2026, 8, 1), date(2026, 11, 30), sources=("VIIRS_SNPP_SP",), key=KEY,
                             opener=self.opener(calls), cache=self.cache, log=lambda m: None)
        doc = json.loads((self.cache / "firms_archive.json").read_text())
        self.assertEqual(list(doc["months"]), ["2026-08"])                       # أيلول وما بعده لم يُنشر: يُطلب لاحقاً
        self.assertLessEqual(max(c[0] for c in doc["rows"]), "2026-08-31")

    def test_incomplete_month_is_replaced_not_duplicated(self):
        import json
        calls = []
        firms.import_archive(date(2026, 6, 1), date(2026, 6, 10), sources=("VIIRS_SNPP_SP",), key=KEY,
                             opener=self.opener(calls), cache=self.cache, log=lambda m: None)
        n1 = len(json.loads((self.cache / "firms_archive.json").read_text())["rows"])
        firms.import_archive(date(2026, 6, 1), date(2026, 6, 10), sources=("VIIRS_SNPP_SP",), key=KEY,
                             opener=self.opener(calls), cache=self.cache, log=lambda m: None)
        doc = json.loads((self.cache / "firms_archive.json").read_text())
        self.assertEqual(len(doc["rows"]), n1)
        self.assertNotIn("2026-06", doc["months"])                               # الشهر الناقص لا يُعلَّم مكتملاً


class ReasonTest(unittest.TestCase):
    def test_fire_reason_in_both_languages_and_alert_validity(self):
        from datetime import datetime
        from agews import alerts, mailer
        r = {"hazards": {"fire": {"level": 2, "indicators": {"fire_count_72h": 12, "fire_frp_72h": 96.0}, "evidence": []}}}
        ar, en = mailer.plain_reason(r, "fire", "ar"), mailer.plain_reason(r, "fire", "en")
        self.assertIn("12", ar)
        self.assertIn("96", ar)
        self.assertIn("12 fire detections on cropland", en)
        self.assertEqual(alerts.valid_until("fire", {"type": "observed"}, datetime(2027, 5, 20, 6), {}), "2027-05-23T06:00")
        self.assertEqual(alerts.NATURE["observed"], "رصد بالأقمار الصناعية")


if __name__ == "__main__":
    unittest.main()
