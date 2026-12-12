"""اختبارات المرحلة A: بوابة الموافقة، ودورة CAP، ونقص البيانات، وسقف الثقة، والمخاطر السياقية، وهوية الإدخال."""
import copy
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from agews import alerts as AL  # noqa: E402
from agews import manual, pipeline, report  # noqa: E402
from agews import protocols as PR  # noqa: E402
import test_scenarios as TS  # noqa: E402
from test_scenarios import CFG, GCFG, GOV, NOW, NS, TODAY, archive, forecast  # noqa: E402

REG = json.loads((ROOT / "config/indicator_registry.json").read_text("utf-8"))["indicators"]
PEOPLE = "reporter_id,organization,role,active_from,active_to\nE1,البيطرة,enter,2026-01-01,\nA1,البيطرة,approve,2026-01-01,\nOLD,البيطرة,enter,2025-01-01,2025-12-31\nB1,الزراعة,enter,2026-01-01,\nB1,الزراعة,approve,2026-01-01,\n"
HDR = "date,governorate_id,indicator,value,source,reporter,note,report_status,subject,district,area_ha,approved_by\n"


def day(level, when, hz="drought"):
    return {"generated": when, "results": [{"id": "ninawa", "name": "نينوى", "hazards": {hz: {"level": level}}}]}


def decide(tasks, status, level=2, when=datetime(2026, 12, 2, 8), who="لجنة"):
    tid = next(t["id"] for t in tasks if t["kind"] == "confirm" and t["level"] == level and t["closed"] is None)
    return {tid: {"status": status, "date": when, "reporter": who, "note": ""}}


def live(tasks, level=2, kind="action"):
    return [t for t in tasks if t["level"] == level and t["kind"] == kind and t["closed"] is None]


class Base(TS.Scenario):
    """تجهيز السيناريوهات دون إعادة تشغيل اختباراتها."""


for _n in [n for n in dir(TS.Scenario) if n.startswith("test")]:
    setattr(Base, _n, None)


class ApprovalGate(unittest.TestCase):
    def setUp(self):
        self.tasks = PR.track(day(2, "2026-12-01T08:00"), CFG, [], {})

    def test_level_two_opens_only_the_confirmation(self):
        self.assertEqual(len(live(self.tasks, kind="confirm")), 1)
        self.assertEqual(live(self.tasks), [])
        self.assertTrue(live(self.tasks, level=1))                      # المراقبة الداخلية لا تحتاج موافقة

    def test_approval_opens_actions_with_deadlines_from_the_approval_run(self):
        t = PR.track(day(2, "2026-12-02T09:00"), CFG, self.tasks, decide(self.tasks, PR.DONE))
        acts = live(t)
        self.assertEqual(len(acts), len(CFG["protocols"]["hazards"]["drought"]["levels"]["2"]))
        self.assertTrue(all(a["opened"] == "2026-12-02T09:00" for a in acts))
        n = len(t)
        self.assertEqual(len(PR.track(day(2, "2026-12-03T09:00"), CFG, t, {})), n)

    def test_rejection_opens_nothing_and_withdraws_what_was_open(self):
        t = PR.track(day(2, "2026-12-02T09:00"), CFG, self.tasks, decide(self.tasks, PR.DONE))
        t = PR.track(day(2, "2026-12-03T09:00"), CFG, t, decide(t, PR.FAILED, when=datetime(2026, 12, 3, 8)))
        self.assertEqual(live(t), [])
        self.assertTrue(any(x["status"] == PR.NOT_APPROVED for x in t if x["kind"] == "action"))
        self.assertEqual(live(PR.track(day(2, "2026-12-04T09:00"), CFG, t, {})), [])

    def test_tasks_opened_before_the_gate_existed_are_withdrawn(self):
        old = {**live(self.tasks, kind="confirm")[0], "id": "x-1", "kind": "action"}
        t = PR.track(day(2, "2026-12-02T09:00"), CFG, self.tasks + [old], {})
        self.assertEqual(old["status"], PR.NOT_APPROVED)
        self.assertEqual(live(t), [])

    def test_level_two_approval_does_not_cover_level_three(self):
        t = PR.track(day(3, "2026-12-02T09:00"), CFG, self.tasks, decide(self.tasks, PR.DONE))
        self.assertTrue(live(t, 2))
        self.assertEqual(live(t, 3), [])
        self.assertEqual(PR.approved_level(t, "ninawa", "drought", 3), 2)
        t = PR.track(day(3, "2026-12-03T09:00"), CFG, t, decide(t, PR.DONE, level=3))
        self.assertTrue(live(t, 3))
        self.assertEqual(PR.approved_level(t, "ninawa", "drought", 3), 3)

    def decision(self, *rows, approvers=frozenset({"C1"})):
        with tempfile.TemporaryDirectory() as d:
            PR.update(day(2, "2026-12-01T08:00"), CFG, [], store_dir=d)
            tid = json.loads((Path(d) / "action_tasks.json").read_text("utf-8"))
            tid = next(t["id"] for t in tid if t["kind"] == "confirm")
            s = Path(d) / "s.csv"
            s.write_text("task_id,status,date,reporter,note\n" + "".join(f"{tid},{st},2026-12-02,{who},\n" for st, who in rows), "utf-8")
            tasks, _, issues = PR.update(day(2, "2026-12-02T09:00"), CFG, [s], store_dir=d, approvers=approvers)
        return live(tasks), issues

    def test_only_a_registered_committee_member_decides(self):
        for who in ("", "facebook"):
            acts, issues = self.decision((PR.DONE, who))
            self.assertEqual(acts, [])
            self.assertEqual(len(issues), 1)
        self.assertTrue(self.decision((PR.DONE, "C1"))[0])
        self.assertTrue(self.decision((PR.DONE, "C1"), (PR.FAILED, "facebook"))[0])   # رفض مجهول لا يمحو الموافقة
        self.assertEqual(self.decision((PR.DONE, "C1"), approvers=frozenset())[0], [])  # لا سجل: لا أحد مخوّل


