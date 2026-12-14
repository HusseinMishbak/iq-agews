#!/usr/bin/env python3
"""مقارنة إنذار الحرائق بالمساحات المحترقة MODIS MCD64A1. قياس فقط: لا يغيّر عتبة ولا قاعدة.

  python3 verify_fire_mcd64.py             # يجلب الأشهر الناقصة ثم يكتب config/fire_mcd64_verification.json
  python3 verify_fire_mcd64.py --offline   # من المخزن فقط

الإنذار: سلسلة محاكاة التشغيل نفسها في calibrate_fires.py (قناع السنة السابقة)، بعتبات config/fire_climatology.json.
المرجع: بكسلات MCD64A1 المحترقة في خلايا الأراضي الزراعية للمحافظة، بتاريخ الاحتراق.
الحدث في اليوم d: مجموعها في الأيام d-2..d (نافذة 72 ساعة كالإنذار) لا يقل عن K بكسل (البكسل نحو 21 هكتاراً).
الحدود K ونافذة التسامح ثابتة قبل الحساب (PARAMS)، ولا تُختار بعد رؤية النتيجة.

حدود: منتجان من الأقمار الصناعية لا رصد ميداني. MCD64A1 يفوته الحرق الصغير (أقل من بكسل) وقد يخطئ تاريخ الاحتراق
بأيام، ولا يميّز حرق المخلفات بعد الحصاد من حريق محصول قائم. فالنتيجة اتساق بين منتجين، لا مهارة في الضرر.
"""
import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import calibrate_fires as CF
from agews import firms
from agews import horizon as H
from agews import mcd64

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "mcd64a1_iraq.json"
OUT = ROOT / "config" / "fire_mcd64_verification.json"
START = date(2012, 1, 23)                                  # بداية سلسلة الإنذار في calibrate_fires
PARAMS = {"min_pixels": (1, 5, 25), "window_days": 3, "tolerance_days": 3}


def fetch(store, log=print):
    first = date(START.year, START.month, 1).isoformat()
    cat = mcd64.catalog(first, date.today().isoformat())
    area, cells = firms.Area(), {}
    todo = sorted(k for k in cat if f"{k[0]}|{k[1]}" not in store["done"])
    log(f"MCD64A1: {len(cat)} بلاطة في الفهرس، الناقص {len(todo)}", flush=True)
    pool = ThreadPoolExecutor(4)                           # التنزيل متوازٍ، والتجميع بالترتيب
    jobs = pool.map(lambda k: mcd64.download(cat[k]), todo)
    for i, ((month, tile), data) in enumerate(zip(todo, jobs), 1):
        grid = mcd64.burn_date(data)
        mcd64.merge(store["counts"], mcd64.aggregate(grid, tile, int(month[:4]), area, cells))
        store["done"].append(f"{month}|{tile}")
        if i % 12 == 0 or i == len(todo):
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
            log(f"  {i}/{len(todo)} {month} {tile}", flush=True)
    return store


def complete_months(store):
    """الأشهر التي جُلبت بلاطاتها الأربع."""
    n = Counter(k.split("|")[0] for k in store["done"])
    return {m for m, c in n.items() if c == len(mcd64.TILES)}


def levels(thr, live):
    """{محافظة: {يوم: مستوى 0–3}}."""
    return {g: {d: max((k for k in (1, 2, 3) if v >= thr[g][str(d.month)][k - 1]), default=0) for d, v in s.items()}
            for g, s in live.items() if g in thr}


def burned(counts, g, d, back, ahead=0):
    s = counts.get(g, {})
    return sum(s.get((d + timedelta(days=k)).isoformat(), [0, 0])[1] for k in range(-back, ahead + 1))


