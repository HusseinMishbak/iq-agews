#!/usr/bin/env python3
"""الجفاف مقابل NDVI على الزراعة المطرية والمروية منفصلتين (قناع GLC_FCS30D). قياس فقط، لا يغيّر عتبة.

  python3 verify_ndvi_irrigation.py             # يبني القناع ويجلب الناقص ثم يكتب config/ndvi_irrigation_verification.json
  python3 verify_ndvi_irrigation.py --offline

القناع: GLC_FCS30D لسنة 2022 بدقة 30 م (Zhang et al., ESSD 2024، CC BY 4.0) من OpenLandMap.
  يُقرأ بطلبات جزئية (HTTP Range) من المستوى الأصلي فقط، لأن مستويات التصغير محسوبة بالمتوسط فتخلط الأصناف.
  لكل بكسل MODIS بدقة 1 كم خمس عينات (المركز وأربع حوله): مطري إذا غلبت الأصناف 10 و11 و12، مروي إذا غلب الصنف 20.
NDVI والجفاف والحدث المرصود كما في verify_drought_ndvi.py، لكل صنف على حدة.
حدود: قناع سنة واحدة (2022) يُطبَّق على كل السنوات، والمحافظة بمضلعها لا بقناع ASIS.
"""
import argparse
import json
import struct
import sys
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import validate_drought as VD
import verify_drought_ndvi as N
from agews import firms, mcd64
from agews import impact as IM

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "mod13a3_iraq_irrigation.json"
MASK = ROOT / "data" / "cache" / "glc_fcs30d_2022_mask.json"
OUT = ROOT / "config" / "ndvi_irrigation_verification.json"
COG = "https://s3.eu-central-1.wasabisys.com/arco/lc_glc.fcs30d_c_30m_s_20220101_20221231_go_epsg.4326_v20231026.tif"
RAINFED, IRRIGATED = {10, 11, 12}, {20}
OFFSETS = ((0, 0), (-0.003, -0.003), (0.003, -0.003), (-0.003, 0.003), (0.003, 0.003))
UA = "IQ-AgEWS/verify"


