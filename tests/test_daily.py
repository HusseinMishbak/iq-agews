"""سجل التوقعات الصادرة، والتشغيل اليومي، وفجوة الأنهار بعد انقطاع طويل. بلا شبكة."""
import json
import plistlib
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import daily
from agews import cache as C
from agews import forecast_log as FL
from agews import sources as S


def result(gid="a", level=2, mode="live", status="fresh", **extra):
    return {"id": gid, "hazards": {"dust": {"level": level, **extra}}, "data_status": {"dust": {"mode": mode, "status": status}}}


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)


class ForecastLogTest(Tmp):
    def rec(self, day, *rs, **kw):
        return FL.record({"generated": f"{day}T06:00", "results": list(rs), **kw}, self.d)

    def test_only_live_fresh_forecasts_are_recorded(self):
        self.rec("2027-01-01", result("a"), result("b", mode="cache_fallback"), result("c", mode="offline"),
                 result("d", status="expired"), result("e", level=None), result("f", out_of_season=True))
        self.assertEqual(FL.load(self.d), {"2027-01-01": {"dust": {"a": 2}}})
        self.rec("2027-01-02", result("a"), demo=True)
        self.rec("2027-01-02", result("a"), sandbox="winter")
        self.rec("2027-01-02", result("a", mode="offline"))
        self.assertEqual(list(FL.load(self.d)), ["2027-01-01"])

    def test_same_day_rerun_replaces_and_keeps_others(self):
        self.rec("2027-01-01", result("a", 1), result("b", 1))
        self.rec("2027-01-01", result("a", 3))
        self.assertEqual(FL.load(self.d)["2027-01-01"]["dust"], {"a": 3, "b": 1})

    def test_compares_only_complete_horizons_and_hides_small_samples(self):
        log = {f"2027-01-{i:02d}": {"dust": {"a": 1 if i <= 9 else 0}} for i in range(1, 21)}
        obs = {"dust": {"a": {f"2027-01-{i:02d}": 1 if i % 2 else 0 for i in range(1, 16)}}}
        x = FL.verify(log, obs)["hazards"]["dust"]
        self.assertEqual((x["issued"], x["verified"], x["pending"]), (20, 15, 5))
        c = x["levels"]["1"]
        self.assertEqual((c["hits"], c["misses"], c["false_alarms"]), (5, 3, 4))
        self.assertIsNone(c["pod"])                      # 8 حالات أقل من MIN_EVENTS
        obs["dust"]["a"].update({f"2027-01-{i:02d}": 1 for i in range(16, 21)})
        c = FL.verify(log, obs)["hazards"]["dust"]["levels"]["1"]
        self.assertEqual((c["hits"] + c["misses"], c["pod"]), (13, 0.385))


