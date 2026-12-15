#!/usr/bin/env python3
"""مقارنة سياق الفيضان (GloFAS) بخرائط الفيضان الفضائية من NASA (MCDWD_L3، 2003–2025). قياس فقط، لا يغيّر عتبة.

  python3 verify_flood_mcdwd.py             # يجلب الأيام الناقصة ثم يكتب config/flood_mcdwd_verification.json
  python3 verify_flood_mcdwd.py --offline

المرجع: MODIS Global Flood Product المعاد معالجته (MCDWD_L3، الإصدار 61، أرشيف LAADS)، الطبقة Flood_2Day_250m:
  0 لا ماء، 1 ماء يطابق المرجع، 2 فيضان متكرر (موسمي متوقع)، 3 فيضان غير معتاد، 255 بيانات غير كافية.
العينة (مثبتة قبل الحساب): اليوم 15 من كل شهر 2003–2025، وأيام وسط أحداث فيضان EM-DAT في inputs/impact_events.csv إن وُجد.
الحدث المرصود في المحافظة: 25 بكسلاً أو أكثر (نحو 1.5 كم²) من الصنف 3 في مربع ±0.25° حول نقطة النهر،
  بشرط أن يكون نصف المربع على الأقل مرصوداً (غير 255). الصنف 2 يُعدّ ثانوياً.
الإنذار: اليوم مشمول بإنذار إذا بلغ مستوى الفيضان في المحاكاة 2 أو أكثر في أي يوم من الثلاثين السابقة له
  (المستوى في المحاكاة ذروة الثلاثين يوماً التالية). الصدفة: نسبة الأيام المشمولة بإنذار من كل الأيام المرصودة.
حدود: يوم واحد يمثّل الشهر، والغيوم تحجب الرصد، ومحاكاة الفيضان على تصريف GloFAS المعاد تحليله (التقاط لا مهلة).
"""
import argparse
import contextlib
import csv
import io
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from agews import horizon as H
from agews import imerg, mcd64, net
from agews import performance as PF

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "mcdwd_iraq.json"
OUT = ROOT / "config" / "flood_mcdwd_verification.json"
LAADS = "https://ladsweb.modaps.eosdis.nasa.gov/api/v2/content"
LAYER = b"Flood_2Day_250m"
N250 = 4800
BOX = 0.25
MIN_FLOOD = 25
MIN_VALID = 0.5
WINDOW = 30
UA = "IQ-AgEWS/verify"


def lonlat_pixel(lon, lat, n=N250):
    """(بلاطة، صف، عمود) لنقطة على شبكة MODIS الجيبية."""
    y = lat / 180 * math.pi * mcd64.R
    x = lon / 180 * math.pi * mcd64.R * math.cos(lat / 180 * math.pi)
    fx, fy = (x - mcd64.X0) / mcd64.TILE, (mcd64.Y0 - y) / mcd64.TILE
    h, v = int(fx), int(fy)
    return f"h{h:02d}v{v:02d}", int((fy - v) * n), int((fx - h) * n)


def boxes(govs, n=N250):
    """{محافظة: {بلاطة: [فهارس البكسلات]}} لمربع ±BOX حول نقطة النهر."""
    out = {}
    for g in govs:
        if not g.get("river_point"):
            continue
        lat0, lon0 = g["river_point"]
        step = 0.0025
        cells = {}
        k = int(BOX / step)
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                t, r, c = lonlat_pixel(lon0 + j * step, lat0 + i * step, n)
                cells.setdefault(t, set()).add(r * n + c)
        out[g["id"]] = {t: sorted(v) for t, v in cells.items()}
    return out


def listing(path, tok):
    r = net.with_retry(lambda: net.request(f"{LAADS}/details/allData/61/MCDWD_L3/{path}", params={"fields": "all", "formats": "json"},
                                           headers={"Authorization": f"Bearer {tok}"}, ua=UA))
    return r.json().get("content", [])


def day_counts(day, tiles, box, tok):
    """{محافظة: [فيضان غير معتاد، فيضان متكرر، مرصود، المجموع]} ليوم واحد."""
    files = {f["name"].split(".")[2]: f["downloadsLink"] for f in listing(f"{day.year}/{day.timetuple().tm_yday:03d}", tok)
             if f["name"].split(".")[2] in tiles}
    grids = {}
    for t, url in files.items():
        try:
            body = net.with_retry(lambda: net.request(url, headers={"Authorization": f"Bearer {tok}"}, ua=UA, timeout=300)).body
        except net.HttpError as e:
            raise RuntimeError(str(e).replace(tok, "<TOKEN>")) from None
        if body[:4] != b"\x0e\x03\x13\x01":
            raise RuntimeError("أعاد LAADS صفحة لا ملف HDF4 (تطبيق LAADS غير مفوّض؟)")
        grids[t] = mcd64.sds(body, LAYER)
    out = {}
    for g, by_tile in box.items():
        c = [0, 0, 0, 0]
        for t, idx in by_tile.items():
            if t not in grids:
                c[3] += len(idx)
                continue
            for i in idx:
                v = grids[t][i]
                c[0] += v == 3
                c[1] += v == 2
                c[2] += v != 255
                c[3] += 1
        out[g] = c
    return out


