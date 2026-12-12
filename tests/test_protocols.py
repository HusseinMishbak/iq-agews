"""اختبارات بروتوكولات الإجراء ومتابعة تنفيذها."""
import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import protocols as PR  # noqa: E402

CFG = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))


def cfg():
    return PR.attach(copy.deepcopy(CFG))


def data(level, when="2026-12-01T08:00", hz="drought"):
    return {"generated": when, "results": [
        {"id": "ninawa", "name": "نينوى", "hazards": {hz: {"level": level}}}]}


def opened(level, c):
    """مهام المستوى بعد موافقة لجنة التفعيل على كل مستوياته في اليوم نفسه."""
    tasks = PR.track(data(level), c, [], {})
    yes = {t["id"]: {"status": PR.DONE, "date": datetime(2026, 12, 1, 8), "reporter": "لجنة", "note": ""} for t in tasks if t["kind"] == "confirm"}
    return PR.track(data(level), c, tasks, yes)


class ProtocolConfigTest(unittest.TestCase):
    def test_shipped_config_is_valid_and_covers_every_hazard(self):
        proto = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))
        self.assertEqual(PR.validate(proto, PR.operational(CFG)), [])

    def test_no_protocol_for_archived_human_health(self):
        proto = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))
        self.assertNotIn("health", PR.operational(CFG))
        self.assertNotIn("health", proto["hazards"])
        c = cfg()
        data = {"generated": "2026-12-01T08:00", "results": [{"id": "basra", "name": "البصرة", "hazards": {"health": {"level": 3}}}]}
        self.assertEqual(PR.track(data, c, [], {}), [])

    def test_attach_derives_legacy_action_text(self):
        c = cfg()
        self.assertIn("protocols", c)
        self.assertEqual(c["actions"]["drought"]["2"][0], c["protocols"]["hazards"]["drought"]["levels"]["2"][0]["do"])

    def test_validation_catches_unknown_agency_and_bad_deadline(self):
        proto = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))
        proto["hazards"]["heat"]["levels"]["1"][0]["lead"] = "nobody"
        proto["hazards"]["dust"]["levels"]["2"][0]["within_hours"] = 0
        del proto["hazards"]["flood"]
        errs = PR.validate(proto, PR.operational(CFG))
        self.assertTrue(any("nobody" in e for e in errs))
        self.assertTrue(any("dust/2/1" in e for e in errs))
        self.assertTrue(any("flood" in e for e in errs))

    def test_instruction_names_lead_agency_and_deadline(self):
        c = cfg()
        txt = PR.instruction_text(c, "flood", 3)
        self.assertIn("المركز الوطني لإدارة الأزمات والكوارث", txt)
        self.assertIn("خلال 12 ساعة", txt)


class TrackingTest(unittest.TestCase):
    def test_levels_are_cumulative_and_confirmation_task_opens(self):
        c = cfg()
        tasks = opened(3, c)
        levels = sorted({t["level"] for t in tasks})
        self.assertEqual(levels, [1, 2, 3])
        confirms = [t for t in tasks if t["kind"] == "confirm"]
        self.assertEqual(sorted(t["level"] for t in confirms), [2, 3])
        n_actions = sum(len(c["protocols"]["hazards"]["drought"]["levels"][str(l)]) for l in (1, 2, 3))
        self.assertEqual(len(tasks), n_actions + 2)
        c3 = next(t for t in confirms if t["level"] == 3)
        self.assertEqual(c3["due"], "2026-12-02T08:00")      # 24 ساعة

    def test_rerun_at_same_level_does_not_duplicate(self):
        c = cfg()
        tasks = PR.track(data(2), c, [], {})
        n = len(tasks)
        tasks = PR.track(data(2, "2026-12-02T08:00"), c, tasks, {})
        self.assertEqual(len(tasks), n)

    def test_drop_cancels_higher_level_tasks_and_keeps_lower(self):
        c = cfg()
        tasks = opened(3, c)
        tasks = PR.track(data(1, "2026-12-03T08:00"), c, tasks, {})
        hi = [t for t in tasks if t["level"] >= 2 and t["kind"] == "action"]
        self.assertTrue(hi and all(t["closed"] for t in tasks if t["level"] >= 2))
        lo = [t for t in tasks if t["level"] == 1]
        self.assertTrue(all(t["closed"] and t["status"] == PR.CANCELLED for t in hi))
        self.assertTrue(all(t["closed"] is None for t in lo))
        # عودة الارتفاع تفتح دورة جديدة لمستوى إنذار
        before = len(tasks)
        tasks = PR.track(data(2, "2026-12-05T08:00"), c, tasks, {})
        self.assertGreater(len(tasks), before)

    def test_status_updates_overdue_and_kpis(self):
        c = cfg()
        tasks = PR.track(data(1), c, [], {})          # إجراءا الجفاف مراقبة: مهلة 168 ساعة
        t1, t2 = tasks
        upd = {t1["id"]: {"status": PR.DONE, "date": datetime(2026, 12, 3, 8), "reporter": "x", "note": ""}}
        tasks = PR.track(data(1, "2026-12-10T08:00"), c, tasks, upd)
        self.assertEqual(t1["status"], PR.DONE)
        self.assertFalse(t1["overdue"])
        self.assertTrue(t2["overdue"])                # مفتوح بعد 9 أيام
        k = PR.kpis(tasks)
        self.assertEqual((k["done"], k["overdue"], k["on_time_pct"], k["median_hours_to_done"]), (1, 1, 100.0, 48.0))

    def test_status_csv_rejects_bad_rows_and_keeps_latest(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "action_status.csv"
            p.write_text("task_id,status,date,reporter,note\n"
                         "# تعليق,,,,\n"
                         "A,جارٍ,2026-12-02,م,\n"
                         "A,منفذ,2026-12-04 10:00,م,تم\n"
                         "B,مكتمل,2026-12-04,م,\n"
                         "C,منفذ,أمس,م,\n", "utf-8")
            upd, issues = PR.load_status([p])
        self.assertEqual(upd["A"]["status"], PR.DONE)
        self.assertEqual(upd["A"]["note"], "تم")
        self.assertNotIn("B", upd)
        self.assertEqual(len(issues), 2)

    def test_update_persists_and_flags_unknown_ids(self):
        c = cfg()
        with tempfile.TemporaryDirectory() as d:
            sp = Path(d) / "s.csv"
            sp.write_text("task_id,status,date,reporter,note\nZZZ,منفذ,2026-12-02,م,\n", "utf-8")
            tasks, k, issues = PR.update(data(2), c, [sp], store_dir=d)
            self.assertTrue((Path(d) / "action_tasks.json").exists())
            self.assertEqual(k["total"], len(tasks))
            self.assertTrue(any("ZZZ" in i for i in issues))
            demo = {**data(2), "demo": True}
            PR.update(demo, c, [], store_dir=d)
            self.assertTrue((Path(d) / "action_tasks_demo.json").exists())


if __name__ == "__main__":
    unittest.main()