class CapLifecycle(Base):
    def step(self, n, tmin, decision=None):
        if tmin is None:
            for p in self.cache.glob(f"fc16_{GOV['id']}*"):
                p.unlink()
        else:
            self.put("fc16", forecast(TODAY, tmin))
        when = NOW + timedelta(days=n)
        paths = []
        if decision:
            tasks = json.loads((self.state / "action_tasks.json").read_text("utf-8"))
            rows = [f"{t['id']},{decision},{when - timedelta(hours=1)},لجنة," for t in tasks if t["kind"] == "confirm" and t["closed"] is None]
            p = self.state / "s.csv"
            p.write_text("task_id,status,date,reporter,note\n" + "\n".join(rows) + "\n", "utf-8")
            paths = [p]
        r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)
        data = {"generated": when.isoformat(timespec="minutes"), "results": [r], "today": TODAY.isoformat(), "demo": False}
        report.build(data, CFG, GCFG, self.site, status_paths=paths, store_dir=self.state, approvers={"لجنة"})
        roots = [ET.parse(f).getroot() for f in self.cap_files()]
        self.assertLessEqual(len(roots), 1)
        return roots[0] if roots else None

    @staticmethod
    def f(root, tag):
        e = root.find(f"c:{tag}", NS)
        return None if e is None else e.text

    def setUp(self):
        super().setUp()
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))

    def test_approve_update_cancel(self):
        self.assertIsNone(self.step(0, [-18.0]))                        # لا CAP قبل الموافقة
        a = self.step(1, [-18.0], PR.DONE)
        self.assertEqual((self.f(a, "msgType"), self.f(a, "references")), ("Alert", None))
        self.assertTrue(self.f(a, "sent").endswith("+03:00"))
        same = self.step(2, [-18.0])
        self.assertEqual((self.f(same, "identifier"), self.f(same, "sent")), (self.f(a, "identifier"), self.f(a, "sent")))
        u = self.step(3, [-8.0])
        self.assertEqual(self.f(u, "msgType"), "Update")
        self.assertNotEqual(self.f(u, "identifier"), self.f(a, "identifier"))
        self.assertEqual(self.f(u, "references"), ",".join(self.f(a, k) for k in ("sender", "identifier", "sent")))
        self.assertEqual(self.f(self.step(4, None), "identifier"), self.f(u, "identifier"))   # انقطاع البيانات لا يلغي الرسالة
        c = self.step(5, [3.0])
        self.assertEqual(self.f(c, "msgType"), "Cancel")
        self.assertEqual(c.findall(".//c:instruction", NS) + c.findall(".//c:parameter", NS), [])   # إلغاء بلا تعليمات تنفيذ
        self.assertIn(self.f(a, "identifier"), self.f(c, "references"))
        self.assertIn(self.f(u, "identifier"), self.f(c, "references"))
        self.assertIsNone(self.step(40, [3.0]))                         # بعد انتهاء صلاحية الأصل لا يبقى الإلغاء

    def test_rejection_after_approval_cancels(self):
        self.step(0, [-18.0])
        self.step(1, [-18.0], PR.DONE)
        self.assertEqual(self.f(self.step(2, [-18.0], PR.FAILED), "msgType"), "Cancel")

    def test_rejection_during_an_outage_cancels(self):
        self.step(0, [-18.0])
        self.step(1, [-18.0], PR.DONE)
        self.assertEqual(self.f(self.step(2, None, PR.FAILED), "msgType"), "Cancel")

    def test_governorate_left_out_of_a_run_keeps_its_message(self):
        self.step(0, [-18.0])
        a = self.step(1, [-18.0], PR.DONE)
        tasks = json.loads((self.state / "action_tasks.json").read_text("utf-8"))
        data = {"generated": (NOW + timedelta(days=2)).isoformat(timespec="minutes"), "results": [], "alerts": []}
        self.assertEqual(report.build_cap(data, CFG, self.site, tasks, self.state), [f"{self.f(a, 'identifier')}.xml"])

    def test_rejected_signal_never_reaches_cap(self):
        self.step(0, [-18.0])
        self.assertIsNone(self.step(1, [-18.0], PR.FAILED))
        self.assertIsNone(self.step(2, [-18.0]))

    def test_area_is_the_governorate_polygon_and_urgency_is_not_immediate(self):
        self.step(0, [-18.0])
        info = self.step(1, [-18.0], PR.DONE).find("c:info", NS)
        area = info.find("c:area", NS)
        self.assertIsNone(area.find("c:circle", NS))
        pts = area.find("c:polygon", NS).text.split()
        self.assertEqual(pts[0], pts[-1])
        self.assertGreaterEqual(len(pts), 4)
        self.assertTrue(all(34 < float(p.split(",")[0]) < 37 for p in pts))     # العرض أولاً
        self.assertEqual(info.find("c:urgency", NS).text, "Future")
        self.assertTrue(info.find("c:effective", NS).text.endswith("+03:00"))


