"""اختبارات سجل الإنذارات: الثقة وأسبابها، والصلاحية، والمراجعة، وثبات المعرّف."""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import alerts as AL  # noqa: E402
from agews import protocols as PR  # noqa: E402

CFG = PR.attach(json.loads((ROOT / "config" / "hazards.json").read_text("utf-8")))
REG = json.loads((ROOT / "config" / "indicator_registry.json").read_text("utf-8"))["indicators"]


def haz(level, inds, **kw):
    conds = [{"ind": i, "met": True, "label": i, "value": 1, "rule": ">= 1"} for i in inds]
    return {"level": level, "evidence": [{"level": level, "met": True, "conditions": conds}], **kw}


class ConfidenceTest(unittest.TestCase):
    def test_provisional_single_indicator_is_medium(self):
        c, why = AL.confidence(haz(2, ["tmin_fc_min_spring"]), REG)
        self.assertEqual(c, "متوسطة")
        self.assertTrue(any("مبدئية" in w for w in why))

    def test_no_high_confidence_before_thresholds_are_validated(self):
        c, why = AL.confidence(haz(3, ["spi3", "sm_pct"]), REG)
        self.assertNotEqual(c, "عالية")
        reg = {k: {**v, "validation_status": "operational_candidate"} for k, v in REG.items()}
        ok = {"authority": "x", "date": "2027-01-01", "reference": "x"}
        self.assertEqual(AL.confidence(haz(3, ["spi3", "sm_pct"]), reg, ok)[0], "عالية")

    def test_stale_data_and_seasonal_trigger_lower_confidence(self):
        self.assertEqual(AL.confidence(haz(2, ["spi3"], stale_data=True), REG)[0], "منخفضة")
        h = {"level": 1, "forecast_raised": True, "evidence": [
            {"level": "forecast", "met": True, "conditions": [{"ind": "seas3_pct_normal", "met": True}]}]}
        c, why = AL.confidence(h, REG)
        self.assertEqual(c, "منخفضة")
        self.assertTrue(any("الموسمي" in w for w in why))


class RecordTest(unittest.TestCase):
    def data(self, level, when):
        return {"generated": when, "results": [{"id": "basra", "name": "البصرة",
                                                 "hazards": {"frost": haz(level, ["tmin_fc_min_spring"]),
                                                             "health": haz(3, ["x"])}}]}

    def test_id_is_stable_within_a_level_and_resets_on_change(self):
        with tempfile.TemporaryDirectory() as d:
            a1 = AL.build(self.data(2, "2027-03-01T06:00"), CFG, REG, [], d)
            a2 = AL.build(self.data(2, "2027-03-03T06:00"), CFG, REG, [], d)
            a3 = AL.build(self.data(3, "2027-03-04T06:00"), CFG, REG, [], d)
        self.assertEqual(a1[0]["id"], a2[0]["id"])
        self.assertEqual(a2[0]["since"], "2027-03-01T06:00")
        self.assertNotEqual(a3[0]["id"], a2[0]["id"])
        self.assertEqual([a["hazard_id"] for a in a1], ["frost"])          # الصحة البشرية المؤرشفة لا تُصدر إنذاراً

    def test_data_outage_keeps_the_alert_identity_for_a_limited_time(self):
        for gap_end, same in (("2027-03-05T06:00", True), ("2027-03-20T06:00", False)):
            with tempfile.TemporaryDirectory() as d:
                first = AL.build(self.data(2, "2027-03-01T06:00"), CFG, REG, [], d)
                self.assertEqual(AL.build(self.data(None, "2027-03-03T06:00"), CFG, REG, [], d), [])
                AL.build(self.data(None, gap_end), CFG, REG, [], d)
                back = AL.build(self.data(2, gap_end), CFG, REG, [], d)
            self.assertEqual(back[0]["id"] == first[0]["id"], same, gap_end)

    def test_validity_by_hazard_type(self):
        now = datetime(2027, 3, 1, 6, 0)
        self.assertEqual(AL.valid_until("frost", CFG["hazards"]["frost"], now, {}), "2027-03-17T23:59")
        self.assertEqual(AL.valid_until("drought", CFG["hazards"]["drought"], now, {}), "2027-04-15T23:59")
        self.assertEqual(AL.valid_until("pests", CFG["hazards"]["pests"], now, {"pest_level": 30}), "2027-03-31T23:59")

    def test_review_status_follows_confirmation_task(self):
        t = {"kind": "confirm", "gov_id": "basra", "hazard_id": "frost", "level": 2, "closed": None, "status": "مفتوح"}
        self.assertIn("بانتظار", AL.review_status([t], "basra", "frost", 2))
        self.assertIn("مؤكد", AL.review_status([{**t, "status": "منفذ"}], "basra", "frost", 2))
        self.assertIn("رفضته", AL.review_status([{**t, "status": "متعذر"}], "basra", "frost", 2))
        self.assertIn("لا تحتاج", AL.review_status([], "basra", "frost", 1))


if __name__ == "__main__":
    unittest.main()
