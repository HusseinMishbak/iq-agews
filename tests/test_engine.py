"""اختبارات المحرك: python3 -m unittest discover -s tests"""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agews import indicators as I  # noqa: E402
from agews import manual  # noqa: E402
from agews.triggers import evaluate  # noqa: E402

LABELS = {}
HAZ = {"levels": [
    {"level": 1, "any": [{"ind": "a", "op": "<=", "value": -1}]},
    {"level": 2, "any": [{"ind": "b", "op": "<=", "value": 20}]},
    {"level": 3, "all": [{"ind": "c", "op": "<", "value": 0.35}, {"ind": "d", "op": ">=", "value": 1}]},
], "forecast_rule": {"max_level": 1, "issue_months": [10, 11], "any": [{"ind": "f", "op": "<=", "value": 80}]}}


def monthly_series(values_by_year):
    """سلسلة شهرية صناعية: نفس القيمة لكل أشهر السنة."""
    m = {}
    for y, v in values_by_year.items():
        for mo in range(1, 13):
            m[f"{y:04d}-{mo:02d}"] = {"p": v, "wb": v - 50, "sm": v / 100, "complete": True}
    return m


class TestIndicators(unittest.TestCase):
    def test_spi_median_near_zero_and_monotonic(self):
        m = monthly_series({y: 10 + (y - 1991) for y in range(1991, 2021)})
        spi = I.standardized_index(m, "p", 1, (1991, 2020))
        self.assertAlmostEqual(spi["2006-06"], 0.0, delta=0.1)   # الوسيط ≈ صفر
        self.assertLess(spi["1991-06"], -1.5)                    # الأدنى سالب كبير
        self.assertGreater(spi["2020-06"], 1.5)
        vals = [spi[f"{y}-06"] for y in range(1991, 2021)]
        self.assertEqual(vals, sorted(vals))

    def test_spi_none_in_dry_climate(self):
        m = monthly_series({y: 0.1 for y in range(1991, 2021)})
        spi = I.standardized_index(m, "p", 3, (1991, 2020), min_clim=10)
        self.assertIsNone(spi["2010-07"])

    def test_spi_needs_20_years(self):
        m = monthly_series({y: y for y in range(2001, 2011)})
        self.assertEqual(I.standardized_index(m, "p", 1, (2001, 2010)), {})

    def test_seasonal_pct_normal(self):
        seas = {"time": ["2027-01-01", "2027-02-01", "2027-03-01"], "precipitation_mean": [40, 40, 40], "precipitation_anomaly": [-10, -10, -10]}
        pct, _ = I.seasonal_pct_normal(seas)
        self.assertEqual(pct, 80)

    def test_heat_run(self):
        clim = {"07": {"p90": 47, "p95": 48}}
        fc = {"time": [f"2026-07-{d:02d}" for d in range(1, 8)], "temperature_2m_max": [46, 47.5, 48, 48.2, 45, 49, 49]}
        h = I.heat_indicators(fc, clim)
        self.assertEqual(h["heat_run_p90"], 3)
        self.assertEqual(h["heat_run_p95"], 2)
        self.assertEqual(h["tmax_fc_max"], 49)


class TestTriggers(unittest.TestCase):
    def test_cascade_requires_lower_level(self):
        r = evaluate(HAZ, {"a": 0, "b": 5, "c": 0.1, "d": 2}, LABELS)
        self.assertEqual(r["level"], 0)  # المستوى 2 و3 متحققان لكن 1 غير متحقق

    def test_levels(self):
        self.assertEqual(evaluate(HAZ, {"a": -1.2, "b": 50}, LABELS)["level"], 1)
        self.assertEqual(evaluate(HAZ, {"a": -1.2, "b": 10}, LABELS)["level"], 2)
        self.assertEqual(evaluate(HAZ, {"a": -1.2, "b": 10, "c": 0.2, "d": 1}, LABELS)["level"], 3)

    def test_all_needs_every_value(self):
        r = evaluate(HAZ, {"a": -1.2, "b": 10, "c": 0.2}, LABELS)  # d مفقود
        self.assertEqual(r["level"], 2)
        self.assertIn("d", r["missing"])

    def test_forecast_raises_only_to_watch(self):
        r = evaluate(HAZ, {"a": 0, "f": 60}, LABELS, month=11)
        self.assertEqual(r["level"], 1)
        self.assertTrue(r["forecast_raised"])
        r2 = evaluate(HAZ, {"a": 0, "f": 60}, LABELS, month=6)  # خارج أشهر الإصدار
        self.assertEqual(r2["level"], 0)