class DailyTest(Tmp):
    NOW = datetime(2027, 1, 1, 6)

    def setUp(self):
        super().setUp()
        p = mock.patch.object(daily, "BACKUP", self.d / "backup")      # لا يُكتب في مجلد المستخدم
        p.start()
        self.addCleanup(p.stop)

    def test_irreplaceable_files_are_backed_up_and_old_copies_rotated(self):
        (self.d / "forecast_log.json").write_text('{"x": 1}')
        for i in range(33):
            self.run_daily(self.NOW + timedelta(days=i))
        days = sorted(p.name for p in (self.d / "backup").iterdir())
        self.assertEqual((len(days), days[-1]), (30, "2027-02-02"))
        self.assertEqual((self.d / "backup" / days[-1] / "forecast_log.json").read_text(), '{"x": 1}')

    def test_shadow_trial_log_is_backed_up_and_rotated(self):
        (self.d / "pilot").mkdir()
        (self.d / "pilot" / "drought-2026-27.jsonl").write_text('{"level": 0}\n')
        for i in range(32):
            self.run_daily(self.NOW + timedelta(days=i))
        days = sorted(p.name for p in (self.d / "backup").iterdir())
        self.assertEqual(len(days), 30)
        self.assertEqual((self.d / "backup" / days[-1] / "pilot" / "drought-2026-27.jsonl").read_text(), '{"level": 0}\n')

    def test_backup_failure_is_reported_but_does_not_fail_the_run(self):
        (self.d / "forecast_log.json").write_text("{}")
        (self.d / "backup").write_text("ملف لا مجلد")
        r, _ = self.run_daily(self.NOW)
        self.assertTrue(r["ok"])
        self.assertIn("النسخ الاحتياطي فشل", daily.describe(r))

    def test_second_copy_goes_to_the_mirror_when_set(self):
        (self.d / "forecast_log.json").write_text('{"x": 1}')
        with mock.patch.dict("os.environ", {"AGEWS_BACKUP_MIRROR": str(self.d / "mirror")}):
            r, _ = self.run_daily(self.NOW)
        self.assertEqual((self.d / "mirror" / "2027-01-01" / "forecast_log.json").read_text(), '{"x": 1}')
        self.assertEqual(r["backup_mirror"], str(self.d / "mirror" / "2027-01-01"))

    def test_no_mirror_by_default(self):
        (self.d / "forecast_log.json").write_text("{}")
        with mock.patch.dict("os.environ", {}, clear=True):
            r, _ = self.run_daily(self.NOW)
        self.assertNotIn("backup_mirror", r)

    def test_mirror_failure_is_reported_but_does_not_fail_the_run(self):
        (self.d / "forecast_log.json").write_text("{}")
        (self.d / "mirror").write_text("ملف لا مجلد")
        with mock.patch.dict("os.environ", {"AGEWS_BACKUP_MIRROR": str(self.d / "mirror")}):
            r, _ = self.run_daily(self.NOW)
        self.assertTrue(r["ok"])
        self.assertIn("النسخة الثانية فشل", daily.describe(r))

    def run_daily(self, when, ok=True, fail=()):
        seen = []

        def runner(name, log):
            seen.append(name)
            return ok and name not in fail
        return daily.daily(when, self.d, runner, self.d / "site"), seen

    def test_imports_weekly_and_their_failure_does_not_stop_the_dashboard(self):
        r, seen = self.run_daily(self.NOW, fail=("import_asis.py",))
        self.assertEqual(seen, ["import_asis.py", "import_wapor.py", "import_chirps.py", "run.py"])
        self.assertTrue(r["ok"])
        _, seen = self.run_daily(self.NOW + timedelta(days=1))
        self.assertEqual(seen, ["import_asis.py", "run.py"])          # الفاشل يُعاد غداً، والناجح بعد أسبوع
        _, seen = self.run_daily(self.NOW + timedelta(days=7))
        self.assertEqual(seen, ["import_wapor.py", "import_chirps.py", "run.py"])

    def test_imerg_runs_only_when_a_token_is_saved(self):
        seen = []
        daily.daily(self.NOW, self.d, lambda n, log: seen.append(n) or True, self.d / "site", imerg=True)
        self.assertEqual(seen, ["import_asis.py", "import_wapor.py", "import_chirps.py", "import_imerg.py", "run.py"])
        with mock.patch.object(daily.imerg, "token", return_value=None):
            self.assertFalse(daily.imerg_ready())
        with mock.patch.object(daily.imerg, "token", side_effect=daily.imerg.ImergError("chmod 600")):
            self.assertTrue(daily.imerg_ready())                      # صلاحية خاطئة تظهر في السجل ولا تسكت

    def test_failures_are_counted_and_last_success_is_kept(self):
        self.run_daily(self.NOW)
        self.run_daily(self.NOW + timedelta(days=1), ok=False)
        r, _ = self.run_daily(self.NOW + timedelta(days=2), ok=False)
        self.assertEqual((r["ok"], r["failures"], r["last_ok"]), (False, 2, self.NOW.isoformat()))
        self.assertIn("إخفاقات متتالية: 2", daily.describe(r, self.NOW + timedelta(days=2)))

    def test_success_from_cache_is_reported_as_such(self):
        (self.d / "site").mkdir()
        st = {"fc16": {"mode": "cache_fallback"}, "dust": {"mode": "live"}}
        (self.d / "site" / "data.json").write_text(json.dumps({"data": {"results": [{"data_status": st}]}}))
        r, _ = self.run_daily(self.NOW)
        self.assertEqual(r["fallbacks"], [1, 2])
        self.assertIn("تحذير: 1 من 2", daily.describe(r))

    def test_second_run_is_refused_while_one_is_active(self):
        inner = []
        daily.daily(self.NOW, self.d, lambda n, log: inner.append(daily.daily(self.NOW, self.d, None)) or True, self.d)
        self.assertEqual(set(inner), {None})

    def test_schedule_is_valid_and_only_printed(self):
        p = plistlib.loads(daily.schedule()[0].encode())
        self.assertTrue(p["ProgramArguments"][1].endswith("daily.py"))
        src = (daily.ROOT / "daily.py").read_text("utf-8")
        self.assertNotIn("launchctl", src)


class RiverGapTest(Tmp):
    GOV = {"id": "g", "name": "ج", "river_point": [33, 44]}

    def run_after(self, days):
        first, today, calls = date(2027, 1, 1), date(2027, 1, 1) + timedelta(days=days), []
        span = lambda a, b: [(a + timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]  # noqa: E731

        def get(url, q, **k):
            calls.append(q)
            a, b = ((date.fromisoformat(q["start_date"]), date.fromisoformat(q["end_date"])) if "start_date" in q
                    else (today - timedelta(days=q["past_days"]), today + timedelta(days=29)))
            t = span(a, b)
            return {"daily": {"time": t, "river_discharge": [1.0] * len(t)}}     # 1 = محاكاة لاحقة
        with mock.patch.object(S, "CACHE", self.d), mock.patch.object(C, "CACHE", self.d), \
                mock.patch.object(S, "_get", get), mock.patch.object(S, "snap_to_river", lambda g: (33, 44)):
            t = span(date(2026, 11, 1), first + timedelta(days=29))
            old = {"time": t, "river_discharge": [1.0 if x < first.isoformat() else 999.0 for x in t]}   # 999 = توقع قديم
            S._save("river_g", old)
            C.write_meta("river_g", old, now=datetime(2027, 1, 1, 6).astimezone(), root=self.d)
            return S.river_daily(self.GOV, "1991-01-01", today), calls, today

    def test_long_outage_replaces_old_forecasts_and_fills_the_gap(self):
        for days, n_calls in ((1, 1), (27, 1), (40, 2), (100, 2)):
            r, calls, today = self.run_after(days)
            past = [(t, v) for t, v in zip(r["time"], r["river_discharge"]) if t < today.isoformat()]
            self.assertEqual(len(calls), n_calls, days)
            self.assertNotIn(999.0, [v for _, v in past], days)           # لا توقع قديم محفوظ كتاريخ
            t0 = date.fromisoformat(past[0][0])
            self.assertEqual([t for t, _ in past], [(t0 + timedelta(days=i)).isoformat() for i in range(len(past))], days)


if __name__ == "__main__":
    unittest.main()