class Cog:
    """قراءة بلاطات المستوى الأصلي من BigTIFF بطلبات جزئية."""

    def __init__(self, url=COG, opener=None):
        self.url, self.open = url, opener or urllib.request.urlopen
        off = struct.unpack("<Q", self.range(8, 8))[0]
        n = struct.unpack("<Q", self.range(off, 8))[0]
        b = self.range(off + 8, n * 20)
        tags = {}
        for i in range(n):
            tag, typ, cnt = struct.unpack("<HHQ", b[i * 20:i * 20 + 12])
            tags[tag] = (typ, cnt, b[i * 20 + 12:i * 20 + 20])
        if struct.unpack("<H", tags[259][2][:2])[0] != 8:
            raise RuntimeError("ضغط غير متوقع")
        self.w = struct.unpack("<I", tags[256][2][:4])[0]
        self.tw = struct.unpack("<H", tags[322][2][:2])[0]
        self.across = (self.w + self.tw - 1) // self.tw
        self.offs = struct.unpack("<Q", tags[324][2])[0]
        self.bcs, self.bct = struct.unpack("<Q", tags[325][2])[0], tags[325][0]
        tie = struct.unpack("<6d", self.range(struct.unpack("<Q", tags[33922][2])[0], 48))
        scale = struct.unpack("<3d", self.range(struct.unpack("<Q", tags[33550][2])[0], 24))
        self.x0, self.y0, self.dx, self.dy = tie[3], tie[4], scale[0], scale[1]

    def range(self, o, n):
        r = urllib.request.Request(self.url, headers={"Range": f"bytes={o}-{o + n - 1}", "User-Agent": UA})
        for attempt in range(4):
            try:
                return self.open(r, timeout=120).read()
            except OSError:
                if attempt == 3:
                    raise

    def tile(self, key):
        tx, ty = key
        k = ty * self.across + tx
        o = struct.unpack("<Q", self.range(self.offs + 8 * k, 8))[0]
        sz = 8 if self.bct == 16 else 4
        n = struct.unpack("<Q" if sz == 8 else "<I", self.range(self.bcs + sz * k, sz))[0]
        return zlib.decompress(self.range(o, n)) if n else bytes(self.tw * self.tw)

    def locate(self, lon, lat):
        x, y = int((lon - self.x0) / self.dx), int((self.y0 - lat) / self.dy)
        return (x // self.tw, y // self.tw), (y % self.tw) * self.tw + x % self.tw


def classify(codes):
    r = sum(c in RAINFED for c in codes)
    i = sum(c in IRRIGATED for c in codes)
    if max(r, i) * 2 <= len(codes) and max(r, i) < 3:
        return None
    return "rainfed" if r > i else "irrigated" if i > r else None


def build_mask(cog, area, log=print):
    """{بلاطة MODIS: [[فهرس البكسل، المحافظة، الصنف]]}."""
    need = {}
    for tile in mcd64.TILES:
        h, v = mcd64.tile_hv(tile)
        for row in range(N.N1KM):
            for col in range(N.N1KM):
                x, y = mcd64.pixel_lonlat(h, v, row, col, N.N1KM)
                if not (38.7 <= x <= 48.7 and 28.9 <= y <= 37.4):
                    continue
                for dx, dy in OFFSETS:
                    key, pos = cog.locate(x + dx, y + dy)
                    need.setdefault(key, []).append((pos, tile, row * N.N1KM + col))
    log(f"قناع GLC_FCS30D: {len(need)} بلاطة 30 م", flush=True)
    codes = {}
    pool = ThreadPoolExecutor(8)
    for k, (key, data) in enumerate(zip(need, pool.map(cog.tile, need)), 1):
        for pos, tile, idx in need[key]:
            codes.setdefault((tile, idx), []).append(data[pos])
        if k % 100 == 0:
            log(f"  {k}/{len(need)}", flush=True)
    out, cache = {}, {}
    for (tile, idx), c in codes.items():
        cls = classify(c)
        if not cls:
            continue
        h, v = mcd64.tile_hv(tile)
        x, y = mcd64.pixel_lonlat(h, v, idx // N.N1KM, idx % N.N1KM, N.N1KM)
        kk = (round(x, 2), round(y, 2))
        if kk not in cache:
            cache[kk] = area.governorate(*kk)
        if cache[kk]:
            out.setdefault(tile, []).append([idx, cache[kk], cls])
    return out


def fetch(store, mask, log=print):
    cat = mcd64.catalog(f"{N.FIRST_YEAR}-02-01", date.today().isoformat(), product="MOD13A3")
    todo = sorted(k for k in cat if k[0][5:] in N.MONTHS and f"{k[0]}|{k[1]}" not in store["done"])
    log(f"MOD13A3: الناقص {len(todo)} بلاطة", flush=True)
    pool = ThreadPoolExecutor(6)
    for i, ((month, tile), data) in enumerate(zip(todo, pool.map(lambda k: mcd64.download(cat[k]), todo)), 1):
        grid = mcd64.sds(data, N.NDVI)
        for idx, g, cls in mask.get(tile, []):
            val = grid[idx]
            if N.VALID[0] <= val <= N.VALID[1]:
                a = store["sums"].setdefault(cls, {}).setdefault(g, {}).setdefault(month, [0, 0])
                a[0] += val
                a[1] += 1
        store["done"].append(f"{month}|{tile}")
        if i % 12 == 0 or i == len(todo):
            CACHE.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
            log(f"  {i}/{len(todo)} {month} {tile}", flush=True)
    return store


def analyse(store, seasons, levels, zone, min_pixels=50):
    out = {}
    for cls, sums in store["sums"].items():
        pk = N.peaks({"sums": {g: s for g, s in sums.items() if max(n for _, n in s.values()) >= min_pixels}})
        anom = {g: {y: v for y, v in IM.anomalies(s).items() if y >= N.FIRST_YEAR} for g, s in pk.items() if len(s) >= 10}
        events = {g: {"years": set(a) & set(levels.get(g, {})), "dry": N.quintile_events(a)} for g, a in anom.items()}
        res = {"governorates": len(anom), "contingency_L2": N.contingency(levels, events, 2), "by_zone": {}}
        for z in sorted(set(zone.values())):
            ids = {g for g in anom if zone.get(g) == z}
            if not ids:
                continue
            mean = {}
            for g in ids:
                for y, v in anom[g].items():
                    mean.setdefault(y, []).append(v)
            mean = {y: round(sum(v) / len(v), 2) for y, v in mean.items() if len(v) == len(ids)}
            res["by_zone"][z] = {"governorates": sorted(ids), "drought_share_vs_ndvi": IM.compare(IM.drought_share(seasons, only=ids), mean),
                                 "contingency_L2": N.contingency({g: levels[g] for g in ids if g in levels}, events, 2)}
        out[cls] = res
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    if MASK.exists():
        mask = json.loads(MASK.read_text("utf-8"))
    elif a.offline:
        raise SystemExit("لا قناع مخزّن")
    else:
        mask = build_mask(Cog(), firms.Area())
        MASK.write_text(json.dumps(mask), "utf-8")
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"done": [], "sums": {}}
    if not a.offline:
        store = fetch(store, mask)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    zone = {g["id"]: g["zone"] for g in govs}
    seasons = VD.seasons(cfg, govs)
    levels = {g: {int(s[:4]) + 1: lv for s, lv in by.items()} for g, by in seasons.items()}
    counts = {}
    for t, rows in mask.items():
        for _, g, cls in rows:
            counts.setdefault(cls, {}).setdefault(g, 0)
            counts[cls][g] += 1
    out = {"_note": "الجفاف مقابل ذروة NDVI على الزراعة المطرية والمروية منفصلتين (قناع GLC_FCS30D 2022). قياس فقط، لا يغيّر عتبة. يولّده verify_ndvi_irrigation.py.",
           "generated": date.today().isoformat(), "mask_source": "GLC_FCS30D 2022 (Zhang et al. 2024, CC BY 4.0) via OpenLandMap",
           "pixels_1km": counts, "results": analyse(store, seasons, levels, zone)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for cls, r in out["results"].items():
        c = r["contingency_L2"]
        print(cls, "محافظات", r["governorates"], "L2 POD", c["pod"], "FAR", c["far"])
        for z, v in r["by_zone"].items():
            d = v["drought_share_vs_ndvi"]
            print("  ", z, d["rho"], d["ci"], d["widespread_drought"]["mean_anomaly_pct"], d["other"]["mean_anomaly_pct"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
