"""المرحلة C: قواعد مرشحة لا تمس القواعد العاملة."""
import json
import unittest

from agews import candidates as C
from agews import indicators as I
from agews import manual
from agews import thresholds as T
from agews.triggers import evaluate

L = {}


def cfg():
    return json.loads((C.ROOT / "config/hazards.json").read_text("utf-8"))


def level(hazard, ind, zone="south"):
    return evaluate(hazard, ind, L, zone=zone)["level"]


class CandidateRuleTest(unittest.TestCase):
    def setUp(self):
        self.now = cfg()["hazards"]["drought"]
        self.two = C.apply(cfg(), "two_sources")["hazards"]["drought"]
        self.irr = C.apply(cfg(), "two_sources_irrigated")["hazards"]["drought"]

    def test_river_alone_stays_at_watch(self):
        ind = {"spi1": 0, "spi3": 0, "q30_pct": 1, "sm_pct": 60, "vhi": 0.6, "asi": 0}
        self.assertEqual(level(self.now, ind), 2)
        self.assertEqual(level(self.two, ind), 1)

    def test_warning_needs_two_groups(self):
        base = {"spi1": -0.5, "q30_pct": 50, "vhi": 0.6, "asi": 0}
        self.assertEqual(level(self.two, {**base, "spi3": -1.5, "sm_pct": 5}), 2)
        self.assertEqual(level(self.two, {**base, "spi1": -2.5, "spi3": -1.5, "sm_pct": 60}), 1)      # SPI-1 وSPI-3 مجموعة واحدة

    def test_irrigated_drought_is_seen_with_normal_rain(self):
        ind = {"spi1": 0, "spi3": 0, "q30_pct": 50, "sm_pct": 3, "vhi": 0.2, "asi": 60}
        self.assertEqual(level(self.now, ind), 0)
        self.assertGreaterEqual(level(self.irr, ind), 1)
        self.assertEqual(level(self.irr, ind, zone="north_rainfed"), 0)

    def test_vegetation_alone_is_not_drought(self):
        self.assertEqual(level(self.irr, {"spi1": 0, "spi3": 0, "q30_pct": 50, "sm_pct": 60, "vhi": 0.2, "asi": 60}), 0)

    def test_operational_rules_are_untouched(self):
        self.assertNotIn("paths", self.now)
        self.assertTrue(all("min_groups" not in b for b in self.now["levels"]))
        d = json.loads((C.ROOT / "config/candidates.json").read_text("utf-8"))
        for c in d["drought"].values():
            self.assertEqual(c["status"], "candidate")
            self.assertIsNone(c["approval"])


class EvaluationTest(unittest.TestCase):
    def test_difference_resamples_whole_seasons(self):
        ref = ["2011-12", "2013-14"]
        good = {g: {f"{y}-{str(y + 1)[2:]}": 2 if f"{y}-{str(y + 1)[2:]}" in ref else 0 for y in range(2010, 2026)} for g in "abc"}
        bad = {g: {s: 2 for s in v} for g, v in good.items()}
        r = C.csi_difference(bad, good, ref)
        self.assertGreater(r["diff"], 0.5)
        self.assertGreater(r["ci"][0], 0)
        self.assertEqual(C.csi_difference(good, good, ref)["ci"], [0, 0])

    def test_acceptance_needs_out_of_sample_evidence(self):
        self.assertEqual(C.decision({"diff": 0.1, "ci": [0.02, 0.2]}), "better")
        self.assertEqual(C.decision({"diff": 0.1, "ci": [-0.02, 0.2]}), "not_worse_unproven")
        self.assertEqual(C.decision({"diff": -0.1, "ci": [-0.2, -0.02]}), "worse")
        self.assertEqual(C.decision({"diff": -0.01, "ci": [-0.2, 0.1]}), "lower_unproven")

    def test_stage_days(self):
        daily = {"time": ["2025-03-01", "2025-03-02", "2025-04-01"], "temperature_2m_max": [32, 30, 36]}
        self.assertEqual(C.stage_days(daily, [3], 31), {2025: 1})


