"""التمرين المكتبي لبروتوكول تجريبي (المرحلة D).

يمرّر سيناريو من config/desk_exercises.json عبر محرك المتابعة الفعلي (protocols.track وload_status)،
حدثاً بعد حدث، ويسجل خطاً زمنياً لكل مرحلة مع الجهة المحاسَبة من RACI، ثم يفحص:
  - بوابة الموافقة: لا إجراء لمستوى يحتاج تأكيداً قبل موافقة عضو مسجَّل.
  - الرفض: يسحب الإجراءات ولا يفتح غيرها.
  - المهل: قرار اللجنة وكل إجراء ضمن مهلته.
  - الإيقاف: عند تحقق شرط الإيقاف تُغلق مهام المستويات الأعلى.
المحاكاة تختبر المنطق والإعداد فقط؛ التمرين الحقيقي يُجرى مع الجهات بورقة التمرين نفسها.
"""
import csv
import json
import tempfile
from datetime import datetime
from pathlib import Path

from . import protocols as PR

ROOT = Path(__file__).resolve().parent.parent


def load(path=None):
    return json.loads(Path(path or ROOT / "config" / "desk_exercises.json").read_text("utf-8"))


def _t(s):
    return datetime.fromisoformat(s)


def _find(tasks, kind, level, index=None):
    """المهمة القائمة (غير المغلقة) من النوع والمستوى المطلوبين؛ index رقم الإجراء في المستوى."""
    for t in reversed(tasks):
        if t["kind"] != kind or t["level"] != level or t["closed"] is not None:
            continue
        if index is None or t["id"].split("-")[-2] == str(index):
            return t
    return None


