"""يولّد وثيقتين من ملفات الإعداد نفسها، فتبقيان مطابقتين للمنظومة (الفجوتان ف-54 وف-23 في خطة التطوير):

- docs/MODEL_CARDS.md: بطاقة توثيق لكل نموذج خطر: ما يقيسه، والمؤشرات والمصادر، والمعايرة، ودرجة التحقق،
  وسجل العتبات وحالة اعتمادها، وأهداف الأداء، والحدود.
- docs/LICENCE_REGISTER.md: ترخيص كل مصدر بيانات، ومدى التأكد منه، وهل يدخل الحساب أو الإنذار.

    python3 model_cards.py            # يكتب الوثيقتين
    python3 model_cards.py --check    # يفشل إن كانت إحداهما قديمة
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = ROOT / "config"
OUT = {"cards": ROOT / "docs/MODEL_CARDS.md", "licences": ROOT / "docs/LICENCE_REGISTER.md"}
TYPE = {"monthly": "شهري آلي", "forecast": "توقع آلي", "manual": "بلاغات يدوية"}
GRADE = {"partial": "جزئي", "moderate": "متوسط", "weak": "ضعيف", "untested": "لم يُختبر", "context": "سياق فقط", "reports": "بلاغات"}


def j(name):
    return json.loads((CFG / name).read_text("utf-8"))


def cell(s):
    return str(s if s not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")


def inds(levels):
    out = []
    for lv in levels or []:
        for c in (lv.get("any") or []) + (lv.get("all") or []):
            if c.get("ind") and c["ind"] not in out:
                out.append(c["ind"])
    return out


def cards():
    H, conf, reg = j("hazards.json")["hazards"], j("hazard_confidence.json")["hazards"], j("indicator_registry.json").get("indicators", {})
    thr = j("threshold_register.json")["entries"]
    targets = j("verification_protocol.json").get("targets") or {}
    L = ["# بطاقات توثيق نماذج المخاطر", "",
         "مولَّدة من ملفات الإعداد بالأمر `python3 model_cards.py`، ولا تُعدَّل يدوياً.",
         "**كل العتبات مبدئية وغير معتمدة من أي جهة.** درجة التحقق ما قيس فعلاً، لا اعتماد.", ""]
    for hz, h in H.items():
        if hz == "health":
            continue
        c = conf.get(hz, {})
        ii = inds(h.get("levels"))
        srcs = list(dict.fromkeys(reg[i]["source"] for i in ii if reg.get(i, {}).get("source")))
        tr = [t for t in thr if t["hazard"] == hz]
        approved = sum(1 for t in tr if t.get("approval"))
        cal = h.get("calibration") or {}
        L += [f"## {h['name']} (`{hz}`)", "",
              "| البند | القيمة |", "|---|---|",
              f"| النوع | {cell(TYPE.get(h.get('type'), h.get('type')))}{'' if h.get('operational', True) else '، غير تشغيلي'} |",
              f"| المجال الزراعي | {cell('، '.join(h.get('agricultural_domain') or []))} |",
              f"| المؤشرات في قواعد المستوى | {cell('، '.join(f'`{i}`' for i in ii))} |",
              f"| المصادر | {cell('؛ '.join(srcs))} |",
              f"| المعايرة | {cell(cal.get('date', 'لم يُعاير'))}{'' if not cal.get('method') else ': ' + cell(cal['method'])} |",
              f"| درجة التحقق | {cell(GRADE.get(c.get('grade'), c.get('grade')))} |",
              f"| ملاحظة التحقق | {cell(c.get('note'))} |",
              f"| دليل التحقق | {cell(c.get('evidence'))} |",
              f"| العتبات في السجل | {len(tr)}، المعتمد منها {approved} |",
              f"| هدف أداء محدد | {'نعم' if any(t.get('pod_min') is not None and k.startswith(hz) for k, t in targets.items()) else 'لا'} |", ""]
        if tr:
            L += ["| العتبة | القيمة | التوصية |", "|---|---|---|"]
            L += [f"| `{t['id']}` | {cell(t['op'])} {cell(t['value'])} | {cell(t.get('recommendation'))} |" for t in tr]
            L.append("")
    L += ["## حدود عامة", "",
          "- الأرقام داخل عينة المعايرة ليست دقة تنبؤ، وفترة المناخ المرجعي (1991–2020) تتداخل مع فترات الاختبار.",
          "- لا يدخل نموذج ذكاء اصطناعي في حساب أي مستوى قبل تحقق مستقل منشور على بيانات عراقية.",
          "- تبقى صلاحية إصدار الإنذار الرسمي للجهات المخوّلة، ومخرجات المنظومة مدخلات لها."]
    return "\n".join(L) + "\n"


def licence_status(lic):
    t = str(lic or "")
    if not t or "غير محدد" in t:
        return "غير معروف"
    if "مقيد" in t:
        return "مقيد"
    if "يحتاج" in t or "تحقق" in t or "تأكيد" in t:
        return "يحتاج تحققاً"
    return "مذكور في المصدر"


def licences():
    S = j("source_registry.json")["sources"]
    L = ["# سجل تراخيص مصادر البيانات", "",
         "مولَّد من `config/source_registry.json` بالأمر `python3 model_cards.py`، ولا يُعدَّل يدوياً.", "",
         "- **مذكور في المصدر:** ترخيص صريح على صفحة المصدر.",
         "- **يحتاج تحققاً:** لا يُعاد نشر بياناته الأولية قبل التأكد.",
         "- **غير معروف أو مقيد:** لا يُستخدم إلا باتفاق.",
         "- **واجهة Open-Meteo المجانية:** للاستخدام غير التجاري فقط، فالخدمات التجريبية مجانية وغير تجارية (قرار المالك 2026-12-14).",
         "- **البيانات المشتقة التي تنتجها المنظومة:** بترخيص CC BY 4.0، ولا يشمل الترخيص المستثنى في `config/research.json`.", "",
         "| المصدر | المزوّد | الترخيص | الحالة | في الحساب | يُطلق إنذاراً |", "|---|---|---|---|---|---|"]
    for s in S:
        via = " (عبر Open-Meteo: غير تجاري)" if s["source_id"].startswith("om_") else ""
        L.append(f"| {cell(s['source_name'])} | {cell(s.get('provider'))} | {cell(s.get('license'))}{via} | {licence_status(s.get('license'))} | "
                 f"{'نعم' if s.get('used_in_pipeline') else 'لا'} | {'نعم' if s.get('alert_eligible') else 'لا'} |")
    counts = {}
    for s in S:
        counts[licence_status(s.get("license"))] = counts.get(licence_status(s.get("license")), 0) + 1
    L += ["", "**الملخص:** " + "، ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ".", "",
          "المنتجات الدولية في النشرة الشهرية (GIEWS وGEOGLAM وASAP وغيرها) تُلخَّص وتُنسب ولا تُنسخ، وترخيص كل منها مذكور في العدد نفسه (`config/outlook/`)."]
    return "\n".join(L) + "\n"


def main(argv):
    docs = {"cards": cards(), "licences": licences()}
    stale = [k for k, t in docs.items() if not OUT[k].exists() or OUT[k].read_text("utf-8") != t]
    if "--check" in argv:
        if stale:
            sys.exit("وثائق قديمة: شغّل python3 model_cards.py (" + "، ".join(OUT[k].name for k in stale) + ")")
        return
    for k, t in docs.items():
        OUT[k].write_text(t, "utf-8")
        print("written", OUT[k].relative_to(ROOT), len(t.splitlines()), "lines")


if __name__ == "__main__":
    main(sys.argv[1:])
