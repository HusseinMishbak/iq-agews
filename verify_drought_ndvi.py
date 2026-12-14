#!/usr/bin/env python3
"""مقارنة مواسم الجفاف بالغطاء النباتي في الأراضي الزراعية لكل محافظة (MODIS MOD13A3 NDVI). قياس فقط.

  python3 verify_drought_ndvi.py             # يجلب الناقص ثم يكتب config/drought_ndvi_verification.json
  python3 verify_drought_ndvi.py --offline

الجفاف: أعلى مستوى في الموسم من سلسلة المحرك نفسها (validate_drought.seasons)، بلا تغيير في العتبات.
النبات: متوسط NDVI الشهري (1 كم) على بكسلات الأراضي الزراعية للمحافظة، وذروة الموسم = أعلى شهر من شباط إلى نيسان.
الانحراف: عن الوسيط المتحرك 11 سنة (agews.impact.anomalies)، فلا يحسب توسع الري أو انكماشه جفافاً.
الحدث المرصود (مثبت قبل الحساب): الموسم في أدنى خُمس انحرافات المحافظة.

حدود: NDVI يتأثر بالري والمساحة المزروعة والآفات، لا بالمطر وحده. المحافظات المروية في الوسط والجنوب
لا يُتوقع أن يظهر فيها الجفاف المطري. والقناع الزراعي خشن (0.1°).
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import validate_drought as VD
from agews import firms, mcd64
from agews import impact as IM

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "mod13a3_iraq.json"
OUT = ROOT / "config" / "drought_ndvi_verification.json"
MONTHS = ("02", "03", "04")
FIRST_YEAR = 2001                                       # أول موسم كامل في MOD13A3 (يبدأ 2000-02)
N1KM = 1200
NDVI = b"1 km monthly NDVI"
VALID = (-2000, 10000)
PARAMS = {"event": "lowest quintile of the governorate's peak-NDVI anomalies", "levels": (1, 2, 3)}


def crop_index(tile, area):
    """[(فهرس البكسل، المحافظة)] لبكسلات الأراضي الزراعية في البلاطة."""
    h, v = mcd64.tile_hv(tile)
    out = []
    for row in range(N1KM):
        for col in range(N1KM):
            x, y = mcd64.pixel_lonlat(h, v, row, col, N1KM)
            if not (38.7 <= x <= 48.7 and 28.9 <= y <= 37.4):
                continue
            hits = [g for g in area.crop if area.is_cropland(g, x, y)]
            if len(hits) > 1:
                hits = [area.governorate(x, y)]
            if hits and hits[0]:
                out.append((row * N1KM + col, hits[0]))
    return out


def tile_means(grid, index):
    """{محافظة: [متوسط NDVI، عدد البكسلات الصالحة]}."""
    acc = {}
    for i, g in index:
        val = grid[i]
        if VALID[0] <= val <= VALID[1]:
            a = acc.setdefault(g, [0, 0])
            a[0] += val
            a[1] += 1
    return acc


def fetch(store, log=print):
    cat = mcd64.catalog(f"{FIRST_YEAR}-02-01", date.today().isoformat(), product="MOD13A3")
    todo = sorted(k for k in cat if k[0][5:] in MONTHS and f"{k[0]}|{k[1]}" not in store["done"])
    log(f"MOD13A3: الناقص {len(todo)} بلاطة", flush=True)
    area, idx = firms.Area(), {}
    pool = ThreadPoolExecutor(6)
    jobs = pool.map(lambda k: mcd64.download(cat[k]), todo)
    for i, ((month, tile), data) in enumerate(zip(todo, jobs), 1):
        if tile not in idx:
            idx[tile] = crop_index(tile, area)
        for g, (s, n) in tile_means(mcd64.sds(data, NDVI), idx[tile]).items():
            a = store["sums"].setdefault(g, {}).setdefault(month, [0, 0])
            a[0] += s
            a[1] += n
        store["done"].append(f"{month}|{tile}")
        if i % 12 == 0 or i == len(todo):
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
            log(f"  {i}/{len(todo)} {month} {tile}", flush=True)
    return store


def peaks(store):
    """{محافظة: {سنة الحصاد: ذروة NDVI}} للسنوات التي اكتملت أشهرها الثلاثة."""
    out = {}
    for g, months in store["sums"].items():
        by = {}
        for m, (s, n) in months.items():
            if n:
                by.setdefault(int(m[:4]), {})[m[5:]] = s / n / 10000
        out[g] = {y: round(max(v.values()), 4) for y, v in by.items() if len(v) == len(MONTHS)}
    return out


def quintile_events(anom):
    """السنوات في أدنى خُمس الانحرافات."""
    vals = sorted(anom.values())
    if len(vals) < 10:
        return set()
    cut = vals[len(vals) // 5 - 1]
    return {y for y, v in anom.items() if v <= cut}


def contingency(levels, events, at):
    h = m = f = c = 0
    for g, s in levels.items():
        for y, lv in s.items():
            if g not in events or y not in events[g]["years"]:
                continue
            ev, al = y in events[g]["dry"], lv >= at
            h += ev and al
            m += ev and not al
            f += al and not ev
            c += not ev and not al
    return {"hits": h, "misses": m, "false_alarms": f, "correct_negatives": c,
            "pod": round(h / (h + m), 2) if h + m else None, "far": round(f / (h + f), 2) if h + f else None}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"done": [], "sums": {}}
    if not a.offline:
        store = fetch(store)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    zone = {g["id"]: g["zone"] for g in govs}
    seasons = VD.seasons(cfg, govs)
    levels = {g: {int(s[:4]) + 1: lv for s, lv in by.items()} for g, by in seasons.items()}   # سنة الحصاد
    pk = peaks(store)
    anom = {g: {y: v for y, v in IM.anomalies(s).items() if y >= FIRST_YEAR} for g, s in pk.items() if len(s) >= 10}
    events = {g: {"years": set(an) & set(levels.get(g, {})), "dry": quintile_events(an)} for g, an in anom.items()}
    out = {"_note": "مواسم الجفاف مقابل ذروة NDVI في الأراضي الزراعية (MOD13A3). قياس فقط، لا يغيّر عتبة. يولّده verify_drought_ndvi.py.",
           "generated": date.today().isoformat(), "params": PARAMS, "months": MONTHS,
           "years": [min(y for s in pk.values() for y in s), max(y for s in pk.values() for y in s)],
           "contingency": {str(k): contingency(levels, events, k) for k in PARAMS["levels"]},
           "by_zone": {}, "by_governorate": {}}
    for z in sorted(set(zone.values())):
        ids = {g for g in anom if zone.get(g) == z}
        mean_an = {}
        for g in ids:
            for y, v in anom[g].items():
                mean_an.setdefault(y, []).append(v)
        mean_an = {y: round(sum(v) / len(v), 2) for y, v in mean_an.items() if len(v) == len(ids)}
        out["by_zone"][z] = {"governorates": sorted(ids), "drought_share_vs_ndvi": IM.compare(IM.drought_share(seasons, only=ids), mean_an),
                             "contingency_L2": contingency({g: levels[g] for g in ids if g in levels}, events, 2)}
    for g in sorted(anom):
        ys = sorted(set(anom[g]) & set(levels.get(g, {})))
        out["by_governorate"][g] = {"zone": zone.get(g), "years": len(ys),
                                    "spearman_level_vs_anomaly": IM.spearman([levels[g][y] for y in ys], [anom[g][y] for y in ys]) if len(ys) >= 10 else None,
                                    "contingency_L2": contingency({g: levels[g]}, {g: events[g]}, 2)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for k, c in out["contingency"].items():
        print(f"المستوى {k}: POD {c['pod']} FAR {c['far']} ({c['hits']}/{c['misses']}/{c['false_alarms']})")
    for z, v in out["by_zone"].items():
        print(z, v["drought_share_vs_ndvi"]["rho"], v["drought_share_vs_ndvi"]["ci"], v["contingency_L2"]["pod"], v["contingency_L2"]["far"])
    print("كُتب", OUT.name)


if __name__ == "__main__":
    sys.exit(main())
