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
        for n, y in enumerate(range(1991, 2021)):  # قمم سنوية متفاوتة حتى تُلاءَم GEV
            q[t.index(f"{y}-05-01")] = 110.0 + 5 * (n % 7)
        i = t.index("2010-03-01")
        q[i] = 170.0                              # أكبر ذروة في السجل
        levels, starts = PF.flood_hindcast({"time": t, "river_discharge": q}, CFG["hazards"]["flood"], LABELS,
                                           [1991, 2020], today=date(2030, 1, 1))
        s = PF._years_summary(levels, starts)
        self.assertEqual(s["by_year"]["2010"], 3)
        # النافذة تلتقط الذروة قبل وقوعها بثلاثين يوماً (المهلة)
        first = next(st for st, lv in zip(starts, levels) if lv == 3)
        self.assertEqual(first, (date(2010, 3, 1) - timedelta(days=PF.FLOOD_WINDOW - 1)).isoformat())

    def test_complete_years_drops_partial_edges(self):
        self.assertEqual(PF._complete_years(["1991-03-01", "2000-12-31"]), (1992, 2000))
        self.assertEqual(PF._complete_years(["1991-01-01", "2026-12-05"]), (1991, 2025))


class FrostThiTest(unittest.TestCase):
    def test_frost_spring_by_zone_and_out_of_season(self):
        from agews import indicators as I
        from agews.triggers import evaluate
        H = CFG["hazards"]["frost"]
        act = H["active_months"]
        fc = {"time": ["2027-03-30", "2027-03-31", "2027-04-01"], "temperature_2m_min": [2.0, -1.5, -0.5]}
        central = I.frost_indicators(fc, act, None, I.frost_sensitive_months(H, "central"))
        self.assertEqual((central["tmin_fc_min"], central["frost_days_fc"], central["tmin_fc_min_spring"]), (-1.5, 2, -1.5))
        ev = evaluate(H, central, LABELS)
        self.assertEqual(ev["level"], 0)                                    # شرط الإزهار استكشافي: يُعرض ولا يرفع المستوى
        self.assertTrue(any(c.get("exploratory_met") for e in ev["evidence"] for c in e["conditions"]))
        north = I.frost_indicators(fc, act, None, I.frost_sensitive_months(H, "north_rainfed"))
        self.assertEqual(north["tmin_fc_min_spring"], -0.5)                 # آذار ليس حساساً في الشمال
        self.assertIsNone(I.frost_indicators({"time": ["2027-07-01"], "temperature_2m_min": [25.0]}, act))
        self.assertEqual(I.frost_indicators({"time": ["2027-01-01"]}, act), {})      # لا متغير = لا بيانات

    def test_winter_cold_uses_local_return_period(self):
        from agews import indicators as I
        from agews.triggers import evaluate
        import random
        rng = random.Random(3)
        t = days("1990-11-01", 365 * 31)
        cold = {"time": t, "temperature_2m_min": [-4 + 3 * rng.gauss(0, 1) for _ in t]}   # منطقة باردة
        mild = {"time": t, "temperature_2m_min": [6 + 2 * rng.gauss(0, 1) for _ in t]}    # منطقة معتدلة
        cc, cm = I.tmin_climatology(cold, [1991, 2020]), I.tmin_climatology(mild, [1991, 2020])
        fc = {"time": ["2027-01-10"], "temperature_2m_min": [-3.0]}
        H = CFG["hazards"]["frost"]
        sm = I.frost_sensitive_months(H, "central")
        f_cold = I.frost_indicators(fc, H["active_months"], cc, sm)
        f_mild = I.frost_indicators(fc, H["active_months"], cm, sm)
        self.assertLess(f_cold["winter_cold_rp"], 2)                       # −3 معتاد في المنطقة الباردة
        self.assertGreaterEqual(f_mild["winter_cold_rp"], 10)              # ونادر في المعتدلة
        self.assertEqual(evaluate(H, f_cold, LABELS)["level"], 0)
        self.assertEqual(evaluate(H, f_mild, LABELS)["level"], 3)
        warm = I.frost_indicators({"time": ["2027-01-10"], "temperature_2m_min": [1.0]}, H["active_months"], cm, sm)
        self.assertEqual(warm["winter_cold_rp"], 0.0)                      # بلا صقيع لا إنذار شتوي

    def test_thi_formula_and_levels(self):
        from agews import indicators as I
        from agews.triggers import evaluate
        self.assertAlmostEqual(I.thi(30, 50), 78.3, places=1)              # جداول THI: 30°م و50% ≈ 78
        fc = {"time": [f"2027-07-0{i}" for i in range(1, 5)], "temperature_2m_max": [44, 45, 46, 46],
              "relative_humidity_2m_min": [30, 30, 30, 30]}
        ti = I.thi_indicators(fc)                                          # بلا مناخ: الحدود الفسيولوجية وحدها
        self.assertGreaterEqual(ti["thi_run_l2"], 3)
        self.assertFalse(ti["thi_relative"])
        self.assertGreaterEqual(evaluate(CFG["hazards"]["livestock_heat"], ti, LABELS)["level"], 2)
        # منطقة يكون فيها هذا الإجهاد معتاداً (مئيناتها أعلى): لا إنذار
        hot = {"07": {1: 93.0, 2: 95.0, 3: 98.0}}
        th = I.thi_indicators(fc, hot)
        self.assertTrue(th["thi_relative"])
        self.assertEqual((th["thi_run_l1"], th["thi_run_l2"], th["thi_days_l3"]), (0, 0, 0))
        self.assertEqual(evaluate(CFG["hazards"]["livestock_heat"], th, LABELS)["level"], 0)
        self.assertEqual(I.thi_indicators({"time": ["2027-07-01"], "temperature_2m_max": [40]}), {})

    def test_frost_hindcast_counts_spring_frost(self):
        import random
        rng = random.Random(5)
        t = days("1991-01-01", 365 * 25)
        tmin = [8 + 2 * rng.gauss(0, 1) for _ in t]
        i = t.index("2000-03-20")
        tmin[i] = -4.0                                   # صقيع شديد عند الإزهار في الوسط
        lv, st = PF.frost_hindcast({"time": t, "temperature_2m_min": tmin}, CFG["hazards"]["frost"], LABELS,
                                   today=date(2030, 1, 1), zone="central")
        s = PF._years_summary(lv, st, PF._complete_years(st))
        self.assertEqual(s["by_year"]["2000"], 3)
        self.assertEqual(s["freq"]["3"], 1)


