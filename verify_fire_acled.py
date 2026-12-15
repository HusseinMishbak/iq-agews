#!/usr/bin/env python3
"""مقارنة إنذار الحرائق بأحداث حرق المحاصيل في سجل ACLED (2016–2025). قياس فقط: لا يغيّر عتبة ولا قاعدة.

  python3 verify_fire_acled.py      # يحتاج data/cache/firms_archive.json وملف ACLED أدناه

لماذا: قياس MCD64A1 (verify_fire_mcd64.py) قارن منتجين فضائيين. ACLED سجل أحداث مبني على تقارير صحفية وميدانية،
  مستقل عن الأقمار الصناعية. لكنه يغطي الحرق المرتبط بالنزاع والجريمة وحده، لا حرق المخلفات ولا الحوادث.

المرجع: data/external/acled/iraq_crop_fires_2016_2025.csv (مستثنى من Git؛ شروط ACLED تمنع إعادة التوزيع).
  استُخرج من كل أحداث العراق في ACLED (66,311 حدثاً، 2016-01-01 إلى 2025-12-15) بقاعدة مثبتة قبل الحساب:
  الملاحظات تذكر حرقاً (set fire/ablaze، burn، torch، arson، caught fire، blaze...) وأرضاً زراعية
  (crop، wheat، barley، harvest، farmland، agricultural land، orchard، grain، farm)،
  مع استبعاد المظاهرات والاحتجاجات وحرق الإطارات. النتيجة 154 حدثاً. في العينة اليدوية حدث واحد من أربعة ليس حريق محصول.
الحدث: (محافظة، يوم) فيها حدث واحد على الأقل. دقة الموقع 1–3 في ACLED (قرية، ناحية، قضاء)، والمحافظة تكفي.
الإنذار: سلسلة محاكاة التشغيل نفسها في verify_fire_mcd64.py (calibrate_fires، قناع السنة السابقة).
المقياس (مثبت قبل الحساب): POD فقط، بتسامح ±3 أيام كـ MCD64A1. FAR لا يُحسب لأن ACLED لا يسجّل كل الحرائق،
  فيوم الإنذار بلا حدث في ACLED ليس إنذاراً كاذباً بالضرورة. الصدفة: نسبة أيام المحافظة التي يغطيها إنذار ±3 أيام
  في أشهر السنة التي وقعت فيها الأحداث، فإن لم يتجاوزها POD فلا مهارة.
"""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "data" / "external" / "acled" / "iraq_crop_fires_2016_2025.csv"
OUT = ROOT / "config" / "fire_acled_verification.json"
TOL = 3
ADMIN1 = {"Ninewa": "ninawa", "Duhok": "duhok", "Erbil": "erbil", "Al Sul": "sulaymaniyah", "Kirkuk": "kirkuk",
          "Salah ": "salahaddin", "Diyala": "diyala", "Al Anb": "anbar", "Baghda": "baghdad", "Babil": "babil",
          "Kerbal": "karbala", "Wassit": "wasit", "Najaf": "najaf", "Al Qad": "qadisiyah", "Al Mut": "muthanna",
          "Thi Qa": "dhiqar", "Maysan": "maysan", "Al Bas": "basra"}


def load_events(path=SRC):
    """{(محافظة، يوم)} من ملف ACLED المختصر (التاريخ YY-MM-DD، والمحافظة بأحرفها الست الأولى)."""
    out = set()
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            g = ADMIN1.get(r["admin1"][:6])
            if g:
                out.add((g, date.fromisoformat("20" + r["date"])))
    return out


def near(lv, g, d, L, tol=TOL):
    s = lv.get(g, {})
    return any(s.get(d + timedelta(days=k), 0) >= L for k in range(-tol, tol + 1))


def score(lv, events, tol=TOL):
    """لكل مستوى: الأحداث المقيسة (التي لها سلسلة إنذار)، والملتقطة، وPOD، والصدفة في الأشهر نفسها."""
    ev = sorted((g, d) for g, d in events if d in lv.get(g, {}))
    months = {d.month for _, d in ev}
    out = {"events_total": len(events), "events_scored": len(ev), "months": sorted(months)}
    for L in (1, 2, 3):
        hit = sum(near(lv, g, d, L, tol) for g, d in ev)
        days = [(g, d) for g in {g for g, _ in ev} for d in lv[g] if d.month in months]
        base = sum(near(lv, g, d, L, tol) for g, d in days) / len(days) if days else None
        out[str(L)] = {"hits": hit, "pod": round(hit / len(ev), 2) if ev else None,
                       "chance": round(base, 2) if base is not None else None}
    return out


def main():
    import verify_fire_mcd64 as VM
    import calibrate_fires as CF
    from agews import firms, mcd64
    store = mcd64.load(VM.CACHE)
    avail = {k: (date.fromisoformat(v[0]), date.fromisoformat(v[1])) for k, v in store["availability"].items()}
    doc = json.loads((firms.CACHE / "firms_archive.json").read_text("utf-8"))
    live = CF.daily_values(doc, avail, firms.Area(), past_only=True)
    thr = json.loads((ROOT / "config" / "fire_climatology.json").read_text("utf-8"))["thresholds"]
    lv = VM.levels(thr, live)
    events = load_events()
    out = {"_note": "إنذار الحرائق مقابل أحداث حرق المحاصيل في ACLED. قياس فقط، لا يغيّر عتبة. POD فقط: ACLED لا يسجّل كل الحرائق. يولّده verify_fire_acled.py.",
           "generated": date.today().isoformat(), "source": "ACLED (Armed Conflict Location & Event Data)، العراق 2016–2025، استخراج بالكلمات",
           "tolerance_days": TOL, "skill": score(lv, events)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    s = out["skill"]
    print(f"أحداث {s['events_total']}، مقيسة {s['events_scored']}")
    for L in ("1", "2", "3"):
        print(f"L{L}: POD {s[L]['pod']} ({s[L]['hits']}) مقابل الصدفة {s[L]['chance']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