class AlertRecord(unittest.TestCase):
    def test_record_says_which_level_is_approved(self):
        d = day(2, "2026-12-01T08:00")
        d["results"][0]["hazards"]["drought"]["evidence"] = []
        tasks = PR.track(d, CFG, [], {})
        with tempfile.TemporaryDirectory() as s:
            self.assertEqual(AL.build(d, CFG, REG, tasks, store_dir=s)[0]["approved_level"], 0)
            tasks = PR.track(d, CFG, tasks, decide(tasks, PR.DONE))
            self.assertEqual(AL.build(d, CFG, REG, tasks, store_dir=s)[0]["approved_level"], 2)

    def test_validity_does_not_move_within_the_day(self):
        h = CFG["hazards"]["drought"]
        a, b = (AL.valid_until("drought", h, datetime(2026, 12, 1, hr, 7), {}) for hr in (6, 18))
        self.assertEqual(a, b)                                          # وإلا صدر Update كل تشغيل بلا تغيّر


class MissingIsNotNormal(Base):
    def result(self, **gaps):
        fc = forecast(TODAY, [5.0] * 16)
        for k, idx in gaps.items():
            for i in idx:
                fc[k][i] = None
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", fc)
        return pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)

    def test_forecast_with_gaps_in_first_week_is_not_normal(self):
        for idx in (range(1, 16), [3]):
            r = self.result(temperature_2m_max=idx)
            for hz in ("heat", "livestock_heat"):
                self.assertIsNone(r["hazards"][hz]["level"], (hz, idx))
                self.assertTrue(r["hazards"][hz]["no_data"])
                self.assertTrue(any("ناقص" in x for x in r["hazards"][hz]["reasons"]))
                self.assertIn(hz, r["coverage"]["missing"])
            self.assertEqual(r["hazards"]["frost"]["level"], 0)         # الصغرى مكتملة

    def test_complete_first_week_is_enough(self):
        r = self.result(temperature_2m_max=[15], temperature_2m_min=[14, 15])
        self.assertEqual([r["hazards"][h]["level"] for h in ("heat", "frost", "livestock_heat")], [0, 0, 0])

    def test_short_dust_forecast_is_not_normal(self):
        self.result()
        t = [f"{TODAY + timedelta(days=d)}T{h:02d}:00" for d in range(4) for h in range(24)]
        self.put("dust", {"time": t, "dust": [20.0] * 24 + [None] * 72})
        r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)
        self.assertIsNone(r["hazards"]["dust"]["level"])
        self.put("dust", {"time": t, "dust": [20.0] * 96})
        r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)
        self.assertEqual(r["hazards"]["dust"]["level"], 0)

    def test_drought_without_rain_index_is_not_normal(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        with mock.patch.object(pipeline.I, "standardized_index", return_value={}), \
                mock.patch.object(pipeline.I, "river_monthly_q30_pct", return_value={f"{y}-{m:02d}": 50 for y in range(1991, 2028) for m in range(1, 13)}):
            r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)
        self.assertIsNone(r["hazards"]["drought"]["level"])
        self.assertTrue(r["hazards"]["drought"]["no_data"])