class ThresholdRegisterTest(unittest.TestCase):
    """كل عتبة عاملة مسجلة بإصدار وتاريخ، ولا تتغير دون أثر."""

    def test_register_matches_operational_rules(self):
        reg = T.load()
        self.assertEqual(T.differences(reg, cfg()), [], "شغّل python3 threshold_register.py بعد تغيير hazards.json")
        for e in reg["entries"]:
            self.assertGreaterEqual(e["version"], 1)
            self.assertTrue(e["since"])
            self.assertIsNone(e["approval"])       # لا اعتماد رسمياً بعد

    def test_change_bumps_version_and_keeps_history(self):
        c = cfg()
        reg = T.update(None, c, "2026-01-01")
        c["hazards"]["drought"]["levels"][0]["any"][1]["value"] = -1.2
        self.assertEqual(len(T.differences(reg, c)), 1)
        new = T.update(reg, c, "2026-02-01")
        e = next(x for x in new["entries"] if x["id"] == "drought.1.spi3")
        self.assertEqual((e["version"], e["value"], e["since"]), (2, -1.2, "2026-02-01"))
        self.assertEqual((e["history"][0]["version"], e["history"][0]["value"], e["history"][0]["since"]), (1, -1.0, "2026-01-01"))
        self.assertEqual(T.update(new, c, "2026-03-01"), new)

    def test_change_drops_old_approval(self):
        c = cfg()
        reg = T.update(None, c, "2026-01-01")
        for e in reg["entries"]:
            e["approval"] = {"by": "لجنة", "date": "2026-01-02"}
        c["hazards"]["drought"]["levels"][0]["any"][1]["value"] = -1.2
        e = next(x for x in T.update(reg, c, "2026-02-01")["entries"] if x["id"] == "drought.1.spi3")
        self.assertIsNone(e["approval"])
        self.assertEqual(e["history"][0]["approval"]["by"], "لجنة")


class SpecificThresholdTest(unittest.TestCase):
    def test_every_specific_value_has_a_source_and_no_approval(self):
        d = C.load()
        for sec in ("wheat_heat", "animals", "salinity_by_crop"):
            self.assertTrue(d[sec]["rows"])
            for r in d[sec]["rows"]:
                self.assertTrue(r["source"])
                self.assertIsNone(r["approval"])

    def test_salinity_values_rise_as_yield_falls(self):
        for r in C.load()["salinity_by_crop"]["rows"]:
            v = [r["ecw_dsm_by_yield_pct"][k] for k in ("100", "90", "75", "50")]
            self.assertEqual(v, sorted(v))


class EvaluationFileTest(unittest.TestCase):
    def test_nothing_is_applied_and_decisions_follow_the_interval(self):
        d = json.loads((C.ROOT / "config/candidate_evaluation.json").read_text("utf-8"))
        self.assertIs(d["applied"], False)
        for n, r in d["drought"].items():
            for k in ("vs_current_from_split", "vs_current_stations"):
                if n != "current":
                    self.assertEqual(r[k]["decision"], C.decision(r[k]))


class InputTest(unittest.TestCase):
    def test_missing_et0_does_not_void_rain_or_soil(self):
        days = [f"2025-01-{d:02d}" for d in range(1, 32)]
        m = I.monthly_aggregate({"time": days, "precipitation_sum": [1.0] * 31, "et0_fao_evapotranspiration": [2.0] * 30 + [None],
                                 "soil_moisture_0_to_7cm_mean": [0.2] * 31})["2025-01"]
        self.assertTrue(m["complete"])
        self.assertEqual(m["p"], 31)
        self.assertIsNone(m["wb"])

    def test_water_balance_index_skips_months_without_et0(self):
        m = {f"{y}-01": {"p": float(y % 7), "wb": float(y % 7), "complete": True} for y in range(1991, 2022)}
        m["2021-01"]["wb"] = None
        self.assertNotIn("2021-01", I.standardized_index(m, "wb", 1, (1991, 2020)))
        self.assertIn("2021-01", I.standardized_index(m, "p", 1, (1991, 2020)))

    def test_reservoir_definition_is_the_same_everywhere(self):
        reg = json.loads((C.ROOT / "config/indicator_registry.json").read_text("utf-8"))["indicators"]["reservoir_pct"]["name_ar"]
        for text in (reg, cfg()["indicators"]["reservoir_pct"]["label"], manual.RANGES["reservoir_pct"][2]):
            self.assertIn("من حاجة الموسم", text)


if __name__ == "__main__":
    unittest.main()
