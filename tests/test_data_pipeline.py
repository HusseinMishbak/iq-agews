"""المرحلة 4: ضبط الجودة، وبيانات الـCache الوصفية والصلاحية، ومعالجة 429. بلا شبكة."""
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import cache as C  # noqa: E402
from agews import pipeline  # noqa: E402
from agews import qc as QC  # noqa: E402
from agews import sources as S  # noqa: E402

CFG = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
TODAY = date(2026, 12, 11)
NOW = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
GOV = {"id": "basra", "name": "البصرة", "zone": "south", "pilot": True, "lat": 30.5, "lon": 47.8}


class QCTest(unittest.TestCase):
    def test_out_of_range_and_nodata_become_none(self):
        out, rep = QC.clean({"time": ["a", "b", "c", "d"], "precipitation_sum": [1.0, -5.0, -999.0, None]})
        self.assertEqual(out["precipitation_sum"], [1.0, None, None, None])
        v = rep["variables"]["precipitation_sum"]
        self.assertEqual((v["out_of_range"], v["nodata"], v["missing"]), (1, 1, 3))
        self.assertFalse(QC.summary_ok(rep))

    def test_unknown_variable_untouched(self):
        out, _ = QC.clean({"time": ["a"], "precipitation_anomaly": [-40.0]})
        self.assertEqual(out["precipitation_anomaly"], [-40.0])  # الشذوذ قد يكون سالباً

    def test_time_order_and_duplicates(self):
        self.assertTrue(QC.check_time(["2026-01-02", "2026-01-01"]))
        self.assertTrue(QC.check_time(["2026-01-01", "2026-01-01"]))
        self.assertEqual(QC.check_time(["2026-01-01", "2026-01-02"]), [])


class CacheMetaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, obj, fetched):
        (self.root / f"{name}.json").write_text(json.dumps(obj), "utf-8")
        C.write_meta(name, obj, now=fetched, root=self.root)

    def test_kind_of(self):
        self.assertEqual(C.kind_of("archive_era5_basra"), "archive_era5")
        self.assertEqual(C.kind_of("riverpt_basra"), "riverpt")
        self.assertEqual(C.kind_of("river_basra"), "river")

    def test_meta_records_last_valid_data_not_fetch_time(self):
        self._write("archive_era5_x", {"time": ["2026-12-01", "2026-12-02", "2026-12-03"],
                                       "precipitation_sum": [0.0, 1.0, None]}, NOW)
        m = C.read_meta("archive_era5_x", root=self.root)
        self.assertEqual(m["last_data_time"], "2026-12-02")
        self.assertEqual(m["source_id"], "om_era5_archive")
        self.assertEqual(m["data_nature"], "reanalysis")

    def test_old_forecast_is_expired(self):
        self._write("dust_x", {"time": ["2026-12-12T00:00"], "dust": [10]}, NOW - timedelta(hours=40))
        f = C.freshness("dust_x", today=TODAY, now=NOW, root=self.root)
        self.assertEqual(f["status"], "expired")

    def test_forecast_horizon_in_past_is_expired(self):
        self._write("fc16_x", {"time": ["2026-12-09", "2026-12-10"], "temperature_2m_max": [20, 21]}, NOW)
        self.assertEqual(C.freshness("fc16_x", today=TODAY, now=NOW, root=self.root)["status"], "expired")

    def test_lagging_reanalysis_is_stale_not_expired(self):
        self._write("archive_era5_x", {"time": ["2026-11-01"], "precipitation_sum": [0.0]}, NOW)
        f = C.freshness("archive_era5_x", today=TODAY, now=NOW, root=self.root)
        self.assertEqual(f["status"], "stale")
        self.assertEqual(f["data_lag_days"], 40)

    def test_fresh_and_missing(self):
        self._write("archive_era5_x", {"time": ["2026-12-05"], "precipitation_sum": [0.0]}, NOW)
        self.assertEqual(C.freshness("archive_era5_x", today=TODAY, now=NOW, root=self.root)["status"], "fresh")
        self.assertEqual(C.freshness("archive_era5_y", today=TODAY, now=NOW, root=self.root)["status"], "missing")

    def test_legacy_file_without_meta_is_estimated(self):
        (self.root / "seas_x.json").write_text(json.dumps({"time": ["2027-01-01"], "precipitation_mean": [10]}), "utf-8")
        m = C.read_meta("seas_x", root=self.root)
        self.assertTrue(m["estimated"])
        self.assertEqual(m["last_data_time"], "2027-01-01")

    def test_future_only_drops_past_steps(self):
        b = C.future_only({"time": ["2026-12-10T23:00", "2026-12-11T00:00"], "dust": [1, 2]}, TODAY)
        self.assertEqual(b, {"time": ["2026-12-11T00:00"], "dust": [2]})

    def test_save_writes_meta_and_cached_only_reads(self):
        with mock.patch.object(S, "CACHE", self.root):
            S._save("dust_x", {"time": ["2026-12-12T00:00"], "dust": [5]}, url="https://example.test")
            self.assertEqual(S.cached_only("dust", "x")["dust"], [5])
        self.assertTrue((self.root / "dust_x.meta.json").exists())


