#!/usr/bin/env python3
"""مقارنة مستويات الغبار من CAMS (محاكاة التشغيل) بالقاعدة نفسها مطبقة على إعادة تحليل MERRA-2. قياس فقط.

  python3 verify_dust_merra2.py             # يجلب الأيام الناقصة ثم يكتب config/dust_merra2_verification.json
  python3 verify_dust_merra2.py --offline

MERRA-2 (NASA GMAO، M2T1NXAER): تركيز الغبار السطحي DUSMASS كل ساعة على شبكة 0.5°×0.625°.
  يؤخذ أقصى اليوم في خلية مركز المحافظة (النقطة نفسها التي يُجلب لها أرشيف CAMS).
  التنزيل عبر OPeNDAP في Earthdata Cloud برمز Earthdata المحفوظ، ولا يظهر الرمز.
القاعدة واحدة للنموذجين (indicators.dust_climatology وdust_indicators وتقييم hazards.json):
  كل نموذج يُقاس على مئينات مناخه في الفترة نفسها منذ 2022-08-04، ونافذة 4 أيام.
  فالمقارنة تسأل: هل يرى نموذج آخر مستقل الأيام نفسها استثنائية؟
حدود: MERRA-2 إعادة تحليل تستوعب عمق الهباء من الأقمار، لا رصد سطحي. والفترة نحو 4 سنوات.
"""
import argparse
import contextlib
import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from agews import horizon as H
from agews import imerg, net
from agews import indicators as I
from agews import performance as PF
from agews.triggers import evaluate

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "merra2_dust.json"
OUT = ROOT / "config" / "dust_merra2_verification.json"
COLLECTION = "C1276812830-GES_DISC"
CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"
OPENDAP = "https://opendap.earthdata.nasa.gov/collections/" + COLLECTION + "/granules/"
LAT0, DLAT, LON0, DLON = -90.0, 0.5, -180.0, 0.625
J = (238, 255)                    # 29.0–37.5° شمالاً
I_ = (350, 366)                   # 38.75–48.75° شرقاً
UA = "IQ-AgEWS/verify"
ROW = re.compile(r"^DUSMASS\.DUSMASS\[DUSMASS\.time=(\d+)\]\[DUSMASS\.lat=(-?[\d.]+)\],\s*(.+)$")


def cell(lat, lon):
    return round((lat - LAT0) / DLAT), round((lon - LON0) / DLON)


def parse(text):
    """{(lat_i, lon_i): أقصى DUSMASS في اليوم بالميكروغرام/م³}."""
    lons = None
    out = {}
    for line in text.splitlines():
        if line.startswith("DUSMASS.lon,"):
            lons = [float(x) for x in line.split(",")[1:]]
            continue
        m = ROW.match(line)
        if not m or lons is None:
            continue
        j = round((float(m[2]) - LAT0) / DLAT)
        for k, v in enumerate(m[3].split(",")):
            key = (j, round((lons[k] - LON0) / DLON))
            val = float(v) * 1e9
            if val >= 0 and val > out.get(key, -1):
                out[key] = val
    return out


def granules(month, get=None):
    """{يوم ISO: اسم الملفة في CMR} لشهر YYYY-MM (يختلف رقم الإصدار 400 و401 بين الأشهر)."""
    get = get or (lambda p: net.with_retry(lambda: net.request(CMR, params=p, ua=UA)).json())
    y, m = map(int, month.split("-"))
    end = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1))
    doc = get({"collection_concept_id": COLLECTION, "temporal": f"{month}-01T00:00:00Z,{end}T23:59:59Z", "page_size": 40})
    out = {}
    for e in doc["feed"]["entry"]:
        d = re.search(r"\.(\d{8})\.nc4$", e["title"])
        if d:
            out[f"{d[1][:4]}-{d[1][4:6]}-{d[1][6:]}"] = e["title"]
    return out


def fetch_day(title, tok):
    url = (OPENDAP + title.replace(":", "%3A") + f".ascii?DUSMASS%5B0:23%5D%5B{J[0]}:{J[1]}%5D%5B{I_[0]}:{I_[1]}%5D")
    try:
        r = net.with_retry(lambda: net.request(url, headers={"Authorization": f"Bearer {tok}"}, ua=UA, timeout=180))
    except net.HttpError as e:
        raise RuntimeError(str(e).replace(tok, "<TOKEN>")) from None
    return parse(r.text())


