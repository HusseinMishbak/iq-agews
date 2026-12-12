#!/usr/bin/env python3
"""معايرة عتبات حرائق الأراضي الزراعية على مناخ كل محافظة وشهر من أرشيف VIIRS SP.

  python3 calibrate_fires.py           # النتيجة فقط
  python3 calibrate_fires.py --apply   # يكتب config/fire_climatology.json

المقياس: كشوف 72 ساعة لكل قمر (المجموع ÷ عدد الأقمار العاملة)، لأن الأقمار زادت من واحد في 2012 إلى ثلاثة.
العتبة لكل محافظة وشهر: المئين من أيام الشهر ± 15 يوماً في كل السنوات، ولا تقل عن حد أدنى من الكشوف.
الهدف بأيام الإنذار في السنة، كما في الغبار. التحقق: عتبات من السنوات الزوجية تُختبر على الفردية، والعكس.
"""
import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from agews import firms

OUT = Path(__file__).resolve().parent / "config" / "fire_climatology.json"
TARGETS = {1: 20, 2: 7, 3: 2}                          # يوم في السنة لكل محافظة
PCTS = {1: (85, 90, 92, 94, 95, 96), 2: (95, 97, 98, 98.5, 99), 3: (99, 99.3, 99.5, 99.7, 99.8)}
FLOORS = {1: (2, 3, 4), 2: (4, 5, 6, 8), 3: (8, 10, 15, 20)}
HALF_WINDOW = 15


def persistent_by_year(rows, min_days):
    """{السنة: خلايا رُصدت min_days يوماً أو أكثر فيها}. بعض الشعلات يصنّفها الأرشيف حرائق نباتية (type 0)."""
    days = {}
    for c in rows:
        days.setdefault((int(c[0][:4]), firms._cell(c[2], c[1])), set()).add(c[0])
    out = {}
    for (y, cell), d in days.items():
        if len(d) >= min_days:
            out.setdefault(y, set()).add(cell)
    return out


def recurring(rows, min_days):
    """{(اليوم، الخلية)} التي رُصدت خليتها min_days يوماً أو أكثر في آخر RECENT_WINDOW يوماً حتى ذلك اليوم."""
    days = {}
    for c in rows:
        days.setdefault(firms._cell(c[2], c[1]), set()).add(date.fromisoformat(c[0]).toordinal())
    out = set()
    for cell, d in days.items():
        d = sorted(d)
        lo = 0
        for i, x in enumerate(d):
            while d[lo] <= x - firms.RECENT_WINDOW:
                lo += 1
            if i - lo + 1 >= min_days:
                out.add((date.fromordinal(x).isoformat(), cell))
    return out


def daily_values(doc, avail, area, min_days=firms.STATIC_MIN_DAYS, past_only=False, recent_min=firms.RECENT_MIN_DAYS):
    """{محافظة: {يوم: كشوف 72 ساعة لكل قمر}} بلا مصادر ثابتة.

    المناخ: تُستبعد الخلية في سنة ثباتها والسنتين المجاورتين. past_only يحاكي التشغيل: القناع من السنة السابقة وحدها."""
    fixed = persistent_by_year(doc["rows"], min_days)
    near = (-1,) if past_only else (-1, 0, 1)
    mask = {y: set().union(*(fixed.get(y + k, set()) for k in near)) for y in range(2012, date.today().year + 1)}
    cells = {}
    inner = area.governorate

    def gov(x, y):                                     # الحدود بدقة نحو 1 كم تكفي هنا وتسرّع الحساب
        k = (round(x, 2), round(y, 2))
        if k not in cells:
            cells[k] = inner(*k)
        return cells[k]
    area.governorate = gov
    again = recurring(doc["rows"], recent_min) if recent_min else set()
    count = {g: Counter() for g in area.crop}
    for src in firms.SP_SOURCES:
        rows = [firms._expand(c) for c in doc["rows"]
                if c[6] == src and firms._cell(c[2], c[1]) not in mask[int(c[0][:4])]
                and (c[0], firms._cell(c[2], c[1])) not in again]
        for g, v in firms.agricultural(rows, area)[0].items():
            count[g].update(x["date"] for x in v)
    start, end = date(2012, 1, 23), max(avail[s][1] for s in firms.SP_SOURCES)
    out, d = {g: {} for g in count}, start
    while d <= end:
        three = [d - timedelta(days=i) for i in range(3)]
        sats = sum(avail[s][0] <= three[-1] and d <= avail[s][1] for s in firms.SP_SOURCES)
        if sats:
            for g in out:
                out[g][d] = sum(count[g][x.isoformat()] for x in three) / sats
        d += timedelta(days=1)
    return out


