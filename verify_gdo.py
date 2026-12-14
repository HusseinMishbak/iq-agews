#!/usr/bin/env python3
"""مقارنة جفاف المنظومة بمرصد الجفاف العالمي (GDO، Copernicus EMS / JRC). قياس فقط، لا يغيّر عتبة.

  python3 verify_gdo.py             # يجلب الناقص ثم يكتب config/gdo_verification.json
  python3 verify_gdo.py --offline

المقارنتان (مثبتتان قبل الحساب):
1. SPI-3 للمنظومة (من ERA5-Land) مقابل SPI-3 من GPCC في GDO (spg03، شهري، 1° ، منذ 1991):
   ارتباط الرتب لكل محافظة، والاتفاق على الجفاف (SPI ≤ −1 و≤ −1.5) بعدّ GPCC مرجعاً.
2. مستوى الجفاف الشهري للمنظومة (≥ 2) مقابل خطر أثر الجفاف على الزراعة في GDO (rdria، كل عشرة أيام، منذ 2012):
   أعلى قيمة في الشهر ≥ 2 (متوسط أو عالٍ). rdria يجمع الشدة والتعرض والهشاشة، فالمقارنة جزئية.
النقطة: خلية 1° التي يقع فيها مركز المحافظة. الملفات عامة بلا حساب؛ شروط Copernicus: استخدام حر مع الإسناد.
"""
import argparse
import contextlib
import io
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

import calibrate as K
from agews import geotiff as GT
from agews import horizon as H
from agews import impact as IM
from agews import net, pipeline

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "gdo_iraq.json"
OUT = ROOT / "config" / "gdo_verification.json"
API = "https://drought.emergency.copernicus.eu/services/getData2download"
UA = "IQ-AgEWS/verify"
PRODUCTS = {"spg03": 1991, "rdria": 2012}
SPI_CLASSES = (-1.0, -1.5)


def urls(prod, year, get=None):
    get = get or (lambda p: net.with_retry(lambda: net.request(API, params=p, ua=UA)).json())
    r = get({"format": "tif", "scale_id": "gdo", "action": "getUrls", "year": year, "prod_code": prod})
    return r if isinstance(r, list) else []


def extract(zbytes, govs):
    """{YYYY-MM-DD من اسم الملف: {محافظة: قيمة}}."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(zbytes)) as z:
        for name in sorted(z.namelist()):
            if not name.endswith(".tif"):
                continue
            stamp = [p for p in name.split("_") if p.isdigit() and len(p) == 8][0]
            day = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
            g, w, h, geo, nd = GT.read(z.read(name))
            out[day] = {x["id"]: GT.value_at(g, w, h, geo, x["lon"], x["lat"], nd) for x in govs}
    return out


def fetch(store, govs, log=print):
    for prod, first in PRODUCTS.items():
        for y in range(first, date.today().year + 1):
            key = f"{prod}|{y}"
            if key in store["done"] and y < date.today().year:
                continue
            for u in urls(prod, y):
                body = net.with_retry(lambda: net.request(u, ua=UA, timeout=300)).body
                store.setdefault(prod, {}).update(extract(body, govs))
            if key not in store["done"]:
                store["done"].append(key)
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
        log(f"GDO {prod}: {len(store.get(prod, {}))} حقلاً", flush=True)
    return store


def our_series(cfg, govs):
    """{محافظة: {"spi3": {YYYY-MM: قيمة}, "level": {YYYY-MM: مستوى}}} من محرك الجفاف نفسه."""
    out = {}
    for g in govs:
        with contextlib.redirect_stdout(io.StringIO()):
            r = pipeline.run_governorate(g, cfg, {}, offline=True, asis_series=K.ASIS)
        ms = r.get("monthly_series")
        if ms:
            out[g["id"]] = {"spi3": ms.get("spi3", {}), "level": ms.get("drought_level", {})}
    return out


def monthly_max(field):
    """{محافظة: {YYYY-MM: أعلى قيمة في الشهر}} من حقول عشرية."""
    out = {}
    for day, vals in field.items():
        for g, v in vals.items():
            if v is not None:
                m = out.setdefault(g, {})
                m[day[:7]] = max(v, m.get(day[:7], v))
    return out


def spi_compare(ours, gpcc):
    by_gov, pairs = {}, []
    for g, s in ours.items():
        p = [(m, v, gpcc[g][m]) for m, v in s["spi3"].items() if v is not None and m in gpcc.get(g, {})]
        pairs += [(g,) + x for x in p]
        if len(p) >= 60:
            by_gov[g] = {"months": len(p), "spearman": IM.spearman([a for _, a, _ in p], [b for _, _, b in p])}
    agree = {}
    for c in SPI_CLASSES:
        agree[str(c)] = H.skill([(f"{m}-15", a <= c, b <= c) for _, m, a, b in pairs])
    rs = sorted(v["spearman"] for v in by_gov.values() if v["spearman"] is not None)
    wet = [p for p in pairs if int(p[1][5:7]) in (11, 12, 1, 2, 3, 4)]
    wet_out = {"note": "استكشافي، أُضيف بعد رؤية النتيجة الأولى: الصيف بلا مطر يجعل SPI غير مستقر",
               "months": len(wet), "spearman_pooled": IM.spearman([p[2] for p in wet], [p[3] for p in wet]),
               "class_agreement": {str(c): H.skill([(f"{m}-15", a <= c, b <= c) for _, m, a, b in wet]) for c in SPI_CLASSES}}
    return {"wet_season_nov_apr": wet_out, "months": len(pairs), "spearman_pooled": IM.spearman([p[2] for p in pairs], [p[3] for p in pairs]),
            "spearman_median_governorate": rs[len(rs) // 2] if rs else None, "by_governorate": by_gov, "class_agreement": agree}


def risk_compare(ours, risk):
    rows = []
    for g, s in ours.items():
        for m, lv in s["level"].items():
            if m in risk.get(g, {}):
                rows.append((f"{m}-15", lv >= 2, risk[g][m] >= 2))
    return H.skill(rows)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"done": []}
    if not a.offline:
        store = fetch(store, govs)
    gpcc = {}
    for day, vals in store.get("spg03", {}).items():
        for g, v in vals.items():
            if v is not None:
                gpcc.setdefault(g, {})[day[:7]] = v
    ours = our_series(cfg, govs)
    out = {"_note": "جفاف المنظومة مقابل مرصد الجفاف العالمي (GDO). قياس فقط، لا يغيّر عتبة. يولّده verify_gdo.py.",
           "generated": date.today().isoformat(),
           "source": "Copernicus Emergency Management Service – Global Drought Observatory (JRC): GPCC SPI-3 (spg03)، Risk of Drought Impact for Agriculture (rdria)",
           "spi3_vs_gpcc": spi_compare(ours, gpcc), "level2_vs_rdria": risk_compare(ours, monthly_max(store.get("rdria", {})))}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    s = out["spi3_vs_gpcc"]
    print("SPI-3: أشهر", s["months"], "رتب مجمّع", s["spearman_pooled"], "وسيط المحافظات", s["spearman_median_governorate"])
    for c, k in s["class_agreement"].items():
        print(f"  SPI ≤ {c}: POD {k['pod']} {k['pod_ci']} FAR {k['far']} {k['far_ci']}")
    r = out["level2_vs_rdria"]
    print("المستوى 2 مقابل rdria:", r["pod"], r["far"], (r["hits"], r["misses"], r["false_alarms"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
