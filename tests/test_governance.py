"""اختبارات المرحلة D: RACI وحقول الحوكمة وشرط الإيقاف والتمرين المكتبي لبروتوكول الجفاف."""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import desk_exercise  # noqa: E402
from agews import exercise as EX  # noqa: E402
from agews import protocols as PR  # noqa: E402

CFG = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
PROTO = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))
OPS = PR.operational(CFG)


def cfg():
    return PR.attach(copy.deepcopy(CFG))


def broken(mutate):
    p = copy.deepcopy(PROTO)
    mutate(p)
    return PR.validate(p, OPS)


class GovernanceConfigTest(unittest.TestCase):
    def test_drought_is_the_only_pilot_and_is_valid(self):
        pilots = [h for h, b in PROTO["hazards"].items() if (b.get("governance") or {}).get("pilot")]
        self.assertEqual(pilots, ["drought"])
        self.assertEqual(PR.validate(PROTO, OPS), [])

    def test_raci_covers_every_stage_with_one_accountable(self):
        raci = PROTO["hazards"]["drought"]["governance"]["raci"]
        self.assertEqual(set(raci), set(PR.stages(PROTO)))
        for s, row in raci.items():
            self.assertIsInstance(row["A"], str, s)
            self.assertIn(row["A"], PROTO["agencies"])
            self.assertTrue(row["R"], s)

    def test_validation_rejects_two_accountables_missing_stage_and_unknown_owner(self):
        def two_a(p):
            p["hazards"]["drought"]["governance"]["raci"]["confirm"]["A"] = ["committee", "moa"]
        self.assertTrue(any("raci/confirm" in e and "(A)" in e for e in broken(two_a)))

        def no_stage(p):
            del p["hazards"]["drought"]["governance"]["raci"]["stand_down"]
        self.assertTrue(any("raci/stand_down" in e for e in broken(no_stage)))

        def bad_owner(p):
            p["hazards"]["drought"]["levels"]["2"][1]["cost"]["owner"] = "nobody"
        self.assertTrue(any("nobody" in e for e in broken(bad_owner)))

    def test_validation_rejects_missing_governance_field_and_empty_stop(self):
        def no_cost(p):
            del p["hazards"]["drought"]["levels"]["3"][1]["cost"]
        self.assertTrue(any("drought/3/2" in e and "cost" in e for e in broken(no_cost)))

        def empty_stop(p):
            p["hazards"]["drought"]["levels"]["1"][0]["stop"] = " "
        self.assertTrue(any("شرط الإيقاف" in e for e in broken(empty_stop)))

        def bad_stop_level(p):
            p["hazards"]["drought"]["governance"]["stop_condition"]["below_level"] = 5
        self.assertTrue(any("below_level" in e for e in broken(bad_stop_level)))

    def test_no_value_is_estimated(self):
        """الكلفة وعدد المستفيدين ومصدر التمويل والتوقيعات تنتظر الجهات: لا أرقام مخترعة."""
        for acts in PROTO["hazards"]["drought"]["levels"].values():
            for a in acts:
                self.assertIsNone(a["cost"]["amount"])
                self.assertIsNone(a["beneficiaries"]["count"])
                self.assertIsNone(a["funding"]["source"])
        gov = PROTO["hazards"]["drought"]["governance"]
        self.assertTrue(all(s["signed"] is None for s in gov["signatories"]))
        self.assertIn("غير معتمدة", gov["status"])

    def test_pending_lists_owner_and_shrinks_when_filled(self):
        items = PR.pending(PROTO, "drought")
        self.assertTrue(all(owner in PROTO["agencies"] for _, owner in items))
        p = copy.deepcopy(PROTO)
        p["hazards"]["drought"]["levels"]["2"][1]["cost"]["amount"] = 1
        self.assertEqual(len(PR.pending(p, "drought")), len(items) - 1)
        # التمويل لا يُطلب لإجراء غير ممول
        self.assertFalse(any("1/1" in k and "funding" in k for k, _ in items))
        self.assertTrue(any("2/2" in k and "funding.source" in k for k, _ in items))

    def test_other_hazards_unchanged(self):
        """المرحلة D لا تمس بروتوكولات المخاطر الأخرى."""
        for hz, b in PROTO["hazards"].items():
            if hz != "drought":
                self.assertNotIn("governance", b)
                for acts in b["levels"].values():
                    for a in acts:
                        self.assertNotIn("cost", a)


class DeskExerciseTest(unittest.TestCase):
    def setUp(self):
        self.c = cfg()
        self.results = {r["id"]: r for r in EX.run_all(self.c)}

    def test_every_scenario_passes(self):
        for sid, r in self.results.items():
            bad = {k: v for k, v in r["checks"].items() if not v["pass"]}
            self.assertEqual(bad, {}, sid)

    def test_full_cycle_covers_every_raci_stage(self):
        """التحقق الميداني والإبلاغ عملان بشريان لا يمر بهما المحرك؛ يُغطيان في التمرين الحقيقي."""
        seen = {t["stage"] for t in self.results["full_cycle"]["timeline"]}
        for s in ("detect", "confirm", "activate", "finance", "monitor", "stand_down", "review"):
            self.assertIn(s, seen)

    def test_rejection_opens_no_warning_action(self):
        tl = self.results["rejection"]["timeline"]
        self.assertFalse(any(t["stage"] == "activate" and "م2" in t["event"] for t in tl))

    def test_unregistered_approver_is_ignored(self):
        r = self.results["unregistered_approver"]
        self.assertTrue(any("ex_unknown" in i for i in r["issues"]))
        self.assertFalse(any(t["stage"] == "activate" and "م2" in t["event"] for t in r["timeline"]))

    def test_gate_check_catches_a_broken_engine(self):
        """لو فُتحت الإجراءات دون موافقة لفشل فحص البوابة: الفحص ليس شكلياً."""
        with mock.patch.object(PR, "approved_level", lambda tasks, gid, hz, cur: cur):
            res = {r["id"]: r for r in EX.run_all(cfg())}
        self.assertFalse(res["no_decision"]["checks"]["بوابة الموافقة"]["pass"])

    def test_event_on_missing_task_fails_loudly(self):
        ex = EX.load()
        sc = copy.deepcopy(ex["scenarios"][0])
        sc["events"].insert(0, {"at": "2027-01-01T08:00", "report": {"level": 2, "action": 1, "status": "منفذ", "by": "x"}})
        with self.assertRaises(ValueError):
            EX.run(sc, self.c, frozenset(ex["approvers"]))

    def test_generated_sheet_is_current(self):
        want = desk_exercise.render(self.c, list(self.results.values()))
        self.assertEqual(desk_exercise.OUT.read_text("utf-8"), want,
                         "ورقة التمرين قديمة: شغّل python3 desk_exercise.py")


if __name__ == "__main__":
    unittest.main()
