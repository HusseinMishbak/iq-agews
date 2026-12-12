#!/usr/bin/env python3
"""هل تمثل نقطة مركز المحافظة أراضيها الزراعية في ERA5-Land؟

لكل محافظة تُؤخذ النقطة الزراعية الأقرب إلى وسط نقاطها الزراعية (medoid من config/asis_cropland_points.json)،
وتُسحب لها سلسلة الهطول ورطوبة التربة من CDS، ثم يُقارن SPI-3 ومئين الرطوبة بالمركز المستخدم تشغيلياً.
نقطة واحدة إضافية اختبار حساسية، وليست متوسطاً على الأراضي الزراعية.

  python3 assess_spatial.py            # يجلب الناقص (طلب CDS لكل محافظة) ويكتب config/spatial_assessment.json
  python3 assess_spatial.py --offline
"""
import argparse
import calendar
import json
import math
import statistics as st
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from agews import cds, cropmask, era5land as EL, indicators as I, sources as S

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
BASE = [1991, 2020]


def km(a, b):
    return math.hypot((a[0] - b[0]) * 111.3 * math.cos(math.radians((a[1] + b[1]) / 2)), (a[1] - b[1]) * 111.3)


def medoid(points):
    c = [st.mean(p[0] for p in points), st.mean(p[1] for p in points)]
    return min(points, key=lambda p: km(p, c))


def monthly(daily):
    p = I.monthly_precip(daily)
    sm = {}
    for t, v in zip(daily["time"], daily["soil_moisture_0_to_7cm_mean"]):
        if v is not None:
            sm.setdefault(t[:7], []).append(v)
    full = {m: len(v) >= calendar.monthrange(int(m[:4]), int(m[5:]))[1] for m, v in sm.items()}
    return p, {m: {"sm": st.mean(v), "complete": full[m]} for m, v in sm.items()}


def compare(center, crop):
    (pc, sc), (pf, sf) = monthly(center), monthly(crop)
    a, b = I.standardized_index(pc, "p", 3, BASE, 10), I.standardized_index(pf, "p", 3, BASE, 10)
    u, v = I.monthly_percentile(sc, "sm", BASE), I.monthly_percentile(sf, "sm", BASE)
    agree = I.series_agreement(a, b)
    k = sorted(set(u) & set(v))
    dry = [m for m in k if u[m] <= 20 or v[m] <= 20]
    return {"spi3_r": agree and agree["r"], "spi3_drought_agreement": agree and agree["drought_agreement"],
            "sm_pct_r": round(st.correlation([u[m] for m in k], [v[m] for m in k]), 2),
            "sm_dry_agreement": round(sum(u[m] <= 20 and v[m] <= 20 for m in dry) / len(dry), 2) if dry else None,
            "n_months": len(k)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    pts = cropmask.load()
    old = cropmask.outdated("era5land_crop", CACHE)   # تغيّرت نقاطها: السلسلة المخزنة لنقطة أخرى
    target = {g["id"]: medoid(pts[g["id"]]) for g in govs}

    done = []

    def one(g):
        p = CACHE / f"era5land_crop_{g['id']}.json"
        src = CACHE / f"archive_era5land_{g['id']}.json"
        if a.offline or (p.exists() and g["id"] not in old) or not src.exists():
            return
        end = json.loads(src.read_text("utf-8"))["time"][-1]
        lon, lat = target[g["id"]]
        try:
            raw = cds.Client(*cds.credentials()).retrieve(S.CDS_DATASET, {
                "variable": ["total_precipitation", "volumetric_soil_water_level_1"], "location": {"longitude": lon, "latitude": lat},
                "date": [f"1991-01-01/{end}"], "data_format": "csv"}, log=lambda *_: None, max_wait=3600)
            p.write_text(json.dumps(EL.daily(EL.parse_csvs(cds.csv_texts(raw)), lat)), "utf-8")
            done.append(g["id"])
            print("نقطة زراعية:", g["id"], flush=True)
        except Exception as e:  # noqa: BLE001 – تُعاد في التشغيل التالي
            print(g["id"], type(e).__name__, e, flush=True)

    with ThreadPoolExecutor(1) as ex:   # CDS يرفض الطلبات المتوازية لهذه المجموعة
        list(ex.map(one, govs))
    cropmask.stamp("era5land_crop", done, CACHE)
    old = cropmask.outdated("era5land_crop", CACHE)
    rows = {}
    for g in govs:
        p, src = CACHE / f"era5land_crop_{g['id']}.json", CACHE / f"archive_era5land_{g['id']}.json"
        if p.exists() and src.exists() and g["id"] not in old:
            pt = target[g["id"]]
            rows[g["id"]] = {"point": pt, "distance_km": round(km(pt, [g["lon"], g["lat"]])),
                             **compare(json.loads(src.read_text("utf-8")), json.loads(p.read_text("utf-8")))}
            print(g["id"], rows[g["id"]])
    if rows:
        (ROOT / "config/spatial_assessment.json").write_text(json.dumps(
            {"_note": "حساسية مؤشرات الجفاف لموضع النقطة: مركز المحافظة مقابل نقطة زراعية واحدة (medoid). تُولَّد بـ assess_spatial.py.",
             "generated": date.today().isoformat(), "governorates": rows}, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