def sample_days(first=2003, last=2025, events=None):
    days = {date(y, m, 15) for y in range(first, last + 1) for m in range(1, 13)}
    for a, b in events or []:
        mid = a + (b - a) / 2
        if first <= mid.year <= last:
            days.add(mid)
    return sorted(days)


def emdat_floods(path=ROOT / "inputs" / "impact_events.csv"):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return sorted({(date.fromisoformat(r["start"]), date.fromisoformat(r["end"])) for r in csv.DictReader(f) if r["hazard"] == "flood"})


def fetch(store, govs, days, log=print):
    tok = imerg.token()
    box = boxes(govs)
    tiles = {t for b in box.values() for t in b}
    todo = [d for d in days if d.isoformat() not in store["days"]]
    log(f"MCDWD_L3: الناقص {len(todo)} يوماً، البلاطات {sorted(tiles)}", flush=True)
    pool = ThreadPoolExecutor(8)
    for i, (d, res) in enumerate(zip(todo, pool.map(lambda x: day_counts(x, tiles, box, tok), todo)), 1):
        store["days"][d.isoformat()] = res
        if i % 10 == 0 or i == len(todo):
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
            log(f"  {i}/{len(todo)} {d}", flush=True)
    return store


def observed(c, kind=0):
    """True/False إن كان المربع مرصوداً بما يكفي، وإلا None."""
    if not c or c[3] == 0 or c[2] / c[3] < MIN_VALID:
        return None
    return c[kind] >= MIN_FLOOD


def covered(levels, d, at=2):
    return any(levels.get((d - timedelta(days=k)).isoformat(), 0) >= at for k in range(WINDOW))


def compare(store, flood_levels, kind=0):
    out = {}
    for at in (2, 3):
        rows, alerted, total = [], 0, 0
        for day, by_gov in store["days"].items():
            d = date.fromisoformat(day)
            for g, c in by_gov.items():
                ob = observed(c, kind)
                lv = flood_levels.get(g)
                if ob is None or not lv:
                    continue
                al = covered(lv, d, at)
                rows.append((day, al, ob))
                alerted += al
                total += 1
        s = H.skill(rows)
        s["alerted_share"] = round(alerted / total, 3) if total else None
        s["observed_flood_share"] = round(sum(r[2] for r in rows) / total, 3) if total else None
        out[str(at)] = s
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"days": {}}
    if not a.offline:
        store = fetch(store, govs, sample_days(events=emdat_floods()))
    daily = {}
    with contextlib.redirect_stdout(io.StringIO()):
        PF.hazard_hindcasts(cfg, govs, levels=daily, only="flood")
    fl = daily.get("flood", {})
    valid = sum(observed(c) is not None for v in store["days"].values() for c in v.values())
    out = {"_note": "سياق الفيضان (GloFAS) مقابل خرائط فيضان MODIS المعاد معالجتها (MCDWD_L3). قياس فقط، لا يغيّر عتبة. يولّده verify_flood_mcdwd.py.",
           "generated": date.today().isoformat(), "source": "NASA LANCE/LAADS MCDWD_L3 C61 (Flood_2Day_250m)، 2003–2025",
           "params": {"box_deg": BOX, "min_flood_pixels": MIN_FLOOD, "min_valid_share": MIN_VALID, "window_days": WINDOW},
           "sample_days": len(store["days"]), "observed_governorate_days": valid,
           "unusual_flood": compare(store, fl, 0), "recurring_flood_secondary": compare(store, fl, 1)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("أيام", out["sample_days"], "محافظة-يوم مرصودة", valid)
    for k in ("unusual_flood", "recurring_flood_secondary"):
        for at, s in out[k].items():
            print(f"{k} L{at}: POD {s['pod']} {s['pod_ci']} FAR {s['far']} {s['far_ci']} مشمول {s['alerted_share']} فيضان {s['observed_flood_share']} ({s['hits']}/{s['misses']}/{s['false_alarms']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