class ConfidenceCeiling(unittest.TestCase):
    H = {"level": 1, "chirps": {"month": "2026-11", "spi3": -1.4},
         "evidence": [{"level": 1, "met": True, "conditions": [{"ind": "spi3", "met": True}]}]}

    def test_standard_method_is_not_an_approved_threshold(self):
        c, why = AL.confidence(self.H, REG)
        self.assertEqual(c, "متوسطة")
        self.assertTrue(any("قبل اعتماد العتبات" in w for w in why))

    def test_high_needs_a_documented_approval(self):
        full = {"authority": "وزارة", "date": "2027-01-01", "reference": "كتاب 1"}
        self.assertEqual(AL.confidence(self.H, REG, full)[0], "عالية")
        self.assertEqual(AL.confidence(self.H, REG, {**full, "reference": ""})[0], "متوسطة")
        self.assertFalse(any(h.get("thresholds_approval") for h in CFG["hazards"].values()))   # لا اعتماد مسجل اليوم


class ContextOnly(Base):
    def test_flood_is_context_and_never_alerts(self):
        gov = {**GOV, "river_point": [35.5, 44.4], "river": "الزاب"}
        self.put("river", {"time": ["2027-01-10"], "river_discharge": [1.0]})
        high = {"flood_ratio_p95": 3, "flood_ratio_p99": 3, "flood_ratio_rp5": 3, "_q": {}}
        with mock.patch.object(pipeline.I, "flood_indicators", return_value=high), \
                mock.patch.object(pipeline.I, "river_series", return_value=[]):
            r = pipeline.run_governorate(gov, CFG, {}, offline=True, today=TODAY)
        f = r["hazards"]["flood"]
        self.assertIsNone(f["level"])
        self.assertTrue(f["context_only"])
        self.assertFalse(f.get("no_data"))
        self.assertEqual(f["context_level"], 3)
        self.assertIsNone(r["overall"])
        self.assertIn("flood", r["coverage"]["context"])
        self.assertNotIn("flood", r["coverage"]["missing"])

    def test_flowering_frost_is_neither_alert_nor_all_clear(self):
        spring = date(2027, 4, 10)
        self.put("archive_era5land", archive(spring - timedelta(days=5)))
        for tmin in (-4.0, 8.0):
            self.put("fc16", forecast(spring, [tmin] * 16))
            r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=spring)["hazards"]["frost"]
            self.assertIsNone(r["level"], tmin)
            self.assertTrue(r["context_only"])
            self.assertEqual(r["indicators"]["tmin_fc_min_spring"], tmin)

    def test_hazard_turned_into_context_closes_its_old_tasks(self):
        tasks = PR.track(day(2, "2026-12-01T08:00", "flood"), CFG, [], {})
        now = day(None, "2026-12-02T08:00", "flood")
        now["results"][0]["hazards"]["flood"]["context_only"] = True
        self.assertTrue(all(t["closed"] for t in PR.track(now, CFG, tasks, {})))


