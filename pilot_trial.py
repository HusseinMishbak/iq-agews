"""تجربة الظل للجفاف (المرحلة E).

    python3 pilot_trial.py status               # حالة السجل والسلسلة والملاحظات والمعايير
    python3 pilot_trial.py evaluate             # تقييم ما بعد الموسم إلى data/pilot/<id>-evaluation.md
    python3 pilot_trial.py lock --by "<الاسم>"   # قفل المعايير بعد اتفاق الجهات (قرار بشري)

السجل نفسه يُكتب من run.py في كل تشغيل.
"""
import argparse
import json
import sys
from pathlib import Path

from agews import pilot as P

ROOT = Path(__file__).resolve().parent
CFG = ROOT / "config" / "pilot_trial.json"
OBS = ROOT / "inputs" / "field_observations.csv"
FEEDBACK = ROOT / "inputs" / "pilot_feedback.csv"
TASKS = ROOT / "data" / "action_tasks.json"


def context():
    trial = P.load(CFG)
    gcfg = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))
    proto = json.loads((ROOT / "config" / "protocols.json").read_text("utf-8"))
    names = {g["id"]: g["name"] for g in gcfg["governorates"]}
    errs = P.validate(trial, set(names), proto)
    return trial, names, errs


def status(trial, names):
    ok, n, err = P.verify(P.log_path(trial))
    obs, issues, seen = P.load_observations(OBS, trial)
    locked = (trial.get("lock") or {}).get("sha256")
    print(f"التجربة {trial['id']}: {trial['hazard']} في {'، '.join(names[g] for g in trial['governorates'])}")
    print(f"سجل الظل: {n} سجل، السلسلة {'سليمة' if ok else 'تالفة: ' + err}")
    print(f"الملاحظات الميدانية: {len(obs)} صالحة، {seen} مستبعدة (رأى المرشد الإنذار)، {len(issues)} ملاحظة جودة")
    for i in issues:
        print("  ! " + i)
    pend = [k for k in P.CRITERIA if trial["criteria"].get(k) is None]
    print("المعايير: " + ("مقفلة في " + trial["lock"]["locked_on"] if locked
                          else f"غير مقفلة؛ تنتظر {', '.join(pend) or 'القفل'}"))
    return 0 if ok else 1


def render(trial, names, res, nobs, seen, fb, comments):
    nm = lambda k: f"{names[k[0]]} {k[1]}"
    locked = bool((trial.get("lock") or {}).get("sha256"))
    L = [f"# تقييم تجربة الظل: {trial['id']}", "",
         "ملف مولَّد بالأمر `python3 pilot_trial.py evaluate`.", "",
         "**" + ("المعايير مقفلة في " + trial["lock"]["locked_on"] if locked
                 else "المعايير غير مقفلة: النتائج استكشافية ولا يُحكم بها") + "**", "",
         f"- أشهر صدر لها مستوى: {res['issued_months']}، منها بإنذار: {res['warned_months']}، وبمستوى مجهول: {len(res['unknown_level_months'])}",
         f"- ملاحظات ميدانية صالحة: {nobs}، ومستبعدة لأن المرشد رأى الإنذار: {seen}",
         f"- أحداث ملاحظة: {res['events']}؛ التُقط منها {len(res['detected'])}، وفات {len(res['missed'])}",
         f"- إنذارات: صادقة {len(res['hits'])}، وكاذبة {len(res['false_alarms'])}، وبلا ملاحظات تحكم عليها {len(res['unevaluable'])}",
         "", "| المقياس | القيمة | المعيار | الحكم |", "|---|---|---|---|"]
    vals = {"pod_min": res["pod"], "far_max": res["far"], "min_lead_days": res["median_lead_days"],
            "max_approval_hours": res["median_approval_hours"]}
    labels = {"pod_min": "POD", "far_max": "FAR", "min_lead_days": "وسيط المهلة (يوم)",
              "max_approval_hours": "وسيط زمن الموافقة (ساعة)"}
    for k in P.CRITERIA:
        ok, why = res["verdict"][k]
        v = vals[k] if vals[k] is not None else "—"
        t = trial["criteria"].get(k)
        L.append(f"| {labels[k]} | {v} | {t if t is not None else 'ينتظر الجهة'} | {'✓' if ok else '✗' if ok is False else why} |")
    for title, key in (("الأحداث الفائتة", "missed"), ("الإنذارات الكاذبة", "false_alarms"), ("بلا ملاحظات", "unevaluable")):
        if res[key]:
            L += ["", f"**{title}:** " + "، ".join(nm(k) for k in res[key])]
    L += ["", "## تقييم الجهات (1–5)", "", "| السؤال | الردود | المتوسط |", "|---|---|---|"]
    for k, lab in (("useful", "مفيد"), ("timely", "في وقته"), ("clear", "واضح")):
        L.append(f"| {lab} | {fb[k]['n']} | {fb[k]['mean'] if fb[k]['mean'] is not None else '—'} |")
    g = fb.get("groups") or {}
    if any(g.values()):
        L += ["", "**الردود حسب الفئة (اختياري):** " + "، ".join(f"{lab} {g.get(k, 0)}" for k, lab in
              (("women", "نساء"), ("men", "رجال"), ("mixed", "مختلط"), ("unspecified", "غير محدد")))]
    if comments:
        L += ["", "### تعليقات", ""] + [f"- {c}" for c in comments]
    return "\n".join(L) + "\n"


def evaluate(trial, names):
    ok, _, err = P.verify(P.log_path(trial))
    if not ok:
        print(f"سجل الظل تالف: {err}. لا تقييم.")
        return 1
    obs, issues, seen = P.load_observations(OBS, trial)
    tasks = json.loads(TASKS.read_text("utf-8")) if TASKS.exists() else []
    res = P.evaluate(trial, P.read_log(P.log_path(trial)), obs, tasks)
    fb, comments = P.load_feedback(FEEDBACK, trial)
    out = P.log_path(trial).with_name(f"{trial['id']}-evaluation.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(trial, names, res, len(obs), seen, fb, comments), "utf-8")
    print(f"كُتب: {out.relative_to(ROOT)}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("evaluate")
    lk = sub.add_parser("lock")
    lk.add_argument("--by", required=True, help="اسم من يقفل، باسم الجهات الموافقة")
    a = ap.parse_args(argv)
    trial, names, errs = context()
    if errs:
        print("config/pilot_trial.json غير صالح: " + "؛ ".join(errs))
        return 1
    if a.cmd == "status":
        return status(trial, names)
    if a.cmd == "evaluate":
        return evaluate(trial, names)
    try:
        P.lock(trial, a.by)
    except ValueError as e:
        print(e)
        return 1
    CFG.write_text(json.dumps(trial, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"قُفلت المعايير: {trial['lock']['sha256'][:16]}…")
    return 0


if __name__ == "__main__":
    sys.exit(main())