def skill_tables(lv, counts, months):
    """same_window: جدول التوافق على النافذة نفسها. tolerant: نسبتان تقبلان خطأ تاريخ الاحتراق ± tol يوماً:
    pod = أيام الحدث التي سبقها أو تلاها إنذار خلال tol أيام، far = أيام الإنذار التي لا احتراق قربها."""
    w, tol = PARAMS["window_days"], PARAMS["tolerance_days"]
    days = {g: [d for d in s if d.strftime("%Y-%m") in months] for g, s in lv.items()}
    out = {"same_window": {}, "tolerant": {}}
    for k in PARAMS["min_pixels"]:
        same = {str(L): [] for L in (1, 2, 3)}
        tl = {str(L): [0, 0, 0, 0] for L in (1, 2, 3)}          # أحداث، ملتقطة، إنذارات، بلا احتراق قريب
        for g, ds in days.items():
            for d in ds:
                ev = burned(counts, g, d, w - 1) >= k
                near = burned(counts, g, d, w - 1 + tol, tol) >= k
                for L in (1, 2, 3):
                    a = lv[g][d] >= L
                    same[str(L)].append((d.isoformat(), a, ev))
                    t = tl[str(L)]
                    if ev:
                        t[0] += 1
                        t[1] += any(lv[g].get(d + timedelta(days=j), 0) >= L for j in range(-tol, tol + 1))
                    if a:
                        t[2] += 1
                        t[3] += not near
        out["same_window"][str(k)] = {L: H.skill(r) for L, r in same.items()}
        out["tolerant"][str(k)] = {L: {"events": t[0], "pod": round(t[1] / t[0], 2) if t[0] else None,
                                       "alerts": t[2], "far": round(t[3] / t[2], 2) if t[2] else None} for L, t in tl.items()}
    return out


def spearman(x, y):
    def rank(v):
        o = sorted(range(len(v)), key=v.__getitem__)
        r = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for t in range(i, j + 1):
                r[o[t]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = rank(x), rank(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx, syy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    return round(sxy / (sxx * syy) ** 0.5, 3) if sxx and syy else None


def monthly(lv, counts, months):
    """ارتباط سبيرمان بين أيام الإنذار (≥1) في الشهر والبكسلات الزراعية المحترقة فيه، لكل محافظة وللمجموع."""
    per, allx, ally = {}, [], []
    for g, s in lv.items():
        x, y = Counter(), Counter()
        for d, v in s.items():
            m = d.strftime("%Y-%m")
            if m in months:
                x[m] += v >= 1
        for d, (_, c) in counts.get(g, {}).items():
            if d[:7] in months:
                y[d[:7]] += c
        ms = sorted(m for m in months if m in x or m in y)
        xs, ys = [x[m] for m in ms], [y[m] for m in ms]
        per[g] = {"months": len(ms), "alert_days": sum(xs), "crop_pixels": sum(ys), "spearman": spearman(xs, ys)}
        allx += xs
        ally += ys
    return {"pooled_spearman": spearman(allx, ally), "by_governorate": per}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    store = mcd64.load(CACHE)
    if not a.offline:
        store = fetch(store)
        store["availability"] = {k: [v[0].isoformat(), v[1].isoformat()] for k, v in firms.availability().items()}
        CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
    avail = {k: (date.fromisoformat(v[0]), date.fromisoformat(v[1])) for k, v in store["availability"].items()}
    doc = json.loads((firms.CACHE / "firms_archive.json").read_text("utf-8"))
    live = CF.daily_values(doc, avail, firms.Area(), past_only=True)
    thr = json.loads((ROOT / "config" / "fire_climatology.json").read_text("utf-8"))["thresholds"]
    lv = levels(thr, live)
    end = max(max(s) for s in lv.values())
    months = {m for m in complete_months(store) if START.strftime("%Y-%m") <= m <= end.strftime("%Y-%m")}
    counts = store["counts"]
    out = {"_note": "مقارنة إنذار الحرائق بـ MODIS MCD64A1. قياس فقط، لا يغيّر عتبة. منتجان فضائيان، لا رصد ميداني. يولّده verify_fire_mcd64.py.",
           "generated": date.today().isoformat(), "months": [min(months), max(months)], "n_months": len(months),
           "params": PARAMS,
           "totals": {"all_pixels": sum(v[0] for s in counts.values() for d, v in s.items() if d[:7] in months),
                      "crop_pixels": sum(v[1] for s in counts.values() for d, v in s.items() if d[:7] in months)},
           "skill": skill_tables(lv, counts, months), "monthly": monthly(lv, counts, months)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    sw = out["skill"]["same_window"]
    for k in sw:
        print(f"K={k}: " + "  ".join(f"L{L} POD {sw[k][L]['pod']} FAR {sw[k][L]['far']}" for L in sw[k]))
    print("سبيرمان الشهري المجمّع:", out["monthly"]["pooled_spearman"])
    print("كُتب", OUT.name)


if __name__ == "__main__":
    sys.exit(main())