class ManualIdentity(unittest.TestCase):
    def load(self, *rows, people=PEOPLE, folder="inputs"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / folder / "o.csv"
            p.parent.mkdir()
            p.write_text(HDR + "\n".join(rows) + "\n", "utf-8")
            q = Path(d) / "reporters.csv"
            q.write_text(people, "utf-8")
            return manual.load([p], {"kirkuk"}, set(CFG["indicators"]), CFG["manual_validity_days"], today=TODAY,
                               reporters=manual.load_reporters(q, TODAY))[:2]

    @staticmethod
    def row(v=3, who="E1", ok="A1", ind="animal_disease_level", ago=1, st="confirmed", src="البيطرة"):
        return f"{TODAY - timedelta(days=ago)},kirkuk,{ind},{v},{src},{who},,{st},FMD,,,{ok}"

    def level(self, man, hz="animal_disease"):
        with mock.patch.object(pipeline.S, "cached_only", return_value=None):
            h = pipeline.run_governorate(GOV, CFG, man, offline=True, today=TODAY)["hazards"][hz]
        return h["level"]

    def test_unknown_or_expired_identity_is_refused_with_reason(self):
        for who in ("facebook", "", "OLD"):
            man, issues = self.load(self.row(who=who, src="facebook"))
            self.assertEqual(man, {}, who)
            self.assertEqual(len(issues), 1)
        self.assertEqual(self.load(self.row(), people="")[0], {})       # لا سجل: لا أحد مخوّل

    def test_report_needs_a_second_person(self):
        man, issues = self.load(self.row())
        self.assertEqual((self.level(man), issues), (3, []))
        for ok, who in (("", "E1"), ("E1", "E1"), ("nobody", "E1"), ("B1", "B1")):
            man, issues = self.load(self.row(ok=ok, who=who))
            self.assertEqual(self.level(man), 1, ok)                    # تبقى الإشارة ظاهرة مراقبةً، بلا إنذار
            self.assertTrue(man["kirkuk", "animal_disease_level"]["pending"])
            self.assertEqual(len(issues), 1)

    def test_pending_salinity_is_capped_too(self):
        man, _ = self.load(self.row(45, ok="", ind="ec_dsm", st=""))
        self.assertEqual(self.level(man, "salinity"), 1)

    def test_pending_report_does_not_replace_an_approved_one(self):
        man, _ = self.load(self.row(2, ago=5), self.row(0, ago=1, ok=""))
        self.assertEqual(man["kirkuk", "animal_disease_level"]["value"], 2)

    def test_pending_drought_input_is_left_out(self):
        for ind, v in (("vhi", 0.1), ("reservoir_pct", 5)):
            man, issues = self.load(self.row(v, ok="", ind=ind, st=""))
            self.assertEqual(man, {}, ind)
            self.assertEqual(len(issues), 1)

    def test_conflict_is_reported_and_the_worse_value_kept(self):
        for a, b in ((3, 1), (1, 3)):
            man, issues = self.load(self.row(a), self.row(b))
            self.assertEqual(man["kirkuk", "animal_disease_level"]["value"], 3)
            self.assertTrue(any("تعارض" in i for i in issues))
        man, _ = self.load(self.row(.1, ind="vhi", st=""), self.row(.6, ind="vhi", st=""))
        self.assertEqual(man["kirkuk", "vhi"]["value"], .1)

    def test_fractional_grade_automatic_indicator_and_expired_row_are_explained(self):
        for r in (self.row(2.5), self.row(5, ind="sm_pct", st=""), self.row(ago=200)):
            man, issues = self.load(r)
            self.assertEqual(man, {})
            self.assertEqual(len(issues), 1, r)

    def test_record_keeps_who_entered_and_who_approved(self):
        rec = self.load(self.row())[0]["kirkuk", "animal_disease_level"]
        self.assertEqual((rec["reporter"], rec["approved_by"]), ("E1", "A1"))

    def test_connector_files_carry_the_connector_identity(self):
        man, issues = self.load(self.row(who="connector:moe", ok=""), folder="connectors")
        self.assertEqual((self.level(man), issues), (3, []))
        self.assertEqual(self.load(self.row(who="connector:moe", ok=""))[0], {})   # الاسم وحده خارج مجلد الموصلات لا يكفي


if __name__ == "__main__":
    unittest.main()