def fetch(store, govs, start, log=print):
    tok = imerg.token()
    if not tok:
        raise SystemExit("لا رمز Earthdata في ~/.earthdata_token")
    cells = {g["id"]: cell(g["lat"], g["lon"]) for g in govs}
    d, months = start, []
    while d < date.today():
        months.append(d.strftime("%Y-%m"))
        d = (d.replace(day=1) + timedelta(days=32)).replace(day=1)
    todo = []
    for m in months:
        for day, title in sorted(granules(m).items()):
            if day >= start.isoformat() and day not in store["days"]:
                todo.append((day, title))
    log(f"MERRA-2: الناقص {len(todo)} يوماً", flush=True)
    pool = ThreadPoolExecutor(8)
    for i, ((day, _), grid) in enumerate(zip(todo, pool.map(lambda x: fetch_day(x[1], tok), todo)), 1):
        store["days"][day] = {g: round(grid[c], 2) for g, c in cells.items() if c in grid}
        if i % 60 == 0 or i == len(todo):
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
            log(f"  {i}/{len(todo)} {day}", flush=True)
    return store


def merra_levels(store, gov, hazard, labels):
    """مستويات الغبار من MERRA-2 بالقاعدة نفسها (نافذة 4 أيام، مئينات مناخ MERRA-2 منذ 2022-08-04)."""
    days = sorted(d for d in store["days"] if gov in store["days"][d])
    hist = {"time": days, "dust": [store["days"][d][gov] for d in days]}
    clim = I.dust_climatology(hist)
    if not clim:
        return {}
    out = {}
    for i in range(len(days) - PF.DUST_WINDOW + 1):
        w = hist["dust"][i:i + PF.DUST_WINDOW]
        if days[i + PF.DUST_WINDOW - 1] != (date.fromisoformat(days[i]) + timedelta(days=PF.DUST_WINDOW - 1)).isoformat():
            continue                                       # أيام ناقصة في النافذة
        out[days[i]] = evaluate(hazard, I.dust_indicators({"dust": w}, clim), labels)["level"]
    return out


def compare(cams, merra):
    rows = {str(L): [] for L in (1, 2, 3)}
    for g, s in cams.items():
        for d, lv in s.items():
            if d in merra.get(g, {}):
                for L in (1, 2, 3):
                    rows[str(L)].append((d, lv >= L, merra[g][d] >= L))
    return {L: H.skill(r) for L, r in rows.items()}


def daily_rank(store, govs):
    """ارتباط الرتب بين أقصى الغبار اليومي في CAMS وMERRA-2، لكل محافظة."""
    from agews import impact as IM
    out = {}
    for g in govs:
        p = ROOT / "data" / "cache" / f"dust_hist_{g['id']}.json"
        if not p.exists():
            continue
        h = json.loads(p.read_text("utf-8"))
        pairs = [(v, store["days"][t][g["id"]]) for t, v in zip(h["time"], h["dust"])
                 if v is not None and t in store["days"] and g["id"] in store["days"][t]]
        if len(pairs) >= 365:
            out[g["id"]] = {"days": len(pairs), "spearman": IM.spearman([a for a, _ in pairs], [b for _, b in pairs])}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"days": {}}
    if not a.offline:
        store = fetch(store, govs, date.fromisoformat(I.DUST_MODEL_SINCE))
    daily = {}
    with contextlib.redirect_stdout(io.StringIO()):
        PF.hazard_hindcasts(cfg, govs, levels=daily, only="dust")
    cams = daily.get("dust", {})
    merra = {g: merra_levels(store, g, cfg["hazards"]["dust"], cfg["indicators"]) for g in cams}
    days = sorted(store["days"])
    out = {"_note": "مستويات الغبار من CAMS مقابل القاعدة نفسها على MERRA-2. قياس فقط، لا يغيّر عتبة. يولّده verify_dust_merra2.py.",
           "generated": date.today().isoformat(), "period": [days[0], days[-1]] if days else None,
           "source": "NASA GMAO MERRA-2 M2T1NXAER v5.12.4 (DUSMASS)، عبر GES DISC",
           "all": compare(cams, merra), "by_governorate": {}, "daily_rank": daily_rank(store, govs)}
    for g in cams:
        out["by_governorate"][g] = compare({g: cams[g]}, {g: merra.get(g, {})})["2"]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for L, s in out["all"].items():
        print(f"L{L}: POD {s['pod']} {s['pod_ci']} FAR {s['far']} {s['far_ci']} ({s['hits']}/{s['misses']}/{s['false_alarms']})")
    r = [v["spearman"] for v in out["daily_rank"].values() if v["spearman"] is not None]
    print("ارتباط يومي (وسيط المحافظات):", sorted(r)[len(r) // 2] if r else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
