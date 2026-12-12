"""اختبارات المرحلة E: تجربة الظل للجفاف (السجل، والملاحظات العمياء، والتقييم، وقفل المعايير)."""
import copy
import csv
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pilot_trial  # noqa: E402
from agews import pilot as P  # noqa: E402

TRIAL = P.load()
GOVS = {g["id"] for g in json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]}
PROTO = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))


def trial():
    return copy.deepcopy(TRIAL)


def run_data(levels, when="2027-01-05T06:00", month="2026-12", demo=False):
    return {"generated": when, "demo": demo, "results": [
        {"id": g, "name": g, "hazards": {"drought": {"level": lv, "raw_level": lv, "data_month": month,
                                                     "indicators": {"spi3": -1.0, "sm_pct": 20}}}}
        for g, lv in levels.items()]}


def obs_file(rows, d):
    p = Path(d) / "obs.csv"
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=P.OBS_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({**{"system": "rainfed", "crop": "حنطة", "stage": "", "water_short": "0", "note": ""}, **r})
    return p


def ob(day, gov, site, dmg, saw="0"):
    return {"date": day, "governorate_id": gov, "site_id": site, "damage": str(dmg), "observer": "ext1", "saw_warning": saw}


class TrialConfigTest(unittest.TestCase):
    def test_shipped_trial_is_valid_unlocked_and_unestimated(self):
        t = trial()
        self.assertEqual(P.validate(t, GOVS, PROTO), [])
        self.assertEqual(t["governorates"], ["ninawa", "wasit", "basra"])
        self.assertEqual(t["hazard"], "drought")
        self.assertTrue(all(t["criteria"][k] is None for k in P.CRITERIA))
        self.assertIsNone(t["lock"]["sha256"])
        self.assertTrue(PROTO["hazards"]["drought"]["governance"]["pilot"])

    def test_validation_catches_bad_scope(self):
        t = trial()
        t["governorates"] = ["ninawa", "nowhere", "wasit", "basra"]
        errs = P.validate(t, GOVS, PROTO)
        self.assertTrue(any("nowhere" in e for e in errs))
        self.assertTrue(any("محافظتين أو ثلاث" in e for e in errs))

    def test_lock_refuses_missing_values_and_missing_agreement(self):
        with self.assertRaises(ValueError):
            P.lock(trial(), "x")
        t = trial()
        t["criteria"].update(pod_min=0.6, far_max=0.5, min_lead_days=15, max_approval_hours=48)
        with self.assertRaises(ValueError):
            P.lock(t, "x")
        t["criteria"]["agreed_by"] = ["moa", "committee"]
        P.lock(t, "x", today=date(2027, 1, 1))
        self.assertEqual(P.validate(t, GOVS, PROTO), [])
        with self.assertRaises(ValueError):
            P.lock(t, "x")

    def test_any_change_after_lock_is_caught(self):
        t = trial()
        t["criteria"].update(pod_min=0.6, far_max=0.5, min_lead_days=15, max_approval_hours=48, agreed_by=["moa"])
        P.lock(t, "x")
        for path, val in ((("criteria", "far_max"), 0.7), (("event_definition", "min_damage"), 1)):
            u = copy.deepcopy(t)
            u[path[0]][path[1]] = val
            self.assertTrue(any("بعد القفل" in e for e in P.validate(u, GOVS, PROTO)), path)


class ShadowLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = trial()
        self.p = P.log_path(self.t, self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_records_only_trial_governorates_and_skips_unchanged(self):
        d = run_data({"ninawa": 2, "wasit": 0, "basra": 1, "baghdad": 3})
        self.assertEqual(P.record(d, self.t, self.tmp.name), 3)
        self.assertEqual(P.record(d, self.t, self.tmp.name), 0)
        d2 = run_data({"ninawa": 3, "wasit": 0, "basra": 1}, when="2027-01-06T06:00")
        self.assertEqual(P.record(d2, self.t, self.tmp.name), 1)
        self.assertEqual(P.verify(self.p), (True, 4, None))
        self.assertNotIn("baghdad", {r["gov"] for r in P.read_log(self.p)})

    def test_demo_and_out_of_season_are_not_logged(self):
        self.assertEqual(P.record(run_data({"ninawa": 2}, demo=True), self.t, self.tmp.name), 0)
        self.assertEqual(P.record(run_data({"ninawa": 2}, month="2027-07"), self.t, self.tmp.name), 0)
        self.assertFalse(self.p.exists())

    def test_edit_or_deletion_breaks_the_chain_and_blocks_appending(self):
        P.record(run_data({"ninawa": 2, "wasit": 0, "basra": 1}), self.t, self.tmp.name)
        lines = self.p.read_text("utf-8").splitlines()
        self.p.write_text("\n".join([lines[0].replace('"level":2', '"level":0')] + lines[1:]) + "\n", "utf-8")
        ok, _, err = P.verify(self.p)
        self.assertFalse(ok)
        self.assertIn("معدَّل", err)
        with self.assertRaises(ValueError):
            P.record(run_data({"ninawa": 3}, when="2027-01-07T06:00"), self.t, self.tmp.name)
        self.p.write_text("\n".join(lines[1:]) + "\n", "utf-8")
        self.assertIn("مقطوعة", P.verify(self.p)[2])


class ObservationTest(unittest.TestCase):
    def test_blind_rule_and_row_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p = obs_file([ob("2027-01-10", "ninawa", "N1", 2), ob("2027-01-10", "ninawa", "N2", 3, saw="1"),
                          ob("2027-01-10", "baghdad", "B1", 2), ob("2027-08-01", "ninawa", "N1", 2),
                          ob("2027-01-10", "ninawa", "N3", 5), ob("2027-01-10", "ninawa", "N4", 1, saw="")], d)
            obs, issues, seen = P.load_observations(p, trial())
        self.assertEqual([o["site"] for o in obs], ["N1"])
        self.assertEqual(seen, 1)
        self.assertEqual(len(issues), 4)

    def test_templates_have_no_live_rows(self):
        self.assertEqual(P.load_observations(ROOT / "inputs" / "field_observations_template.csv", trial())[0], [])
        self.assertEqual(P.load_feedback(ROOT / "inputs" / "pilot_feedback_template.csv", trial())[1], [])
        with (ROOT / "inputs" / "field_observations_template.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.reader(f)), P.OBS_COLUMNS)


class EvaluationTest(unittest.TestCase):
    def season(self):
        """نينوى: إنذار 2026-12 وحدث في 2027-01 (إصابة). واسط: إنذار بلا حدث (كاذب). البصرة: حدث بلا إنذار (فائت)."""
        recs = []
        for when, month, lv in (("2027-01-05T06:00", "2026-12", {"ninawa": 2, "wasit": 2, "basra": 0}),
                                ("2027-01-20T06:00", "2026-12", {"ninawa": 2, "wasit": 2, "basra": 3}),
                                ("2027-02-05T06:00", "2027-01", {"ninawa": 1, "wasit": 0, "basra": 0})):
            for g, l in lv.items():
                recs.append({"gov": g, "data_month": month, "level": l, "run_at": when})
        rows = []
        for g, dmg in (("ninawa", 2), ("wasit", 0), ("basra", 3)):
            for s in range(4):
                rows.append(ob("2027-01-25", g, f"{g}{s}", dmg if s < 3 else 0))
        return recs, rows

    def test_pod_far_and_lead_use_first_issued_level(self):
        recs, rows = self.season()
        with tempfile.TemporaryDirectory() as d:
            obs, _, _ = P.load_observations(obs_file(rows, d), trial())
        tasks = [{"kind": "confirm", "gov_id": "ninawa", "hazard_id": "drought", "opened": "2027-01-05T06:00", "updated": "2027-01-06T18:00"}]
        r = P.evaluate(trial(), recs, obs, tasks)
        self.assertEqual(r["detected"], [("ninawa", "2027-01")])
        self.assertEqual(r["missed"], [("basra", "2027-01")])     # رُفع إلى 3 لاحقاً: لا يُحسب بأثر رجعي
        self.assertEqual(r["false_alarms"], [("wasit", "2026-12")])
        self.assertEqual((r["pod"], r["far"]), (0.5, 0.5))
        self.assertEqual(r["median_lead_days"], 19.8)
        self.assertEqual(r["median_approval_hours"], 36.0)

    def test_too_few_sites_is_not_an_event(self):
        rows = [ob("2027-01-25", "ninawa", f"n{s}", 3) for s in range(2)]
        with tempfile.TemporaryDirectory() as d:
            obs, _, _ = P.load_observations(obs_file(rows, d), trial())
        self.assertEqual(P.events(obs, trial()), {})

    def test_verdict_only_after_lock(self):
        recs, rows = self.season()
        with tempfile.TemporaryDirectory() as d:
            obs, _, _ = P.load_observations(obs_file(rows, d), trial())
        t = trial()
        self.assertTrue(all(v[0] is None for v in P.evaluate(t, recs, obs)["verdict"].values()))
        t["criteria"].update(pod_min=0.6, far_max=0.6, min_lead_days=10, max_approval_hours=48, agreed_by=["moa"])
        P.lock(t, "x")
        v = P.evaluate(t, recs, obs)["verdict"]
        self.assertIs(v["pod_min"][0], False)
        self.assertIs(v["far_max"][0], True)
        self.assertIs(v["min_lead_days"][0], True)
        self.assertIsNone(v["max_approval_hours"][0])            # لا قرارات لجنة


class CliTest(unittest.TestCase):
    def test_run_py_logs_the_shadow_trial(self):
        self.assertIn("pilot.record(data, trial)", (ROOT / "run.py").read_text("utf-8"))

    def test_render_marks_unlocked_results_exploratory(self):
        r = P.evaluate(trial(), [], [])
        names = {g: g for g in GOVS}
        fb = {k: {"n": 0, "mean": None} for k in ("useful", "timely", "clear")}
        txt = pilot_trial.render(trial(), names, r, 0, 0, fb, [])
        self.assertIn("استكشافية", txt)
        self.assertIn("ينتظر الجهة", txt)


if __name__ == "__main__":
    unittest.main()
