#!/usr/bin/env python3
"""هل سبقت الإنذاراتُ الأضرارَ المسجلة في EM-DAT؟ مقارنة بفرصة الصدفة في الأيام نفسها من السنوات الأخرى. قياس فقط.

  python3 verify_emdat.py     # يقرأ inputs/impact_events.csv ويكتب config/emdat_verification.json

المدخل: inputs/impact_events.csv (قالب inputs/impact_events_template.csv). الأحداث من EM-DAT (CRED/UCLouvain)،
ولا يُحفظ ملف EM-DAT في المستودع لأن شروطه تمنع إعادة النشر. يُنشر الناتج المجمّع ومعرّفات الأحداث فقط.
الإنذار: المستوى اليومي من محاكاة التشغيل (performance.hazard_hindcasts)، بلا تغيير في العتبات.
الحدث "ملتقط" إذا بلغ المستوى L في أي يوم من 7 أيام قبل بدايته حتى نهايته (كما في impact.events_warned).
الصدفة: النافذة نفسها بالتاريخ نفسه في كل سنة أخرى فيها بيانات ولا حدث مسجل للمحافظة والخطر.
حدود: EM-DAT يسجّل الكوارث الكبيرة فقط، فغياب السجل ليس غياباً للضرر، ولا يُحسب FAR.
"""
import contextlib
import io
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import validate_drought as VD
from agews import impact as IM
from agews import performance as PF

ROOT = Path(__file__).resolve().parent
INP = ROOT / "inputs" / "impact_events.csv"
OUT = ROOT / "config" / "emdat_verification.json"
LEAD = 7
LEVELS = (1, 2, 3)


def window(series, a, b):
    return [v for d, v in series.items() if a <= d <= b]


def shift(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:                                   # 29 شباط
        return d.replace(year=d.year + years, day=28)


def score(events, daily):
    """{خطر: {مستوى: {events, warned, expected, chance_mean}}} و[تفاصيل كل حدث]."""
    hit = {}
    for e in events:
        hit.setdefault((e["hazard"], e["governorate_id"]), set()).add(date.fromisoformat(e["start"]).year)
    out, rows = {}, []
    for e in events:
        hz, g = e["hazard"], e["governorate_id"]
        s = daily.get(hz, {}).get(g)
        if not s:
            continue
        a, b = date.fromisoformat(e["start"]) - timedelta(days=LEAD), date.fromisoformat(e["end"])
        seen = window(s, a.isoformat(), b.isoformat())
        if not seen:
            continue
        years = sorted({int(d[:4]) for d in s})
        others = []
        for y in years:
            k = y - a.year
            if k == 0 or y in hit[(hz, g)]:
                continue
            w = window(s, shift(a, k).isoformat(), shift(b, k).isoformat())
            if len(w) == len(seen):
                others.append(max(w))
        row = {"id": e["source"].replace("EM-DAT ", ""), "hazard": hz, "governorate": g, "max_level": max(seen), "other_years": len(others)}
        for L in LEVELS:
            c = out.setdefault(hz, {}).setdefault(str(L), {"events": 0, "warned": 0, "expected": 0.0})
            p = sum(x >= L for x in others) / len(others) if others else None
            row[f"chance_L{L}"] = None if p is None else round(p, 2)
            if p is None:
                continue
            c["events"] += 1
            c["warned"] += max(seen) >= L
            c["expected"] += p
        rows.append(row)
    for hz in out.values():
        for c in hz.values():
            c["pod"] = round(c["warned"] / c["events"], 2) if c["events"] else None
            c["chance_pod"] = round(c["expected"] / c["events"], 2) if c["events"] else None
            c["expected"] = round(c["expected"], 1)
    return out, rows


def drought_check(events, cfg, govs):
    """أحداث الجفاف تُقاس بأعلى مستوى في المواسم التي تتقاطع مع فترة الحدث."""
    seasons = VD.seasons(cfg, govs)
    out = []
    for e in events:
        if e["hazard"] != "drought":
            continue
        a, b = int(e["start"][:4]), int(e["end"][:4])
        s = seasons.get(e["governorate_id"], {})
        lv = [v for k, v in s.items() if a <= int(k[:4]) + 1 <= b]
        if lv:
            out.append({"id": e["source"].replace("EM-DAT ", ""), "governorate": e["governorate_id"], "max_level": max(lv)})
    return out


def main(argv=None):
    if not INP.exists():
        print("لا ملف", INP)
        return 1
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    events, bad = IM.load_events(INP, {g["id"] for g in govs}, set(cfg["hazards"]))
    daily = {}
    with contextlib.redirect_stdout(io.StringIO()):
        PF.hazard_hindcasts(cfg, govs, levels=daily)
    res, rows = score(events, daily)
    out = {"_note": "الأضرار المسجلة في EM-DAT (CRED/UCLouvain) مقابل الإنذار في محاكاة التشغيل. قياس فقط، لا يغيّر عتبة. يولّده verify_emdat.py.",
           "generated": date.today().isoformat(), "source": "EM-DAT, CRED / UCLouvain, Brussels, Belgium – www.emdat.be (2000–2026، تنزيل 2026-12-14)",
           "lead_days": LEAD, "rejected_lines": bad, "by_hazard": res, "events": rows,
           "drought": drought_check(events, cfg, govs)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for hz, v in res.items():
        for L, c in v.items():
            print(f"{hz} L{L}: ملتقط {c['warned']}/{c['events']} (POD {c['pod']}) مقابل صدفة {c['chance_pod']}")
    print("الجفاف:", out["drought"][:3], "…")
    return 0


if __name__ == "__main__":
    sys.exit(main())
