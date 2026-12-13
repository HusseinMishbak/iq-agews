"""يولّد docs/PROTOCOLS_GUIDE.md من config/protocols.json: دليل تشغيل مقروء لكل خطر ومستوى.
مسودة غير معتمدة مثل مصدرها. لا يُعدَّل الدليل يدوياً: عدّل protocols.json ثم أعد التوليد.

    python3 protocols_guide.py            # يكتب الدليل
    python3 protocols_guide.py --check    # يفشل إن كان الدليل قديماً
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEVEL = {"1": "مراقبة", "2": "إنذار", "3": "تنبيه"}


def render():
    P = json.loads((ROOT / "config/protocols.json").read_text("utf-8"))
    H = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]
    A = P["agencies"]; name = lambda a: A.get(a, a)
    act = P["activation"]
    out = ["# دليل تشغيل بروتوكولات الإجراء", "",
           f"**الحالة: {P['status']}.** مولَّد من `config/protocols.json` بالأمر `python3 protocols_guide.py`. لا يُعدَّل يدوياً.", "",
           "## قواعد عامة", "",
           f"- مستوى \"إنذار\" فأعلى لا يصبح رسمياً إلا بتأكيد {name(act['lead'])} خلال {act['confirm_within_hours']['2']} ساعة لـ\"إنذار\" و{act['confirm_within_hours']['3']} ساعة لـ\"تنبيه\".",
           "- المستويات تراكمية: عند \"تنبيه\" تُفتح إجراءات \"مراقبة\" و\"إنذار\" إن لم تكن مفتوحة.",
           "- المهلة تُحسب من صدور المستوى. والإجراء الموسوم \"يحتاج تمويلاً\" لا يُنفذ إلا بتمويل متفق عليه مسبقاً.", ""]
    for hz, spec in P["hazards"].items():
        hn = (H.get(hz, {}).get("name") or {}); hn = hn.get("ar") if isinstance(hn, dict) else (hn or hz)
        out += [f"## {hn}", ""]
        for lvl, actions in sorted(spec.get("levels", {}).items()):
            out += [f"### مستوى {LEVEL.get(lvl, lvl)}", "", "| الإجراء | الجهة القائدة | الجهات الداعمة | المهلة (ساعة) | يحتاج تمويلاً | متى يُعدّ منجزاً |", "|---|---|---|---|---|---|"]
            for x in actions:
                fund = "نعم" if (x.get("funding") or {}).get("source") or x.get("finance") else "يُحدَّد"
                out.append(f"| {x['do']} | {name(x['lead'])} | {'، '.join(name(s) for s in x.get('support', [])) or '—'} | {x.get('within_hours', '—')} | {fund} | {x.get('stop', '—')} |")
            out.append("")
        if spec.get("stand_down"):
            out += ["**بعد انتهاء الخطر:** " + "؛ ".join(s["do"] if isinstance(s, dict) else str(s) for s in spec["stand_down"]), ""]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    dst = ROOT / "docs/PROTOCOLS_GUIDE.md"; text = render()
    if "--check" in sys.argv:
        sys.exit(0 if dst.exists() and dst.read_text("utf-8") == text else "الدليل قديم: شغّل python3 protocols_guide.py")
    dst.write_text(text, "utf-8"); print("كُتب", dst.relative_to(ROOT), len(text.splitlines()), "سطراً")
