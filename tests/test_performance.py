"""اختبارات أداء المنظومة: الاختبار الرجعي للحر والفيضان، والتحقق الموسمي، وتغذية البيانات."""
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import performance as PF  # noqa: E402

CFG = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
LABELS = CFG["indicators"]


def days(start, n):
    d0 = date.fromisoformat(start)
    return [(d0 + timedelta(days=i)).isoformat() for i in range(n)]


class HindcastTest(unittest.TestCase):
    def test_heat_hindcast_flags_only_the_hot_spell_year(self):
        t = days("1991-01-01", 365 * 30)
        tmax = [30.0 + (i % 7) * 0.1 for i in range(len(t))]
        hot = t.index("2005-07-10")
        for i in range(hot, hot + 6):            # موجة حر استثنائية في سنة واحدة
            tmax[i] = 50.0
        daily = {"time": t, "temperature_2m_max": tmax}
        levels, starts = PF.heat_hindcast(daily, CFG["hazards"]["heat"], LABELS, [1991, 2020], today=date(2030, 1, 1))
        s = PF._years_summary(levels, starts, PF._complete_years(starts))
        self.assertEqual(s["by_year"]["2005"], 3)
        self.assertEqual(sum(1 for v in s["by_year"].values() if v >= 1), 1)
        self.assertEqual(s["return_period"]["3"], round(s["years"] / 1, 1))

    def test_flood_hindcast_uses_future_peak(self):
        t = days("1991-01-01", 365 * 30)
        q = [100.0] * len(t)
        i = t.index("2010-03-01")
        q[i] = 1000.0                             # ذروة واحدة كبيرة
        levels, starts = PF.flood_hindcast({"time": t, "river_discharge": q}, CFG["hazards"]["flood"], LABELS,
                                           [1991, 2020], today=date(2030, 1, 1))
        s = PF._years_summary(levels, starts)
        self.assertEqual(s["by_year"]["2010"], 3)
        # النافذة تلتقط الذروة قبل وقوعها بثلاثين يوماً (المهلة)
        first = next(st for st, lv in zip(starts, levels) if lv >= 1)
        self.assertEqual(first, (date(2010, 3, 1) - timedelta(days=PF.FLOOD_WINDOW - 1)).isoformat())

    def test_complete_years_drops_partial_edges(self):
        self.assertEqual(PF._complete_years(["1991-03-01", "2000-12-31"]), (1992, 2000))
        self.assertEqual(PF._complete_years(["1991-01-01", "2026-12-05"]), (1991, 2025))


class GevTest(unittest.TestCase):
    def test_gev_recovers_gumbel_return_level(self):
        import math
        import random
        from agews import indicators as I
        rng = random.Random(7)
        mu, beta = 1000.0, 200.0
        sample = [mu - beta * math.log(-math.log(rng.random())) for _ in range(5000)]
        true_q5 = mu - beta * math.log(-math.log(0.8))
        est = I.gev_quantile(I.gev_fit(sample), 5)
        self.assertLess(abs(est - true_q5) / true_q5, 0.02)

    def test_return_level_interval_brackets_estimate_and_needs_20_years(self):
        from agews import indicators as I
        ann = [100 + 7 * i + (i % 5) * 11 for i in range(30)]
        rl = I.return_level(ann, 5)
        self.assertLessEqual(rl["lo"], rl["value"])
        self.assertLessEqual(rl["value"], rl["hi"])
        self.assertEqual(rl["n_years"], 30)
        self.assertIsNone(I.return_level(ann[:15], 5))
        self.assertEqual(I.return_level(ann, 5)["value"], rl["value"])      # حتمي (بذرة ثابتة)


class SeasonalTest(unittest.TestCase):
    def test_archive_then_verify_categories(self):
        monthly = {}
        for y in range(1991, 2027):
            for m in range(1, 13):
                monthly[f"{y}-{m:02d}"] = {"p": 10.0, "complete": True}
        monthly["2026-12"]["p"] = 2.0                 # موسم جاف
        monthly["2027-01"] = {"p": 2.0, "complete": True}
        monthly["2027-02"] = {"p": 2.0, "complete": True}
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d)
            (cache / "seas_basra.json").write_text(json.dumps({
                "time": ["2026-12-01", "2027-01-01", "2027-02-01"],
                "precipitation_mean": [5.0, 5.0, 5.0], "precipitation_anomaly": [-5.0, -5.0, -5.0]}), "utf-8")
            data = {"generated": "2026-12-12T00:00", "results": [{"id": "basra", "name": "البصرة"}]}
            arch = PF.seasonal_archive_update(data, cache, cache)
            self.assertEqual(arch["basra"]["2026-12"]["pct_normal"], 50)
            arch = PF.seasonal_archive_update(data, cache, cache)       # لا تكرار لنفس شهر الإصدار
            self.assertEqual(len(arch["basra"]), 1)
        v = PF.seasonal_verify(arch, {"basra": monthly}, [1991, 2020])
        self.assertEqual(v["n"], 1)
        self.assertEqual(v["verified"][0]["obs_cat"], "below")
        self.assertTrue(v["verified"][0]["hit"])
        self.assertEqual(v["hit_rate"], 100.0)

    def test_verify_waits_for_incomplete_months(self):
        arch = {"basra": {"2026-12": {"pct_normal": 90, "months": ["2026-12", "2027-01", "2027-02"]}}}
        monthly = {f"{y}-{m:02d}": {"p": 10.0, "complete": True} for y in range(1991, 2027) for m in range(1, 13)}
        v = PF.seasonal_verify(arch, {"basra": monthly}, [1991, 2020])
        self.assertEqual((v["n"], v["pending"]), (0, 1))


class FeedsTest(unittest.TestCase):
    def test_lag_days_per_source(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d)
            (c / "archive_era5_basra.json").write_text(json.dumps({"time": ["2026-12-01", "2026-12-05"]}), "utf-8")
            (c / "fc16_basra.json").write_text(json.dumps({"time": ["2026-12-12"]}), "utf-8")
            data = {"results": [{"id": "basra", "name": "البصرة"}], "connectors": []}
            f = PF.data_feeds(data, c, today=date(2026, 12, 12))
        era5 = next(r for r in f["rows"] if r["source"].startswith("ERA5"))
        self.assertEqual(era5["lag_days"], 7)
        self.assertEqual(f["worst_lag_days"]["ERA5 (رصد)"], 7)
        self.assertTrue(any(r["state"] == "missing" for r in f["rows"]))


class CalibratedConfigTest(unittest.TestCase):
    def test_heat_level3_is_relative_and_calibration_recorded(self):
        h = CFG["hazards"]["heat"]
        inds = {c["ind"] for b in h["levels"] for c in b.get("all", []) + b.get("any", [])}
        self.assertIn("heat_run_p99", inds)
        self.assertIn("heat_run_p99", LABELS)
        for hz in ("heat", "flood"):
            self.assertIn("targets_return_period_years", CFG["hazards"][hz]["calibration"])


if __name__ == "__main__":
    unittest.main()