class TestPersistence(unittest.TestCase):
    def test_persist(self):
        from agews.pipeline import persist
        pers = {1: 2, 2: 2, 3: 1}
        self.assertEqual(persist([0, 1], pers), 0)      # شهر واحد لا يكفي للمراقبة
        self.assertEqual(persist([1, 1], pers), 1)
        self.assertEqual(persist([1, 2], pers), 1)      # الإنذار يحتاج شهرين
        self.assertEqual(persist([2, 2], pers), 2)
        self.assertEqual(persist([0, 3], pers), 0)      # لا قفز إلى التنبيه دون استمرار المستويات الأدنى
        self.assertEqual(persist([2, 3], pers), 3)


class TestManual(unittest.TestCase):
    def test_validation_and_latest(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "obs.csv"
            p.write_text(
                "﻿date,governorate_id,indicator,value,source,reporter,note,approved_by\n"
                "2026-12-01,basra,ec_dsm,3.0,MoWR,a,,x\n"
                "2026-12-05,basra,ec_dsm,4.0,MoWR,b,,x\n"
                "2026-10-01,basra,ec_dsm,9.0,MoWR,old,\n"
                "2026-12-05,mars,ec_dsm,1,x,y,\n"
                "2026-12-05,basra,ec_dsm,abc,x,y,\n", "utf-8")
            latest, issues, n = manual.load([p], {"basra"}, {"ec_dsm"}, {"ec_dsm": 15}, today=date(2026, 12, 11),
                                            reporters={("a", "enter"), ("b", "enter"), ("x", "approve")})
            self.assertEqual(latest[("basra", "ec_dsm")]["value"], 4.0)
            self.assertEqual(n, 5)
            self.assertEqual(len(issues), 3)            # محافظة مجهولة، وقيمة غير رقمية، وسطر منتهي الصلاحية



class TestConnectors(unittest.TestCase):
    def setUp(self):
        import json as _j
        from agews import connectors as C
        self.C = C
        root = Path(__file__).resolve().parent.parent
        self.cfg = _j.loads((root / "config" / "connectors.json").read_text("utf-8"))
        self.govs = _j.loads((root / "config" / "governorates.json").read_text("utf-8"))["governorates"]
        self.example = root / "inputs" / "examples" / "moe_export_example.geojson"

    def test_name_normalisation(self):
        idx = self.C.alias_index(self.cfg["governorate_aliases"])
        for raw, gid in [("الأنبار", "anbar"), ("محافظة ذي قار", "dhiqar"), ("Thi-Qar", "dhiqar"), ("البصره", "basra"), ("نينوي", "ninawa")]:
            self.assertEqual(idx.get(self.C._norm(raw)), gid, raw)

    def test_dates(self):
        self.assertEqual(self.C.parse_date("06/12/2026"), date(2026, 12, 6))
        self.assertEqual(self.C.parse_date("2026-12-08T10:00Z"), date(2026, 12, 8))
        self.assertEqual(self.C.parse_date(1765152000000), date(2025, 12, 8))

    def test_geojson_folder_to_observations(self):
        with tempfile.TemporaryDirectory() as d:
            import shutil
            shutil.copy(self.example, Path(d) / "export.geojson")
            conn = {"id": "t", "provider": "اختبار", "type": "folder", "path": d, "purpose": "observations",
                    "field_map": {"date": "date", "governorate": "governorate", "value": "EC", "indicator": "parameter"},
                    "indicator_map": {"EC": "ec_dsm"}}
            recs = self.C.fetch_records(conn)
            rows, rejected = self.C.to_observations(recs, conn, self.cfg["governorate_aliases"], self.govs)
            got = {(r["governorate_id"], r["value"]) for r in rows}
            self.assertEqual(got, {("basra", 4.1), ("dhiqar", 2.4)})   # الأولى من الموقع، الثانية من الاسم
            self.assertEqual(len(rejected), 1)                           # نقطة خارج العراق تُرفض

    def test_connector_keeps_site_and_report_status(self):
        conn = {"id": "t", "provider": "اختبار", "indicator": "pest_level", "status_map": {"مؤكدة": "confirmed"},
                "field_map": {"date": "d", "governorate": "g", "value": "v", "district": "qadaa", "subject": "pest", "report_status": "state"}}
        base = {"d": "2026-12-01", "g": "البصرة", "v": 2, "pest": "سوسة النخيل"}
        rows, rejected = self.C.to_observations(
            [{**base, "qadaa": "الفاو", "state": "مؤكدة"}, {**base, "state": "غير معروف", "__lat": 30.5, "__lon": 47.8}],
            conn, self.cfg["governorate_aliases"], self.govs)
        self.assertEqual(rejected, [])
        self.assertEqual([(r["district"], r["subject"], r["report_status"]) for r in rows],
                         [("الفاو", "سوسة النخيل", "confirmed"), ("30.500;47.800", "سوسة النخيل", "")])

    def test_https_only(self):
        with self.assertRaises(self.C.ConnectorError):
            self.C.http_get("http://example.com")

    def test_unconfirmed_connector_refuses(self):
        conn = next(c for c in self.cfg["connectors"] if c["id"] == "eis_iraq_wfs")
        with self.assertRaises(self.C.ConnectorError):
            self.C.fetch_records(conn)


class TestSections(unittest.TestCase):
    def test_hydro_status_classes(self):
        self.assertEqual(I.hydro_status(5)["code"], "much_below")
        self.assertEqual(I.hydro_status(50)["code"], "normal")
        self.assertEqual(I.hydro_status(95)["code"], "much_above")
        self.assertIsNone(I.hydro_status(None))

    def test_health_ewars_thresholds(self):
        import json as _j
        from datetime import timedelta
        from agews import health
        cfg = _j.loads((Path(__file__).resolve().parent.parent / "config" / "hazards.json").read_text("utf-8"))
        today = date(2026, 12, 11)
        last = date(2026, 11, 30)
        weeks = [last - timedelta(weeks=i) for i in range(8, -1, -1)]
        base = {w: {"cases": c, "source": "", "reporter": ""} for w, c in zip(weeks, [20, 22, 18, 21, 19, 23, 20, 22, 60])}
        r = health.evaluate_gov("basra", {("basra", "awd"): base}, cfg, today=today)
        self.assertEqual(r["level"], 3)                      # 60 أعلى بكثير من 20.6 + 3×الانحراف
        base[last]["cases"] = 23                             # ضمن المعتاد
        self.assertEqual(health.evaluate_gov("basra", {("basra", "awd"): base}, cfg, today=today)["level"], 0)
        r = health.evaluate_gov("dhiqar", {("dhiqar", "cchf"): {last: {"cases": 1, "source": "", "reporter": ""}}}, cfg, today=today)
        self.assertEqual(r["level"], cfg["hazards"]["health"]["diseases"]["cchf"]["immediate_level"])
        stale = health.evaluate_gov("dhiqar", {("dhiqar", "cchf"): {date(2026, 10, 1): {"cases": 1, "source": "", "reporter": ""}}}, cfg, today=today)
        self.assertEqual(stale["level"], 0)                  # بلاغ قديم لا يُطلق إنذاراً
        self.assertIsNone(health.evaluate_gov("ninawa", {}, cfg, today=today)["level"])


class TestFallback(unittest.TestCase):
    HZ = {"levels": [{"level": 1, "any": [
        {"ind": "vhi", "op": "<", "value": 0.35},
        {"ind": "spei6", "op": "<=", "value": -1.5, "fallback_for": ["vhi", "asi"]}]}]}

    def test_fallback_used_only_without_primary(self):
        self.assertEqual(evaluate(self.HZ, {"spei6": -2}, {})["level"], 1)              # لا VHI ولا ASI: البديل يعمل
        self.assertEqual(evaluate(self.HZ, {"spei6": -2, "vhi": 0.6}, {})["level"], 0)  # VHI متوفر وسليم: البديل لا يُستخدم
        self.assertEqual(evaluate(self.HZ, {"spei6": 0, "vhi": 0.2}, {})["level"], 1)


if __name__ == "__main__":
    unittest.main()
