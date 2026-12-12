"""اختبارات تثبيت النطاق الزراعي وسجل المؤشرات."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agews import pipeline, report  # noqa: E402
from agews.triggers import evaluate  # noqa: E402

CFG = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
REG = json.loads((ROOT / "config" / "indicator_registry.json").read_text("utf-8"))


class TestAgriculturalScope(unittest.TestCase):
    def test_human_health_not_operational(self):
        self.assertFalse(pipeline.is_operational(CFG["hazards"]["health"]))
        self.assertNotIn("health", pipeline.operational_hazards(CFG))
        self.assertNotIn("health", report.hazard_order(CFG))

    def test_animal_disease_kept_as_veterinary_hazard(self):
        self.assertTrue(pipeline.is_operational(CFG["hazards"]["animal_disease"]))
        self.assertIn("animal_disease", report.hazard_order(CFG))
        self.assertEqual(CFG["hazards"]["animal_disease"]["agricultural_domain"], ["livestock"])

    def test_every_operational_hazard_has_agricultural_domain(self):
        for k in pipeline.operational_hazards(CFG):
            self.assertTrue(CFG["hazards"][k].get("agricultural_domain"), k)

    def test_missing_operational_flag_defaults_to_operational(self):
        self.assertTrue(pipeline.is_operational({"name": "x"}))
        self.assertFalse(pipeline.is_operational(None))

    def test_pipeline_skips_health_and_excludes_it_from_overall(self):
        gov = {"id": "basra", "name": "البصرة", "zone": "south", "pilot": True, "lat": 30.5, "lon": 47.8}
        with mock.patch.object(pipeline.S, "cached_only", return_value=None), \
             mock.patch.object(pipeline.HL, "evaluate_gov") as hl:
            out = pipeline.run_governorate(gov, CFG, {}, offline=True, health_rows={("basra", "cholera"): {}})
        hl.assert_not_called()
        self.assertNotIn("health", out["hazards"])
        self.assertIsNone(out["overall"])  # لا بيانات ≠ خطر منخفض

    def test_missing_automated_data_is_flagged_not_hidden(self):
        """محافظة بلا ERA5 (مثل فشل الطلبات) يجب ألا تُعرض "عادي" بلا تحفظ."""
        gov = {"id": "basra", "name": "البصرة", "zone": "south", "pilot": True, "lat": 30.5, "lon": 47.8,
               "river_point": [30.46, 47.89]}
        dust = {"time": [f"2026-12-{d}T{h:02d}:00" for d in (11, 12, 13) for h in range(24)], "dust": [50] * 72}
        # تاريخ ثابت ومجلد Cache فارغ: الاختبار لا يعتمد على يوم التشغيل ولا على ملفات القرص
        with tempfile.TemporaryDirectory() as d, mock.patch.object(pipeline.C, "CACHE", Path(d)), \
             mock.patch.object(pipeline.S, "cached_only", side_effect=lambda kind, g: dust if kind == "dust" else None):
            out = pipeline.run_governorate(gov, CFG, {}, offline=True, today=date(2026, 12, 11))
        self.assertEqual(out["overall"], 0)
        self.assertEqual(out["coverage"]["status"], "partial")
        auto_missing = {"drought", "heat", "frost", "livestock_heat", "flood"}
        self.assertEqual(set(out["coverage"]["missing"]), auto_missing - {"flood"})      # الفيضان سياق: غيابه لا ينقص التغطية
        for hz in auto_missing:
            self.assertTrue(out["hazards"][hz]["no_data"], hz)
            self.assertIsNone(out["hazards"][hz]["level"], hz)
        self.assertIn("pests", out["coverage"]["missing_manual"])

    def test_coverage_none_when_no_automated_data(self):
        gov = {"id": "basra", "name": "البصرة", "zone": "south", "pilot": True, "lat": 30.5, "lon": 47.8}
        with mock.patch.object(pipeline.S, "cached_only", return_value=None):
            out = pipeline.run_governorate(gov, CFG, {}, offline=True)
        self.assertEqual(out["coverage"]["status"], "none")
        self.assertNotIn("flood", out["hazards"])  # بلا نقطة نهر: الفيضان غير منطبق، لا "بلا بيانات"

    def test_cap_not_issued_for_non_operational_hazard(self):
        data = {"today": "2026-12-11", "results": [{"id": "basra", "name": "البصرة", "lat": 30.5, "lon": 47.8,
                                                     "hazards": {"health": {"level": 3, "evidence": []}}}]}
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(report.build_cap(data, CFG, Path(d), store_dir=d), [])


class TestExploratoryThreshold(unittest.TestCase):
    HAZ = {"levels": [
        {"level": 1, "any": [{"ind": "r95", "op": ">=", "value": 1}]},
        {"level": 2, "any": [{"ind": "r99", "op": ">=", "value": 1}]},
        {"level": 3, "any": [{"ind": "rp5", "op": ">=", "value": 1, "validation": "exploratory"}]},
    ]}

    def test_exploratory_condition_never_raises_level(self):
        r = evaluate(self.HAZ, {"r95": 2, "r99": 2, "rp5": 5}, {})
        self.assertEqual(r["level"], 2)
        cond = r["evidence"][2]["conditions"][0]
        self.assertTrue(cond["exploratory"])
        self.assertTrue(cond["exploratory_met"])
        self.assertFalse(cond["met"])

    def test_flood_rp5_uses_gev_and_is_provisional(self):
        # كانت استكشافية (المئين 80 للقمم السنوية)؛ صارت فيضان 5 سنوات بملاءمة GEV مع فاصل ثقة
        lvl3 = next(b for b in CFG["hazards"]["flood"]["levels"] if b["level"] == 3)
        self.assertTrue(all(c.get("validation") != "exploratory" and "GEV" in c.get("note", "") for c in lvl3["any"]))
        self.assertEqual(REG["indicators"]["flood_ratio_rp5"]["alert_suitability"], "context_only")
        r = evaluate(CFG["hazards"]["flood"], {"flood_ratio_p95": 3, "flood_ratio_p99": 2, "flood_ratio_rp5": 2}, {})
        self.assertEqual(r["level"], 3)

    def test_missing_value_stays_missing(self):
        r = evaluate(self.HAZ, {"r95": 2, "r99": 2}, {})
        self.assertIsNone(r["evidence"][2]["conditions"][0]["met"])


class TestIndicatorRegistry(unittest.TestCase):
    REQUIRED = ("name_ar", "name_en", "definition_ar", "hazards", "agricultural_domain", "unit", "data_nature",
                "source", "method_ar", "spatial_resolution", "temporal_resolution", "validity_limits_ar",
                "threshold_method_ar", "validation_status", "alert_suitability")

    def test_registry_covers_all_configured_indicators(self):
        self.assertEqual(set(REG["indicators"]), set(CFG["indicators"]))

    def test_registry_entries_complete_and_valid(self):
        enums = REG["enums"]
        for k, e in REG["indicators"].items():
            for f in self.REQUIRED:
                self.assertTrue(e.get(f), f"{k}.{f}")
            self.assertIn(e["validation_status"], enums["validation_status"], k)
            self.assertIn(e["alert_suitability"], enums["alert_suitability"], k)
            self.assertIn(e["data_nature"], enums["data_nature"], k)
            for hz in e["hazards"]:
                # خطر قيد الإعداد (operational=false) مسموح فقط بمؤشر موسوم غير مكتمل ولا يدخل الإنذار
                if CFG["hazards"].get(hz) and not pipeline.is_operational(CFG["hazards"][hz]):
                    self.assertEqual((e["validation_status"], e["alert_suitability"]), ("incomplete", "not_eligible"), k)
                    continue
                self.assertTrue(pipeline.is_operational(CFG["hazards"].get(hz)), f"{k} → {hz}")

    def test_exploratory_indicators_not_alert_eligible(self):
        for k, e in REG["indicators"].items():
            if e["validation_status"] == "exploratory":
                self.assertEqual(e["alert_suitability"], "not_eligible", k)

    def test_threshold_indicators_agree_with_registry(self):
        """مؤشر غير مؤهل للإنذار يجب ألا يظهر في شرط يرفع المستوى."""
        for hz in pipeline.operational_hazards(CFG):
            for b in CFG["hazards"][hz].get("levels", []):
                for c in b.get("any") or b.get("all") or []:
                    if REG["indicators"][c["ind"]]["alert_suitability"] == "not_eligible":
                        self.assertEqual(c.get("validation"), "exploratory", f"{hz}/{c['ind']}")


if __name__ == "__main__":
    unittest.main()