class ThiHindcastTest(unittest.TestCase):
    def test_thi_hindcast_and_era5land_humidity(self):
        t = days("1991-01-01", 365 * 22)
        tmax = [25.0] * len(t)
        rh = [30.0] * len(t)
        i = t.index("2005-07-10")
        for k in range(i, i + 4):
            tmax[k] = 46.0                                # THI ≈ 91: إجهاد شديد في صيف واحد
        lv, st = PF.thi_hindcast({"time": t, "temperature_2m_max": tmax, "relative_humidity_2m_min": rh},
                                 CFG["hazards"]["livestock_heat"], LABELS, today=date(2030, 1, 1))
        s = PF._years_summary(lv, st, PF._complete_years(st))
        self.assertEqual(s["by_year"]["2005"], 3)
        self.assertEqual(s["freq"]["1"], 1)
        self.assertEqual(PF.thi_hindcast({"time": t, "temperature_2m_max": tmax}, CFG["hazards"]["livestock_heat"], LABELS), ([], []))
        from agews import era5land as EL
        hours = {"2020-07-01": {"t2m": [313.15] * 24, "d2m": [283.15] * 24}}
        out = EL.daily(hours, 33.0)
        self.assertAlmostEqual(out["relative_humidity_2m_min"][0], 16.5, delta=0.5)   # 40°م ونقطة ندى 10°م


class DustTest(unittest.TestCase):
    def test_dust_relative_thresholds_with_absolute_fallback(self):
        from agews import indicators as I
        from agews.triggers import evaluate
        H = CFG["hazards"]["dust"]
        t = days("2022-08-04", 365 * 4)
        hist = {"time": t, "dust": [100.0 + (i % 100) for i in range(len(t))]}           # 100–199
        clim = I.dust_climatology(hist)
        self.assertAlmostEqual(clim["p90"], 190, delta=2)
        hi = I.dust_indicators({"dust": [400.0]}, clim)                                  # > 1.4×p90 وأكثر
        self.assertGreaterEqual(evaluate(H, hi, LABELS)["level"], 2)
        lo = I.dust_indicators({"dust": [200.0]}, clim)                                  # فوق p90 بقليل: معتاد
        self.assertEqual(evaluate(H, lo, LABELS)["level"], 0)
        none = I.dust_indicators({"dust": [900.0]}, None)                               # بلا أرشيف: البديل المطلق
        self.assertIsNone(none["dust_ratio_p90"])
        self.assertEqual(evaluate(H, none, LABELS)["level"], 2)
        old = {"time": days("2018-01-01", 365 * 4), "dust": [5.0] * 1460}
        self.assertIsNone(I.dust_climatology(old))                                       # قبل CAMS Global لا يُحتسب

    def test_dust_hindcast_counts_storm(self):
        t = days("2022-08-04", 365 * 4)
        v = [100.0 + (i % 100) for i in range(len(t))]
        i = t.index("2024-05-10")
        v[i] = 2000.0
        lv, st = PF.dust_hindcast({"time": t, "dust": v}, CFG["hazards"]["dust"], LABELS, today=date(2030, 1, 1))
        s = PF._years_summary(lv, st)
        self.assertEqual(s["by_year"]["2024"], 3)
        self.assertEqual(s["freq"]["3"], 1)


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