def pct(vals, q):
    s = sorted(vals)
    k = (len(s) - 1) * q / 100
    lo = int(k)
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (k - lo)


def month_pool(series, m, years=None, skip=()):
    """قيم أيام الشهر ± 15 يوماً."""
    doys = {(date(2001, m, 1) + timedelta(days=i)).strftime("%m-%d") for i in range(-HALF_WINDOW, 31 + HALF_WINDOW)}
    return [v for d, v in series.items() if d.strftime("%m-%d") in doys and (years is None or d.year % 2 == years) and d.year not in skip]


def thresholds(values, q, floor, years=None, skip=()):
    return {g: {m: max(floor, pct(month_pool(s, m, years, skip), q)) for m in range(1, 13)} for g, s in values.items()}


def days_per_year(values, thr, years=None, skip=()):
    out = {}
    for g, s in values.items():
        ds = [d for d in s if (years is None or d.year % 2 == years) and d.year not in skip]
        out[g] = round(sum(s[d] >= thr[g][d.month] for d in ds) / (len(ds) / 365.25), 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--min-days", type=int, default=firms.STATIC_MIN_DAYS, help="أيام الكشف في السنة التي تجعل الخلية ثابتة")
    ap.add_argument("--recent-min", type=int, default=firms.RECENT_MIN_DAYS, help="أيام الكشف في 30 يوماً التي تجعلها متكررة؛ 0 يلغي القناع المتحرك")
    ap.add_argument("--skip", default="", help="سنوات تُستبعد من المناخ، مثل 2014,2015,2016,2017")
    a = ap.parse_args()
    doc = json.loads((firms.CACHE / "firms_archive.json").read_text("utf-8"))
    avail = firms.availability()
    values = daily_values(doc, avail, firms.Area(), a.min_days, recent_min=a.recent_min)
    live = daily_values(doc, avail, firms.Area(), a.min_days, past_only=True, recent_min=a.recent_min)
    skip = {int(y) for y in a.skip.split(",") if y}
    result, pick = {}, {}
    for lv, target in TARGETS.items():
        best = None
        for q in PCTS[lv]:
            for fl in FLOORS[lv]:
                days = days_per_year(values, thresholds(values, q, fl, skip=skip), skip=skip)
                err = sum(abs(v - target) for v in days.values()) / len(days)
                if best is None or err < best[0]:
                    best = (err, q, fl, days)
        _, q, fl, days = best
        pick[lv] = {"percentile": q, "floor": fl}
        cross = [days_per_year(values, thresholds(values, q, fl, years=y, skip=skip), years=1 - y, skip=skip) for y in (0, 1)]
        result[lv] = {"target": target, "mean": round(sum(days.values()) / len(days), 1), "by_gov": days,
                      "held_out_mean": round(sum(sum(c.values()) / len(c) for c in cross) / 2, 1)}
        print(f"المستوى {lv}: المئين {q}، الحد الأدنى {fl} → {result[lv]['mean']} يوم/سنة (الهدف {target})، خارج العينة {result[lv]['held_out_mean']}")
        print("   ", days)
    thr = {lv: thresholds(values, p["percentile"], p["floor"], skip=skip) for lv, p in pick.items()}
    for lv in thr:
        d = days_per_year(live, thr[lv])
        result[lv]["previous_year_mask_mean"] = round(sum(d.values()) / len(d), 1)
        print(f"محاكاة التشغيل (قناع السنة السابقة) المستوى {lv}: {result[lv]['previous_year_mask_mean']} يوم/سنة", d)
    yearly = {}
    for g, s in values.items():
        for d, v in s.items():
            lv = max((k for k in thr if v >= thr[k][g][d.month]), default=0)
            if lv >= 2:
                yearly.setdefault(d.year, Counter())[g] += 1
    for y in sorted(yearly):
        print(y, sum(yearly[y].values()), dict(yearly[y].most_common(5)))
    if a.apply:
        days = sorted(next(iter(values.values())))
        OUT.write_text(json.dumps({
            "_note": "مولَّد بالأمر calibrate_fires.py --apply. عتبات مبدئية على المناخ لا على الضرر، وغير معتمدة رسمياً.",
            "metric": "كشوف 72 ساعة لكل قمر VIIRS عامل", "period": [days[0].isoformat(), days[-1].isoformat()],
            "static_min_days": a.min_days, "recent_min_days": a.recent_min, "skipped_years": sorted(skip), "choice": pick, "days_per_year": result,
            "thresholds": {g: {str(m): [round(thr[lv][g][m], 1) for lv in (1, 2, 3)] for m in range(1, 13)} for g in values}},
            ensure_ascii=False, indent=1) + "\n", "utf-8")
        print("كُتب", OUT.name)


if __name__ == "__main__":
    main()