def http_error(code, body, headers=None):
    return urllib.error.HTTPError("https://h.test/x", code, "err", headers or {}, io.BytesIO(body.encode()))


class RateLimitTest(unittest.TestCase):
    def setUp(self):
        S._BLOCKED.clear()

    def tearDown(self):
        S._BLOCKED.clear()

    def test_daily_limit_stops_immediately_and_blocks_host(self):
        calls, sleeps = [], []

        def opener(req):
            calls.append(req.full_url)
            raise http_error(429, json.dumps({"error": True, "reason": "Daily API request limit exceeded."}))
        with self.assertRaises(S.RateLimited):
            S._get("https://h.test/x", {"a": 1}, sleep=sleeps.append, opener=opener)
        self.assertEqual((len(calls), sleeps), (1, []))  # لا انتظار لحد يومي
        with self.assertRaises(S.RateLimited):  # الطلب التالي لنفس المضيف لا يُرسل
            S._get("https://h.test/y", {}, sleep=sleeps.append, opener=opener)
        self.assertEqual(len(calls), 1)

    def test_minute_limit_honors_retry_after_then_succeeds(self):
        sleeps, n = [], {"i": 0}

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req):
            n["i"] += 1
            if n["i"] == 1:
                raise http_error(429, json.dumps({"reason": "Minutely API request limit exceeded"}), {"Retry-After": "7"})
            return Resp(b'{"ok": 1}')
        self.assertEqual(S._get("https://h.test/x", {}, sleep=sleeps.append, opener=opener), {"ok": 1})
        self.assertEqual(sleeps, [7])

    def test_wait_is_capped(self):
        sleeps = []

        def opener(req):
            raise http_error(429, "{}", {"Retry-After": "3600"})
        with self.assertRaises(S.RateLimited):
            S._get("https://h.test/x", {}, retries=2, sleep=sleeps.append, opener=opener)
        self.assertEqual(sleeps, [S.MAX_WAIT])


class PipelineFreshnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [mock.patch.object(S, "CACHE", self.root), mock.patch.object(C, "CACHE", self.root)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def _write(self, name, obj, hours_ago):
        (self.root / f"{name}.json").write_text(json.dumps(obj), "utf-8")
        C.write_meta(name, obj, now=datetime.now(timezone.utc) - timedelta(hours=hours_ago), root=self.root)

    def test_expired_forecast_not_used(self):
        today = date.today()
        self._write("dust_basra", {"time": [f"{today}T00:00", f"{today}T01:00"], "dust": [5000, 5000]}, hours_ago=72)
        out = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=today)
        self.assertTrue(out["hazards"]["dust"]["no_data"])
        self.assertTrue(any("عمر الجمع" in r for r in out["hazards"]["dust"]["reasons"]))
        self.assertEqual(out["data_status"]["dust"]["status"], "expired")
        self.assertNotIn("dust", out["coverage"]["evaluated"])

    def test_fresh_forecast_used_and_past_hours_dropped(self):
        today = date.today()
        y = today - timedelta(days=1)
        self._write("dust_basra", {"time": [f"{y}T23:00"] + [f"{today + timedelta(days=d)}T{h:02d}:00" for d in range(3) for h in range(24)],
                                     "dust": [99999 - 1] + [10] * 72}, hours_ago=1)
        out = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=today)
        self.assertEqual(out["data_status"]["dust"]["status"], "fresh")
        self.assertEqual(out["data_status"]["dust"]["mode"], "offline")
        self.assertIn("dust", out["coverage"]["evaluated"])
        # قيمة أمس الضخمة حُذفت: الماضي لا يُعامل على أنه توقع
        self.assertEqual(out["hazards"]["dust"]["series"],
                         [{"t": (today + timedelta(days=d)).isoformat(), "max": 10} for d in range(3)])

    def test_missing_files_reported(self):
        out = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=date.today())
        self.assertEqual(out["data_status"]["archive_era5"]["status"], "missing")
        self.assertIn("لا يوجد ملف مخزن", out["hazards"]["drought"]["reasons"])


if __name__ == "__main__":
    unittest.main()
