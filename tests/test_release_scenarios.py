"""السيناريوهات المطلوبة قبل الإصدار. الأرقام تتبع قائمة المراجعة (القسم 16).

مغطاة في ملفات أخرى: 1 و3 و4 (test_scenarios)، و2 (test_data_pipeline)، و11 (test_source_registry)، و7 و8 (test_agri_scope)،
و13 (test_wapor: بلاطة ناقصة)، و15 (test_scenarios: توقع لم يتحقق).
"""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from tests.test_scenarios import CFG, GCFG, GOV, NOW, TODAY, Scenario, archive, forecast

from agews import alerts as AL
from agews import csvsafe, manual, pipeline, verification as VF
from agews import cog, cropmask, wapor
from agews import indicators as I
from agews import sources as S

ROOT = Path(__file__).resolve().parent.parent
REG = json.loads((ROOT / "config/indicator_registry.json").read_text("utf-8"))["indicators"]
APPROVED = {"authority": "x", "date": "2027-01-01", "reference": "x"}
PEOPLE = {("x", "enter"), ("ok", "approve")}
HDR = "date,governorate_id,indicator,value,source,reporter,note,approved_by\n"


def load_csv(text, today=TODAY):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "observations.csv"
        p.write_text(HDR + text, "utf-8")
        return manual.load([p], {"kirkuk"}, set(CFG["indicators"]), CFG["manual_validity_days"], today=today, reporters=PEOPLE)


