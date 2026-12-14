"""يولّد دليل تشغيل البروتوكولات من config/protocols.json بالعربية والإنجليزية.

الدليل مسودة غير معتمدة مثل مصدره، ولا يُعدَّل يدوياً: عدّل protocols.json ثم أعد التوليد.
الترجمة الإنجليزية تأتي من _data في agews/assets/i18n/en.json، وهو ما تستخدمه الواجهة نفسها.

    python3 protocols_guide.py            # يكتب docs/PROTOCOLS_GUIDE.md وdocs/PROTOCOLS_GUIDE.en.md
    python3 protocols_guide.py --check    # يفشل إن كان أحد الدليلين قديماً
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = {"ar": ROOT / "docs/PROTOCOLS_GUIDE.md", "en": ROOT / "docs/PROTOCOLS_GUIDE.en.md"}

L = {
    "ar": {
        "title": "دليل تشغيل بروتوكولات الإجراء",
        "status": "الحالة",
        "generated": "مولَّد من `config/protocols.json` بالأمر `python3 protocols_guide.py`. لا يُعدَّل يدوياً.",
        "other": "[English](PROTOCOLS_GUIDE.en.md)",
        "rules": "قواعد عامة",
        "r1": "مستوى \"إنذار\" فأعلى لا يصبح رسمياً إلا بتأكيد {lead} خلال {h2} ساعة لـ\"إنذار\" و{h3} ساعة لـ\"تنبيه\". والرفض يسحب الإجراءات المفتوحة.",
        "r2": "المستويات تراكمية: عند \"تنبيه\" تُفتح إجراءات \"مراقبة\" و\"إنذار\" إن لم تكن مفتوحة.",
        "r3": "المهلة تُحسب بالساعات من صدور المستوى.",
        "r4": "الإجراء الذي يحتاج تمويلاً لا يُنفَّذ إلا بتمويل متفق عليه مسبقاً. ولم يُتفق بعد على أي مصدر تمويل.",
        "level": {"1": "مراقبة", "2": "إنذار", "3": "تنبيه"},
        "lvl": "مستوى {n}",
        "cols": ["الإجراء", "الجهة القائدة", "الجهات الداعمة", "المهلة (ساعة)", "يحتاج تمويلاً", "متى يُعدّ منجزاً"],
        "fund_yes": "نعم، والمصدر غير محدد",
        "fund_src": "نعم: {s}",
        "no": "لا",
        "after": "بعد انتهاء الخطر",
        "raci": "مصفوفة المسؤوليات (RACI)",
        "raci_note": "R ينفّذ، وA جهة واحدة تُحاسَب، وC تُستشار، وI تُبلَّغ.",
        "stage": "المرحلة",
        "agencies": "الجهات",
        "sep": "، ",
    },
    "en": {
        "title": "Action protocols: operating guide",
        "status": "Status",
        "generated": "Generated from `config/protocols.json` by `python3 protocols_guide.py`. Do not edit by hand.",
        "other": "[العربية](PROTOCOLS_GUIDE.md)",
        "rules": "General rules",
        "r1": "A \"Warning\" level or higher becomes official only when {lead} confirms it within {h2} hours for \"Warning\" and {h3} hours for \"Alert\". Rejection withdraws the open actions.",
        "r2": "Levels are cumulative: at \"Alert\", the \"Watch\" and \"Warning\" actions open too if they are not already open.",
        "r3": "Deadlines are counted in hours from the time the level is issued.",
        "r4": "An action that needs funding runs only with pre-arranged financing. No funding source has been agreed yet.",
        "level": {"1": "Watch", "2": "Warning", "3": "Alert"},
        "lvl": "{n} level",
        "cols": ["Action", "Lead", "Support", "Deadline (hours)", "Needs funding", "Done when"],
        "fund_yes": "Yes, source not set",
        "fund_src": "Yes: {s}",
        "no": "No",
        "after": "After the hazard ends",
        "raci": "Responsibility matrix (RACI)",
        "raci_note": "R carries out, A is the one accountable agency, C is consulted, I is informed.",
        "stage": "Stage",
        "agencies": "Agencies",
        "sep": ", ",
    },
}


def load():
    P = json.loads((ROOT / "config/protocols.json").read_text("utf-8"))
    H = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]
    EN = json.loads((ROOT / "agews/assets/i18n/en.json").read_text("utf-8")).get("_data", {})
    return P, H, EN


def untranslated():
    """نصوص البروتوكول التي لا ترجمة إنجليزية لها (يجب أن تكون فارغة)."""
    P, H, EN = load()
    seen = set()
    render("en", P, H, EN, seen)
    return sorted(s for s in seen if s not in EN)


def render(lang, P=None, H=None, EN=None, seen=None):
    if P is None:
        P, H, EN = load()
    S = L[lang]

    def tr(s):
        if s is None or s == "":
            return s
        if seen is not None:
            seen.add(s)
        return s if lang == "ar" else EN.get(s, s)

    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    name = lambda a: tr(P["agencies"].get(a, a))

    def hz_name(hz):
        n = (H.get(hz) or {}).get("name") or hz
        return tr(n.get("ar") if isinstance(n, dict) else n)

    act = P["activation"]
    h = act["confirm_within_hours"]
    out = [f"# {S['title']}", "", S["other"], "",
           f"**{S['status']}: {tr(P['status'])}.** {S['generated']}", "",
           f"## {S['rules']}", "",
           "- " + S["r1"].format(lead=name(act["lead"]), h2=h["2"], h3=h["3"]),
           "- " + S["r2"], "- " + S["r3"], "- " + S["r4"], ""]
    stages = {k: v for k, v in (P.get("raci_stages") or {}).items() if not k.startswith("_")}
    for hz, spec in P["hazards"].items():
        out += [f"## {hz_name(hz)}", ""]
        gov = spec.get("governance") or {}
        if gov.get("status"):
            out += [f"**{S['status']}: {tr(gov['status'])}.**", ""]
        for lvl, actions in sorted(spec.get("levels", {}).items()):
            out += [f"### {S['lvl'].format(n=S['level'].get(lvl, lvl))}", "",
                    "| " + " | ".join(S["cols"]) + " |", "|" + "---|" * len(S["cols"])]
            for x in actions:
                src = (x.get("funding") or {}).get("source")
                fund = S["fund_src"].format(s=tr(src)) if src else (S["fund_yes"] if x.get("finance") else S["no"])
                row = [tr(x["do"]), name(x["lead"]), S["sep"].join(name(s) for s in x.get("support", [])) or "—",
                       x.get("within_hours", "—"), fund, tr(x.get("stop")) or "—"]
                out.append("| " + " | ".join(cell(c) for c in row) + " |")
            out.append("")
        if spec.get("stand_down"):
            out += [f"**{S['after']}:**", ""] + [f"- {tr(s['do'] if isinstance(s, dict) else s)}" for s in spec["stand_down"]] + [""]
        raci = gov.get("raci") or {}
        if raci:
            out += [f"### {S['raci']}", "", S["raci_note"], "", f"| {S['stage']} | R | A | C | I |", "|---|---|---|---|---|"]
            lst = lambda v: S["sep"].join(name(a) for a in (v if isinstance(v, list) else [v] if v else [])) or "—"
            for st, label in stages.items():
                r = raci.get(st) or {}
                out.append(f"| {cell(tr(label))} | {cell(lst(r.get('R')))} | {cell(lst(r.get('A')))} | {cell(lst(r.get('C')))} | {cell(lst(r.get('I')))} |")
            out.append("")
    used = sorted({a for spec in P["hazards"].values() for lv in spec.get("levels", {}).values() for x in lv for a in [x["lead"], *x.get("support", [])]})
    out += [f"## {S['agencies']}", ""] + [f"- `{a}`: {name(a)}" for a in used]
    return "\n".join(out) + "\n"


def main(argv):
    P, H, EN = load()
    stale = []
    for lang, dst in OUT.items():
        text = render(lang, P, H, EN)
        if "--check" in argv:
            if not dst.exists() or dst.read_text("utf-8") != text:
                stale.append(dst.relative_to(ROOT).as_posix())
        else:
            dst.write_text(text, "utf-8")
            print("written", dst.relative_to(ROOT), len(text.splitlines()), "lines")
    if stale:
        sys.exit("guide is stale, run: python3 protocols_guide.py (" + ", ".join(stale) + ")")


if __name__ == "__main__":
    main(sys.argv[1:])
