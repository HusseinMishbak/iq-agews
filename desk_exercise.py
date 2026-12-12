"""التمرين المكتبي لبروتوكول الجفاف التجريبي (المرحلة D).

    python3 desk_exercise.py            # يحاكي السيناريوهات ويكتب ورقة التمرين والنتائج
    python3 desk_exercise.py --check    # يفشل (رمز 1) إن فشل أي فحص، دون كتابة

المخرج docs/exercises/drought-desk-exercise.md: مصفوفة RACI، وما ينتظر الجهات، وشرط الإيقاف،
ولكل سيناريو خط زمني بعمودين فارغين للتمرين الحقيقي مع الجهات، ونتيجة المحاكاة.
"""
import argparse
import json
import sys
from pathlib import Path

from agews import exercise as EX
from agews import protocols as PR

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "exercises" / "drought-desk-exercise.md"
HZ = "drought"


def render(cfg, results):
    proto = cfg["protocols"]
    ag, gov = proto["agencies"], proto["hazards"][HZ]["governance"]
    names = PR.stages(proto)
    L = ["# التمرين المكتبي: بروتوكول الجفاف التجريبي", "",
         f"ملف مولَّد بالأمر `python3 desk_exercise.py`. لا يُعدَّل يدوياً. حالة البروتوكول: **{gov['status']}**.", "",
         "المحافظات والتواريخ افتراضية للتمرين. عمود \"المحاكاة\" نتيجة تشغيل محرك المتابعة الفعلي.",
         "العمودان \"الوقت الفعلي\" و\"ملاحظات الجهة\" يُملآن في التمرين الحقيقي مع الجهات.", "",
         "## 1. مصفوفة المسؤوليات (RACI)", "",
         "R ينفذ، وA يُحاسَب (جهة واحدة)، وC يُستشار، وI يُبلَّغ.", "",
         "| المرحلة | R | A | C | I |", "|---|---|---|---|---|"]
    j = lambda ids: "، ".join(ag[i] for i in ids) or "—"
    for s, n in names.items():
        r = gov["raci"][s]
        L.append(f"| {n} | {j(r['R'])} | **{ag[r['A']]}** | {j(r.get('C', []))} | {j(r.get('I', []))} |")
    sc = gov["stop_condition"]
    L += ["", "## 2. شرط الإيقاف", "", sc["text"], "", f"قرار معلّق: {sc['pending_decision']}", "",
          "## 3. الإجراءات وحقول الحوكمة", "",
          "| المستوى | الإجراء | القائد | المهلة (ساعة) | ممول | المستفيدون | الكلفة | شرط إيقاف الإجراء |",
          "|---|---|---|---|---|---|---|---|"]
    for lv, acts in proto["hazards"][HZ]["levels"].items():
        for a in acts:
            cost = a["cost"]["amount"] if a["cost"]["amount"] is not None else "ينتظر الجهة"
            L.append(f"| {lv} | {a['do']} | {ag[a['lead']]} | {a['within_hours']} | {'نعم' if a.get('finance') else 'لا'} "
                     f"| {a['beneficiaries']['target']} | {cost} | {a['stop']} |")
    pend = PR.pending(proto, HZ)
    by = {}
    for _, owner in pend:
        by[owner] = by.get(owner, 0) + 1
    L += ["", f"## 4. ما ينتظر الجهات ({len(pend)} بنداً)", "",
          "لا يُملأ أي بند تقديراً. البروتوكول لا يُعرض للتوقيع النهائي قبل اكتمال الكلفة والتمويل للإجراءات الممولة.", "",
          "| الجهة | عدد البنود |", "|---|---|"]
    L += [f"| {ag[o]} | {n} |" for o, n in sorted(by.items(), key=lambda x: -x[1])]
    L += ["", "## 5. السيناريوهات", ""]
    for r in results:
        L += [f"### {r['name']} ({r['gov']})", "", f"النتيجة: **{'ناجح' if r['pass'] else 'فاشل'}**", "",
              "| الوقت | المرحلة | الحدث | المحاسَب | المحاكاة | الوقت الفعلي | ملاحظات الجهة |",
              "|---|---|---|---|---|---|---|"]
        for t in r["timeline"]:
            L.append(f"| {t['at'].replace('T', ' ')} | {t['stage_name']} | {t['event']} | {t['accountable']} | {t['result']} | | |")
        L += ["", "| الفحص | النتيجة | التفصيل |", "|---|---|---|"]
        L += [f"| {k} | {'✓' if v['pass'] else '✗'} | {v['detail']} |" for k, v in r["checks"].items()]
        k = r["kpis"]
        L += ["", f"المهام: {k['total']}، المنفذة: {k['done']}، في الموعد: "
              f"{k['on_time_pct'] if k['on_time_pct'] is not None else '—'}%، المتأخرة القائمة: {k['overdue']}.", ""]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="فحص فقط دون كتابة")
    a = ap.parse_args(argv)
    cfg = PR.attach(json.loads((ROOT / "config" / "hazards.json").read_text("utf-8")))
    results = EX.run_all(cfg)
    for r in results:
        bad = [k for k, v in r["checks"].items() if not v["pass"]]
        print(f"{'✓' if r['pass'] else '✗'} {r['name']}" + (f" — فشل: {'، '.join(bad)}" if bad else ""))
    if not a.check:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(render(cfg, results), "utf-8")
        print(f"كُتب: {OUT.relative_to(ROOT)}")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