class PipelineScenarios(Scenario):
    test_all_sources_down = test_rare_frost_produces_full_alert_and_valid_cap = test_expired_forecast_is_not_used = None
    test_forecast_that_did_not_materialise = test_stale_archive_is_flagged = test_human_health_never_alerts = None

    # 5) بيانات ناقصة: شتاء بلا مناخ مرجعي للصغرى، فكل شروط الصقيع بلا قيمة
    def test_05_hazard_with_no_computable_condition_is_not_normal(self):
        a = archive(TODAY - timedelta(days=5))
        a["temperature_2m_min"] = [None] * len(a["time"])
        self.put("archive_era5land", a)
        self.put("fc16", forecast(TODAY, [-18.0]))
        _, r = self.run_once()
        self.assertIsNone(r["hazards"]["frost"]["level"])
        self.assertTrue(r["hazards"]["frost"]["no_data"])
        self.assertIn("frost", r["coverage"]["missing"])
        self.assertEqual(r["coverage"]["status"], "partial")

    # 9) نقطة خارج العراق أو خارج محافظتها لا تدخل عينات الأراضي الزراعية
    def test_09_cropland_points_stay_inside_their_governorate(self):
        bounds, pts = cropmask.load_boundaries(), cropmask.load()
        self.assertFalse(any(cropmask.contains(b, 51.4, 35.7) for b in bounds.values()))  # طهران
        for gid, p in pts.items():
            others = [b for k, b in bounds.items() if k != gid]
            self.assertFalse(any(cropmask.contains(b, *xy) for xy in p[:10] for b in others), gid)

    # 12) فشل تحميل Raster: لا قيمة مصطنعة، وبقية المخاطر تستمر
    def test_12_raster_failure_yields_no_value(self):
        def broken(url):
            raise cog.COGError("تالف")
        with self.assertRaises(cog.COGError):
            wapor.read_raster({"url": "https://x.test", "scale": 1, "offset": 0}, [[44, 33]], ["a"], retries=1, opener=broken)
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        _, r = self.run_once()
        self.assertNotIn("wapor", r["hazards"]["drought"])
        self.assertIsNotNone(r["hazards"]["drought"]["level"])

    # 16) الإنذار لا يعيش أطول من التوقع الذي بُني عليه
    def test_16_alert_expires_with_its_forecast(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", forecast(TODAY, [-18.0, -16.0], n=6))
        data, _ = self.run_once()
        a = next(x for x in data["alerts"] if x["hazard_id"] == "frost")
        self.assertEqual(a["valid_until"][:10], (TODAY + timedelta(days=5)).isoformat())

    # 17) خطر حيواني من بلاغ: إنذار وصلاحية من تاريخ البلاغ، و18) غياب بلاغ الآفات ليس "عادي"
    def test_17_18_animal_report_and_missing_pest_report(self):
        rep_day = TODAY - timedelta(days=3)
        man, issues, _ = load_csv(f"{rep_day},kirkuk,animal_disease_level,2,البيطرة,x,,ok\n")
        self.assertEqual(issues, [])
        r = pipeline.run_governorate(GOV, CFG, man, offline=True, today=TODAY)
        h = r["hazards"]["animal_disease"]
        self.assertEqual(h["level"], 2)
        days = CFG["manual_validity_days"]["animal_disease_level"]
        self.assertEqual(h["report_until"], (rep_day + timedelta(days=days)).isoformat())
        self.assertEqual(AL.valid_until("animal_disease", CFG["hazards"]["animal_disease"], NOW, {}, h)[:10], h["report_until"])
        self.assertIsNone(r["hazards"]["pests"]["level"])
        self.assertIn("pests", r["coverage"]["missing_manual"])

    # 20) المحافظات الثماني عشرة كلها، بلا بيانات: لا استثناء ولا "عادي"
    def test_20_all_governorates_run(self):
        with mock.patch("builtins.print"):
            out = pipeline.run(CFG, GCFG["governorates"], {}, offline=True, only_pilots=False, today=TODAY)
        self.assertEqual(len(out["results"]), 18)
        self.assertTrue(all(x["overall"] is None for x in out["results"]))


class EvidenceScenarios(unittest.TestCase):
    @staticmethod
    def haz(inds, **kw):
        return {"level": 1, "evidence": [{"level": 1, "met": True, "conditions": [{"ind": i, "met": True} for i in inds]}], **kw}

    # 6) مصدران متضاربان: CHIRPS لا يؤكد العجز فتنخفض الثقة، ولا يتغير المستوى
    def test_06_conflicting_sources_lower_confidence(self):
        agree, _ = AL.confidence(self.haz(["spi3"]), REG)
        clash, why = AL.confidence(self.haz(["spi3"], chirps={"month": "2026-09", "spi3": 0.6}), REG)
        self.assertEqual((agree, clash), ("متوسطة", "منخفضة"))
        self.assertTrue(any("لا يؤكد" in w for w in why))

    def test_indicators_of_one_variable_are_not_independent(self):
        reg = {k: {**v, "validation_status": "operational_candidate"} for k, v in REG.items()}
        for pair in (["heat_run_p95", "tmax_fc_max"], ["spi3", "spei3"], ["vhi", "asi"], ["spi1", "spi6"]):
            self.assertNotEqual(AL.confidence(self.haz(pair), reg, APPROVED)[0], "عالية", pair)
        self.assertEqual(AL.confidence(self.haz(["spi3", "q30_pct"]), reg, APPROVED)[0], "عالية")

    # 10) وحدة غير متوافقة، وقيم غير محدودة
    def test_10_wrong_units_and_nan_are_rejected_with_reason(self):
        d = TODAY.isoformat()
        man, issues, _ = load_csv(f"{d},kirkuk,ec_dsm,3200,x,x,\n{d},kirkuk,vhi,42,x,x,\n{d},kirkuk,pest_level,nan,x,x,\n"
                                  f"{d},kirkuk,animal_disease_level,9,x,x,\n{d},kirkuk,sm_pct,inf,x,x,\n")
        self.assertEqual(man, {})
        self.assertEqual(len(issues), 5)
        self.assertTrue(any("µS/cm" in i for i in issues))

    def test_oversized_file_is_refused(self):
        with mock.patch.object(manual, "MAX_BYTES", 10):
            man, issues, n = load_csv(f"{TODAY},kirkuk,ec_dsm,3,x,x,\n")
        self.assertEqual((man, n), ({}, 0))
        self.assertIn("أكبر", issues[0])

    # 14) GEV غير مستقرة: لا نسبة لفترة العودة، فلا مستوى ثالث منها
    def test_14_unstable_gev_does_not_support_a_level(self):
        t0, n = date(1991, 1, 1), 365 * 30 + 8
        t = [(t0 + timedelta(days=i)).isoformat() for i in range(n + 30)]
        q = [100.0] * len(t)
        for k, y in enumerate(range(1991, 2021)):
            q[t.index(f"{y}-05-01")] = 110.0 + 5 * (k % 7)
        q[t.index("2010-05-01")] = 5000.0                           # قيمة شاذة واحدة تفسد الملاءمة
        today = date.fromisoformat(t[n])
        q[n + 3] = 900.0
        fi = I.flood_indicators({"time": t, "river_discharge": q}, [1991, 2020], today)
        self.assertFalse(fi["_q"]["rp5_stable"])
        self.assertIsNone(fi["flood_ratio_rp5"])
        from agews.triggers import evaluate
        self.assertEqual(evaluate(CFG["hazards"]["flood"], fi, CFG["indicators"])["level"], 2)

    def test_incomplete_years_are_not_annual_peaks(self):
        t0 = date(1991, 1, 1)
        t = [(t0 + timedelta(days=i)).isoformat() for i in range(365 * 30 + 8)]
        q = [None if x < "1997-07-01" else 100.0 + int(x[8:]) for x in t]
        self.assertEqual(I.flood_thresholds({"time": t, "river_discharge": q}, [1991, 2020])["n_years"], 23)

    # مؤشر سياقي لا يظهر في أي شرط يرفع المستوى
    def test_context_indicators_never_raise_a_level(self):
        for hz, h in CFG["hazards"].items():
            for b in [] if h.get("context_only") else h.get("levels", []):
                for c in [c for c in b.get("any") or b.get("all") or [] if c.get("validation") != "exploratory"]:
                    self.assertNotEqual(REG[c["ind"]]["alert_suitability"], "context_only", f"{hz}/{c['ind']}")

    def test_registry_thresholds_match_configuration(self):
        """نص العتبات في سجل المؤشرات يذكر كل قيمة في الإعداد، فلا يتباعدان بعد معايرة جديدة."""
        for hz, h in CFG["hazards"].items():
            for b in h.get("levels", []):
                for c in b.get("any") or b.get("all") or []:
                    self.assertIn(f"{abs(c['value']):g}", REG[c["ind"]]["threshold_method_ar"], f"{hz}/{c['ind']}")

    def test_suspected_report_is_capped_and_confidence_follows_status(self):
        d, out = TODAY.isoformat(), {}
        for st in ("suspected", "reported", "confirmed", ""):
            with tempfile.TemporaryDirectory() as t:
                p = Path(t) / "o.csv"
                p.write_text(HDR.strip() + f",report_status\n{d},kirkuk,pest_level,3,x,x,,ok,{st}\n", "utf-8")
                man, issues, _ = manual.load([p], {"kirkuk"}, set(CFG["indicators"]), {}, today=TODAY, reporters=PEOPLE)
            self.assertEqual(issues, [])
            with tempfile.TemporaryDirectory() as t, mock.patch.object(S, "CACHE", Path(t)):
                h = pipeline.run_governorate(GOV, CFG, man, offline=True, today=TODAY)["hazards"]["pests"]
            out[st] = (h["level"], AL.confidence(h, REG)[0])
        self.assertEqual(out["suspected"][0], 1)
        self.assertEqual({out[k][0] for k in ("reported", "confirmed", "")}, {3})
        self.assertEqual(out["confirmed"][1], "متوسطة")
        self.assertEqual({out[k][1] for k in ("suspected", "reported", "")}, {"منخفضة"})

    def test_reports_from_one_district_do_not_erase_another(self):
        day = lambda n: (TODAY - timedelta(days=n)).isoformat()  # noqa: E731

        def worst(*rows):
            with tempfile.TemporaryDirectory() as t:
                p = Path(t) / "o.csv"
                p.write_text(HDR.strip() + ",report_status,subject,district\n" + "\n".join(rows), "utf-8")
                man, issues, _ = manual.load([p], {"kirkuk"}, set(CFG["indicators"]), CFG["manual_validity_days"], today=TODAY, reporters=PEOPLE)
            self.assertFalse([i for i in issues if "منتهية الصلاحية" not in i])
            r = man["kirkuk", "animal_disease_level"]
            return r["value"], r["report_status"]
        row = lambda n, v, st, subj, dist: f"{day(n)},kirkuk,animal_disease_level,{v},x,x,,ok,{st},{subj},{dist}"  # noqa: E731
        sick = row(9, 2, "confirmed", "FMD", "Hawija")
        self.assertEqual(worst(sick, row(2, 0, "reported", "FMD", "Daquq")), (2, "confirmed"))       # قضاء آخر سليم
        self.assertEqual(worst(sick, row(2, 3, "suspected", "FMD", "Daquq")), (2, "confirmed"))      # اشتباه أعلى لا يحجب المؤكد
        self.assertEqual(worst(sick, row(2, 0, "reported", "PPR", "Hawija")), (2, "confirmed"))      # مرض آخر
        self.assertEqual(worst(sick, row(2, 0, "confirmed", "fmd ", " Hawija")), (0, "confirmed"))   # إغلاق البلاغ نفسه
        self.assertEqual(worst(row(40, 3, "confirmed", "FMD", "Hawija"), row(2, 1, "reported", "FMD", "Daquq")), (1, "reported"))

    def test_csv_formula_injection_is_neutralised(self):
        self.assertEqual(csvsafe.row({"a": "=HYPERLINK(1)", "b": "-3.5", "c": "@x", "d": -2, "e": "عادي"}),
                         {"a": "'=HYPERLINK(1)", "b": "-3.5", "c": "'@x", "d": -2, "e": "عادي"})


class ForecastSkillTest(unittest.TestCase):
    def test_independent_drought_list_uses_only_its_window(self):
        from agews import performance as PF
        study = {"citation": "x", "url": "https://x.test", "window": [2001, 2003], "driest_years": [2001, 2003]}
        res = [{"hazards": {"drought": {"backtest": {"by_year": {"1999-00": 3, "2000-01": 2, "2001-02": 2, "2002-03": 0}}}}}]
        r = PF.independent_check(res, study)
        self.assertEqual([r["by_gov"][k] for k in ("tp", "fp", "fn", "tn")], [1, 1, 1, 0])  # 1999-00 خارج النافذة
        self.assertEqual(r["national"]["csi"], 0.33)

    def test_contingency_definitions(self):
        c = VF.contingency([(True, True)] * 6 + [(False, True)] * 2 + [(True, False)] * 4 + [(False, False)] * 8)
        self.assertEqual((c["pod"], c["far"], c["csi"], c["frequency_bias"]), (0.75, 0.4, 0.5, 1.25))
        self.assertIsNone(VF.contingency([(False, False)])["pod"])

    def test_river_points_lie_on_the_main_stem(self):
        """نقطة على قناة جانبية: متوسط أقل من 70% من جارتها أعلى المجرى، أو ارتباط ضعيف."""
        a = json.loads((ROOT / "config/river_assessment.json").read_text("utf-8"))
        pts = {g["id"]: g["river_point"] for g in GCFG["governorates"] if g.get("river_point")}
        self.assertEqual({g: p["point"] for g, p in a["points"].items()}, pts)      # التقييم للنقاط المستخدمة فعلاً
        for k in a["links"]:
            self.assertGreaterEqual(k["mean_ratio"], 0.7, k)
            self.assertGreaterEqual(k["r"], 0.8, k)

    def test_spatial_hits_count_places_not_days(self):
        r = {"a": [("d1", 2, 2), ("d2", 2, 2)], "b": [("d1", 0, 2), ("d2", 2, 2)], "c": [("d1", 2, 0), ("d2", 2, 0)]}
        s = VF.spatial_hits(r, 2, min_govs=2)
        self.assertEqual((s["days"], s["pod"], s["overlap"], s["days_fully_missed"]), (2, 0.75, 0.5, 0))
        self.assertIsNone(VF.spatial_hits(r, 3, min_govs=2)["pod"])

    def test_lead_time_is_aligned_to_issue_day(self):
        """previous_day k عند يوم التحقق d صدر في d−k: نافذة الإصدار t تجمع t+1..t+7 من آفاق 1..7."""
        t0 = date(2025, 7, 1)
        days = [(t0 + timedelta(days=i)).isoformat() for i in range(20)]
        clim = {f"{m:02d}": {"p90": 40, "p95": 42, "p99": 44} for m in range(1, 13)}
        obs = {d: 30.0 for d in days}
        fc = {k: {d: (30.0, 20.0) for d in days} for k in VF.LEADS}
        for k in (1, 2, 3, 4, 5):                                   # توقع يوم 5 تموز وحده: خمسة أيام بحرارة 45
            fc[k][(date(2025, 7, 5) + timedelta(days=k)).isoformat()] = (45.0, 30.0)
        rows = VF.heat_windows(fc, obs, clim, CFG["hazards"]["heat"], CFG["indicators"])
        self.assertEqual([d for d, f, _ in rows if f == 3], ["2025-07-05"])
        self.assertTrue(all(o == 0 for *_, o in rows))

    def test_winter_bias_changes_only_the_climate_relative_indicator(self):
        fc = {"time": ["2027-01-10", "2027-03-10"], "temperature_2m_min": [1.0, 2.0]}
        clim = {"gev_neg_min": (2.0, 1.5, 0.1), "n_seasons": 29}
        raw = I.frost_indicators(fc, [1, 2, 3], clim, (3,))
        adj = I.frost_indicators(fc, [1, 2, 3], clim, (3,), winter_bias={"01": 4.0, "03": 4.0})
        self.assertEqual(raw["winter_cold_rp"], 0.0)                 # +1°م: لا صقيع في التوقع الخام
        self.assertGreater(adj["winter_cold_rp"], 1)
        self.assertEqual(adj["tmin_winter_adjusted"], -3.0)
        self.assertEqual(adj["tmin_fc_min_spring"], raw["tmin_fc_min_spring"])
        self.assertEqual(adj["tmin_fc_min"], 1.0)

    def test_bias_is_fitted_before_the_split_and_applied_only_if_it_helped(self):
        days = [(date(2024, 1, 1) + timedelta(days=i)).isoformat() for i in range(900)]
        daily = {"time": days, "temperature_2m_max": [20.0] * 900, "temperature_2m_min": [0.0] * 900}
        fc = {k: {d: (20.0, 4.0 if d <= "2025-06-30" else 9.0) for d in days} for k in VF.LEADS}
        self.assertEqual(VF.fit_bias(fc, daily, "2025-06-30")["tmin"]["01"], 4.0)
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "b.json"
            p.write_text(json.dumps({"governorates": {"a": {"apply": True, "tmin": {"01": 4}}, "b": {"apply": False, "tmin": {}}}}))
            self.assertEqual(VF.winter_bias("a", p), {"01": 4})
            self.assertIsNone(VF.winter_bias("b", p))
            self.assertIsNone(VF.winter_bias("c", p))

    def test_partial_day_is_dropped(self):
        h = {"time": [f"2025-01-01T{i:02d}:00" for i in range(24)] + ["2025-01-02T00:00"]}
        h.update({f"temperature_2m_previous_day{k}": list(range(25)) for k in VF.LEADS})
        self.assertEqual(VF.daily_by_lead(h)[1], {"2025-01-01": (23, 0)})


del Scenario  # حتى لا تُشغَّل سيناريوهاته مرتين

if __name__ == "__main__":
    unittest.main()
