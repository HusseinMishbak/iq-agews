"""أداة ترجمة الواجهة للغة جديدة (الكردية أولاً): تصدير ما يحتاج ترجمة إلى CSV للمراجع، واستيراده، وقياس التغطية.

    python3 i18n_kit.py status ckb                 # نسبة المترجَم من مفاتيح الواجهة ونصوص البيانات
    python3 i18n_kit.py export ckb out.csv         # CSV: النوع، المعرّف، العربي، الإنجليزي، الترجمة الحالية، الترجمة
    python3 i18n_kit.py import ckb in.csv          # يكتب عمود "translation" غير الفارغ في ckb.json

لا يترجم شيئاً آلياً، ولا يضبط _complete: يضبطه المراجع يدوياً بعد المراجعة، ويرفض الاختبار لغة مكتملة ناقصة المفاتيح.
"""
import csv
import json
import re
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent / "agews" / "assets" / "i18n"
PH = re.compile(r"\{(\w+)\}")
COLS = ["kind", "id", "arabic", "english", "current", "translation"]


def load(lang):
    return json.loads((DIR / f"{lang}.json").read_text("utf-8"))


def save(lang, d):
    p = DIR / f"{lang}.json"
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", "utf-8")


def rows(lang):
    """كل ما يُعرض للقارئ: مفاتيح الواجهة من ar.json، ونصوص البيانات التي ترجمها الإنجليزي."""
    ar, en, d = load("ar"), load("en"), load(lang)
    for k, v in ar.items():
        if not k.startswith("_"):
            yield {"kind": "key", "id": k, "arabic": v, "english": en.get(k, ""), "current": d.get(k, "")}
    for s, v in en.get("_data", {}).items():
        yield {"kind": "data", "id": s, "arabic": s, "english": v, "current": d.get("_data", {}).get(s, "")}


def status(lang):
    R = list(rows(lang))
    out = {}
    for kind in ("key", "data"):
        sub = [r for r in R if r["kind"] == kind]
        out[kind] = (sum(1 for r in sub if r["current"]), len(sub))
    return out


def export(lang, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:     # BOM حتى يفتحه Excel بالعربية سليماً
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        for r in rows(lang):
            w.writerow({**r, "translation": ""})


def import_(lang, path):
    """يكتب الترجمات غير الفارغة. يرفض الملف كله إن اختلفت المتغيرات {x} عن العربي، أو جاء معرّف غير معروف."""
    d, known = load(lang), {(r["kind"], r["id"]): r for r in rows(lang)}
    errors, n = [], 0
    with open(path, encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            v = (r.get("translation") or "").strip()
            if not v:
                continue
            ref = known.get((r.get("kind"), r.get("id")))
            if ref is None:
                errors.append(f"السطر {i}: معرّف غير معروف {r.get('kind')}:{r.get('id')}")
                continue
            if set(PH.findall(v)) != set(PH.findall(ref["arabic"])):
                errors.append(f"السطر {i}: المتغيرات {{}} لا تطابق العربي في {r['id']}")
                continue
            if r["kind"] == "key":
                d[r["id"]] = v
            else:
                d.setdefault("_data", {})[r["id"]] = v
            n += 1
    if errors:
        sys.exit("\n".join(errors) + "\nلم يُكتب شيء.")
    save(lang, d)
    return n


def main(argv):
    if len(argv) < 2 or argv[0] not in ("status", "export", "import"):
        sys.exit(__doc__)
    cmd, lang = argv[0], argv[1]
    if lang in ("ar", "en"):
        sys.exit("الأداة للغات الجديدة فقط")
    if cmd == "status":
        for kind, (done, total) in status(lang).items():
            print(f"{kind}: {done}/{total} ({100 * done // max(total, 1)}%)")
        print("_complete:", load(lang).get("_complete"))
    elif cmd == "export":
        export(lang, argv[2])
        print("written", argv[2])
    else:
        print("imported", import_(lang, argv[2]))


if __name__ == "__main__":
    main(sys.argv[1:])