def run(sc, cfg, approvers):
    """يشغّل سيناريو واحداً. يرجع (المهام، الخط الزمني، ملاحظات الجودة)."""
    proto = cfg["protocols"]
    hz = sc["hazard"]
    gov = proto["hazards"][hz]["governance"]
    raci, ag, names = gov["raci"], proto["agencies"], PR.stages(proto)
    gid, gname = sc["gov"]["id"], sc["gov"]["name"]
    tasks, rows, issues, timeline = [], [], [], []
    level, issued = 0, {}

    def log(at, stage, text, result=""):
        timeline.append({"at": at, "stage": stage, "stage_name": names[stage],
                         "accountable": ag[raci[stage]["A"]], "event": text, "result": result})

    with tempfile.TemporaryDirectory() as tmp:
        status_csv = Path(tmp) / "action_status.csv"
        for ev in sc["events"]:
            at = ev["at"]
            before = {t["id"] for t in tasks}
            if "level" in ev:
                prev, level = level, ev["level"]
                for lv in range(prev + 1, level + 1):
                    issued[lv] = at
                for lv in range(level + 1, 4):
                    issued.pop(lv, None)
                log(at, "detect", f"التشغيل الشهري: المستوى {level}")
            elif "decide" in ev or "report" in ev:
                d = ev.get("decide") or ev["report"]
                kind = "confirm" if "decide" in ev else "action"
                t = _find(tasks, kind, d["level"], d.get("action"))
                if t is None:
                    raise ValueError(f"{sc['id']} {at}: لا مهمة قائمة للحدث {ev}")
                rows.append({"task_id": t["id"], "status": d["status"], "date": at, "reporter": d["by"], "note": "تمرين"})
                with status_csv.open("w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=PR.STATUS_COLUMNS)
                    w.writeheader()
                    w.writerows(rows)
            updates, iss = PR.load_status([status_csv], approvers)
            issues += [i for i in iss if i not in issues]
            data = {"generated": at, "results": [{"id": gid, "name": gname, "hazards": {hz: {"level": level}}}]}
            tasks = PR.track(data, cfg, tasks, updates, now=_t(at))
            if "decide" in ev:
                d = ev["decide"]
                ok = t["status"] == d["status"]
                verdict = {PR.DONE: "موافقة", PR.FAILED: "رفض"}.get(d["status"], d["status"])
                log(at, "confirm", f"قرار المستوى {d['level']} من '{d['by']}': {verdict}",
                    "اعتُمد" if ok else "أُهمل: المُبلِّغ غير مسجَّل في اللجنة")
            elif "report" in ev:
                d = ev["report"]
                st = "finance" if t.get("finance") else "monitor"
                late = _t(at) > _t(t["due"])
                h = (_t(at) - _t(issued.get(t["level"], t["opened"]))).total_seconds() / 3600
                t["hours_from_issue"] = round(h, 1)
                log(at, st, f"{t['action']}: {d['status']}",
                    f"{'متأخر عن المهلة' if late else 'ضمن المهلة'}؛ {h:.0f} ساعة من صدور المستوى")
            new = [t for t in tasks if t["id"] not in before]
            for n in new:
                if n["kind"] == "confirm":
                    log(at, "confirm", f"فُتحت مهمة تأكيد المستوى {n['level']}", f"المهلة حتى {n['due']}")
                else:
                    log(at, "activate", f"فُتح إجراء م{n['level']}: {n['action']}", f"المهلة حتى {n['due']}")
            closed = [t for t in tasks if t["id"] in before and t["closed"] == at.replace(" ", "T")[:16]]
            if closed:
                stage = "stand_down" if "level" in ev else "monitor"
                why = {}
                for c in closed:
                    why[c["status"]] = why.get(c["status"], 0) + 1
                log(at, stage, f"أُغلقت {len(closed)} مهمة من المستويات {sorted({c['level'] for c in closed})}",
                    "، ".join(f"{k}: {v}" for k, v in why.items()))
            if ev.get("tick"):
                late = [t for t in tasks if t.get("overdue")]
                log(at, "monitor", "مرور الوقت دون حدث", f"{len(late)} مهمة متأخرة")
    if sc["events"]:
        log(sc["events"][-1]["at"], "review", "تقييم ما بعد التفعيل", "يُجرى مع الجهات؛ لا يُحاكى")
    return tasks, timeline, issues


def check(sc, cfg, tasks, issues):
    """فحوص السيناريو: {اسم الفحص: (ناجح، تفصيل)}."""
    proto = cfg["protocols"]
    sc_stop = proto["hazards"][sc["hazard"]]["governance"]["stop_condition"]
    exp = sc.get("expect", {})
    confirms = [t for t in tasks if t["kind"] == "confirm"]
    approved = sorted({t["level"] for t in confirms if t["status"] == PR.DONE})
    rejected = sorted({t["level"] for t in confirms if t["status"] == PR.FAILED})
    out = {}

    gate_bad = []
    for a in tasks:
        if a["kind"] == "action" and PR.confirm_hours(cfg, a["level"]):
            ok = any(c["level"] == a["level"] and c["status"] == PR.DONE and c.get("updated")
                     and _t(c["updated"]) <= _t(a["opened"]) for c in confirms)
            if not ok:
                gate_bad.append(a["id"])
    out["بوابة الموافقة"] = (not gate_bad, "لا إجراء قبل الموافقة" if not gate_bad else "، ".join(gate_bad))

    rej_bad = [a["id"] for a in tasks if a["kind"] == "action" and a["level"] in rejected and a["closed"] is None]
    out["الرفض يسحب الإجراءات"] = (not rej_bad, "لا إجراء مفتوح لمستوى مرفوض" if not rej_bad else "، ".join(rej_bad))

    late = []
    for t in tasks:
        when = t.get("done") or (t.get("updated") if t["kind"] == "confirm" and t["status"] == PR.FAILED else None)
        if when and _t(when) > _t(t["due"]):
            late.append(t["action"])
        if t.get("overdue"):
            late.append(t["action"] + " (لم يُنفذ)")
    on_time = not late
    out["المهل"] = (on_time == exp.get("all_on_time", True),
                   "كل القرارات والإجراءات ضمن المهل" if on_time else "متأخر: " + "، ".join(late))
    if "late_actions" in exp:
        out["عدد المتأخرات"] = (len(late) == exp["late_actions"], str(len(late)))

    last_level = next((e["level"] for e in reversed(sc["events"]) if "level" in e), 0)
    stopped = last_level < sc_stop["below_level"] and any(t["level"] >= sc_stop["below_level"] for t in tasks)
    high_open = [t["id"] for t in tasks if t["level"] >= sc_stop["below_level"] and t["closed"] is None]
    if stopped:
        out["الإيقاف"] = (not high_open, "أُغلقت كل مهام 'إنذار' فأعلى" if not high_open else "، ".join(high_open))
    out["تحقق الإيقاف كما هو متوقع"] = (stopped == exp.get("stand_down", False), "نعم" if stopped else "لا إيقاف")

    out["المستويات المعتمدة"] = (approved == exp.get("approved_levels", []), str(approved))
    out["المستويات المرفوضة"] = (rejected == exp.get("rejected_levels", []), str(rejected))
    if "overdue_confirm" in exp:
        od = any(c.get("overdue") for c in confirms)
        out["تأكيد متأخر مرصود"] = (od == exp["overdue_confirm"], "نعم" if od else "لا")
    if "quality_issue" in exp:
        q = any("غير مسجَّل" in i for i in issues)
        out["رفض هوية غير مسجَّلة"] = (q == exp["quality_issue"], "سُجلت ملاحظة جودة" if q else "لا ملاحظة")
    return out


def run_all(cfg, path=None):
    ex = load(path)
    approvers = frozenset(ex.get("approvers", []))
    results = []
    for sc in ex["scenarios"]:
        tasks, timeline, issues = run(sc, cfg, approvers)
        checks = check(sc, cfg, tasks, issues)
        results.append({"id": sc["id"], "name": sc["name"], "gov": sc["gov"]["name"], "timeline": timeline,
                        "checks": {k: {"pass": p, "detail": d} for k, (p, d) in checks.items()},
                        "pass": all(p for p, _ in checks.values()), "kpis": PR.kpis(tasks), "issues": issues})
    return results
