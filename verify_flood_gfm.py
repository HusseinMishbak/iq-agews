#!/usr/bin/env python3
"""مقارنة سياق الفيضان (GloFAS) بخرائط الفيضان الرادارية من Copernicus GFM (Sentinel-1، 2015–2025). قياس فقط، لا يغيّر عتبة.

  python3 verify_flood_gfm.py             # يجلب الأشهر الناقصة ثم يكتب config/flood_gfm_verification.json
  python3 verify_flood_gfm.py --offline

لماذا: قياس MCDWD_L3 (verify_flood_mcdwd.py) اعتمد على MODIS البصري، والغيوم تحجب نصف الأيام. GFM مستشعر مختلف
  (رادار Sentinel-1 بدقة 20 م، لا يحجبه الغيم)، ومستقل عن نموذج GloFAS. الطريقة منقولة من قياس MCDWD كما هي، ومثبتة قبل الحساب:

المرجع: أرشيف GFM في Copernicus EMS (STAC: stac.eodc.eu، المجموعة GFM)، الطبقتان:
  ensemble_flood_extent: 0 لا فيضان، 1 فيضان (ماء خارج قناع الماء المرجعي الشهري)، 255 بلا بيانات.
  exclusion_mask: 1 بكسل مستبعد (ظل رادار، رمال، عمران...)، فيُعدّ غير مرصود.
العينة: لكل محافظة ولكل شهر 2015–2025، أقرب مرور لـ Sentinel-1 إلى اليوم 15 من الشهر يكون فيه نصف المربع على الأقل مرصوداً
  (المرور = المقاطع المتتالية في المدار نفسه خلال ساعة). يُجرَّب بالترتيب حتى 6 مرورات؛ إن لم يصلح أيّ منها فالشهر غير مرصود.
  وأيام وسط أحداث فيضان EM-DAT في inputs/impact_events.csv إن وُجد (أقرب مرور صالح خلال ±6 أيام).
المربع: نقاط شبكة 0.0025° في ±0.25° حول نقطة النهر، كشبكة MCDWD تماماً (40,401 نقطة)؛ تُقرأ قيمة بكسل GFM عند كل نقطة.
  فكل نقطة تمثّل نحو 0.0625 كم²، و25 نقطة فيضان ≈ 1.5 كم² كما في MCDWD.
الحدث المرصود: 25 نقطة فيضان أو أكثر، بشرط أن يكون نصف النقاط على الأقل مرصوداً.
الإنذار: اليوم مشمول بإنذار إذا بلغ مستوى الفيضان في المحاكاة 2 أو أكثر في أي يوم من الثلاثين السابقة له (كـ MCDWD).
حدود: مرور واحد يمثّل الشهر؛ GFM يقيس الماء الظاهر لا الغمر تحت النبات الكثيف؛ ولا يمثّل الأهوار الدائمة (في القناع المرجعي).
الإسقاط: شبكة Equi7 (تساوي المسافات السمتي على مجسّم WGS84)، ومعاملاتها تُقرأ من بيانات كل ملف (proj:wkt2).
فك ضغط ZSTD يحتاج حزمة zstandard (للتحقق فقط؛ التشغيل اليومي لا يحتاجها).
"""
import argparse
import contextlib
import io
import json
import math
import re
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import verify_flood_mcdwd as M
from agews import cog, net
from agews import performance as PF

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache" / "gfm_iraq.json"
OUT = ROOT / "config" / "flood_gfm_verification.json"
STAC = "https://stac.eodc.eu/api/v1/search"
UA = "IQ-AgEWS/verify"
FIRST, LAST = 2015, 2025
STEP = 0.0025
MAX_TRIES = 6
EVENT_DAYS = 6
SLOT_THREADS = 4
FLOOD, EXCL = "ensemble_flood_extent", "exclusion_mask"
A_WGS, F_WGS = 6378137.0, 1 / 298.257223563


# ------------------------------------------------------------------ الإسقاط (Equi7)

def geodesic(lat1, lon1, lat2, lon2):
    """المسافة (م) والسمت (راديان) على مجسّم WGS84 (Vincenty العكسية)."""
    a, f = A_WGS, F_WGS
    b = a * (1 - f)
    L = math.radians(lon2 - lon1)
    u1 = math.atan((1 - f) * math.tan(math.radians(lat1)))
    u2 = math.atan((1 - f) * math.tan(math.radians(lat2)))
    s1, c1, s2, c2 = math.sin(u1), math.cos(u1), math.sin(u2), math.cos(u2)
    lam = L
    for _ in range(200):
        sl, cl = math.sin(lam), math.cos(lam)
        ss = math.hypot(c2 * sl, c1 * s2 - s1 * c2 * cl)
        if ss == 0:
            return 0.0, 0.0
        cs = s1 * s2 + c1 * c2 * cl
        sig = math.atan2(ss, cs)
        sa = c1 * c2 * sl / ss
        c2a = 1 - sa * sa
        c2m = cs - 2 * s1 * s2 / c2a if c2a else 0.0
        C = f / 16 * c2a * (4 + f * (4 - 3 * c2a))
        prev, lam = lam, L + (1 - C) * f * sa * (sig + C * ss * (c2m + C * cs * (-1 + 2 * c2m * c2m)))
        if abs(lam - prev) < 1e-12:
            break
    u = c2a * (a * a - b * b) / (b * b)
    A = 1 + u / 16384 * (4096 + u * (-768 + u * (320 - 175 * u)))
    B = u / 1024 * (256 + u * (-128 + u * (74 - 47 * u)))
    ds = B * ss * (c2m + B / 4 * (cs * (-1 + 2 * c2m ** 2) - B / 6 * c2m * (-3 + 4 * ss ** 2) * (-3 + 4 * c2m ** 2)))
    az = math.atan2(c2 * math.sin(lam), c1 * s2 - s1 * c2 * math.cos(lam))
    return b * A * (sig - ds), az


def aeqd_params(wkt):
    """(خط عرض المركز، خط طوله، الإزاحة الشرقية، الإزاحة الشمالية) من WKT."""
    def p(name):
        m = re.search(rf'PARAMETER\["{name}",\s*([-0-9.eE]+)\]', wkt)
        if not m:
            raise ValueError(f"WKT بلا {name}")
        return float(m.group(1))
    if "Azimuthal_Equidistant" not in wkt:
        raise ValueError("إسقاط غير متوقع (ليس Equi7)")
    return p("latitude_of_center"), p("longitude_of_center"), p("false_easting"), p("false_northing")


def project(lon, lat, params):
    lat0, lon0, fe, fn = params
    s, az = geodesic(lat0, lon0, lat, lon)
    return fe + s * math.sin(az), fn + s * math.cos(az)


def box_points(lat0, lon0, box=M.BOX, step=STEP):
    k = int(round(box / step))
    return [(lon0 + j * step, lat0 + i * step) for i in range(-k, k + 1) for j in range(-k, k + 1)]


# ------------------------------------------------------------------ الفهرس (STAC)

_WKT = {}


def slim(f):
    """يبقي من العنصر ما تحتاجه القراءة فقط (الوقت، الإسقاط، رابطا الطبقتين)، فذاكرة البحث تبقى صغيرة."""
    pr = f["properties"]
    wkt = _WKT.setdefault(pr["proj:wkt2"], pr["proj:wkt2"])
    return {"properties": {"datetime": pr["datetime"], "proj:wkt2": wkt,
                           "proj:transform": pr["proj:transform"], "proj:shape": pr["proj:shape"]},
            "assets": {a: {"href": f["assets"][a]["href"]} for a in (FLOOD, EXCL) if a in f["assets"]}}


def search(bbox, start, end, log=print):
    """كل عناصر GFM التي تقاطع المربع، بالصفحات."""
    body = {"collections": ["GFM"], "bbox": bbox, "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z", "limit": 500}
    out, url = [], STAC
    while url:
        r = net.with_retry(lambda: net.request(url, json_body=body, ua=UA, timeout=180)).json()
        out += [slim(f) for f in r.get("features", [])]
        nxt = next((l for l in r.get("links", []) if l.get("rel") == "next"), None)
        url, body = (nxt["href"], nxt.get("body", body)) if nxt else (None, None)
    return out


def passes(items):
    """{مفتاح المرور: [عناصر]}. المرور: اليوم + الساعة UTC (مقاطع المدار نفسه)."""
    out = {}
    for f in items:
        t = f["properties"]["datetime"]
        out.setdefault(t[:13], []).append(f)
    return out


def pass_day(key):
    return date.fromisoformat(key[:10])


def candidates(keys, target, lo, hi, n=MAX_TRIES):
    """مفاتيح المرورات في [lo، hi] مرتبة بالقرب من اليوم الهدف."""
    ks = [k for k in keys if lo <= pass_day(k) <= hi]
    return sorted(ks, key=lambda k: (abs((pass_day(k) - target).days), k))[:n]


# ------------------------------------------------------------------ القراءة

def retry_reset(fn, tries=5, sleep=time.sleep):
    """net.with_retry، ومعه إعادة عند انقطاع الاتصال (Connection reset)، خاماً أو داخل COGError."""
    for k in range(tries):
        try:
            return net.with_retry(fn)
        except (cog.COGError, OSError) as e:
            if (isinstance(e, cog.COGError) and "تعذر الاتصال" not in str(e)) or k == tries - 1:
                raise
            sleep(10 * (k + 1))


class Reader:
    """يقرأ قيم البكسلات عند نقاط المربع من ملفات GFM، ويخزّن مواقع النقاط لكل بلاطة."""

    def __init__(self, points):
        self.points = points
        self._idx = {}

    def indices(self, item):
        pr = item["properties"]
        key = (pr["proj:wkt2"], tuple(pr["proj:transform"]), tuple(pr["proj:shape"]))
        if key not in self._idx:
            params = aeqd_params(pr["proj:wkt2"])
            sx, _, x0, _, sy, y0 = pr["proj:transform"][:6]
            h, w = pr["proj:shape"]
            idx = []
            for k, (lon, lat) in enumerate(self.points):
                x, y = project(lon, lat, params)
                c, r = int((x - x0) // sx), int((y - y0) // sy)
                if 0 <= c < w and 0 <= r < h:
                    idx.append((k, c, r))
            self._idx[key] = idx
        return self._idx[key]

    @staticmethod
    def values(url, cells):
        """قيم البكسلات (عمود، صف) من ملف COG بايت واحد للبكسل؛ يُجلب نطاق البلاطات اللازمة بطلب واحد.
        البلاطة تبقى bytes بعد فك الضغط (لا قوائم Python)، فالذاكرة محدودة."""
        c = cog.COG(url)
        ifd = c.ifds[0]
        bits = ifd.get("bits", 8)
        if (bits[0] if isinstance(bits, list) else bits) != 8 or ifd.get("predictor", 1) != 1:
            raise cog.COGError("يُتوقع ملف GFM بايت واحد للبكسل بلا Predictor")
        tw, th = ifd["tile_w"], ifd["tile_h"]
        across = -(-ifd["width"] // tw)
        off, cnt = c._array(ifd, "tile_offsets"), c._array(ifd, "tile_counts")
        need = sorted({(col // tw, row // th) for col, row in cells})
        spans = [(off[ty * across + tx], cnt[ty * across + tx]) for tx, ty in need if cnt[ty * across + tx]]
        if spans:
            a, b = min(o for o, _ in spans), max(o + n for o, n in spans)
            if b - a <= cog.MAX_GROUP:
                c._blocks.append((a, cog.http_range(url, a, b - a)))
        comp = ifd.get("compression", 1)
        tiles = {}
        for tx, ty in need:
            i = ty * across + tx
            if not cnt[i]:
                tiles[(tx, ty)] = None
                continue
            raw = c._bytes(off[i], cnt[i])
            raw = cog.zstd_decode(raw) if comp == 50000 else zlib.decompress(raw) if comp in (8, 32946) else cog.lzw_decode(raw) if comp == 5 else raw
            if len(raw) != tw * th:
                raise cog.COGError(f"حجم بلاطة غير متوقع: {len(raw)}")
            tiles[(tx, ty)] = raw
        out = []
        for col, row in cells:
            t = tiles[(col // tw, row // th)]
            out.append(255 if t is None else t[(row % th) * tw + col % tw])
        return out

    def read_pass(self, items):
        """[فيضان، 0، مرصود، المجموع] لمرور: النقطة مرصودة إن رصدها أي مقطع ولم تُستبعد، وفيضان إن قال ذلك أي مقطع."""
        state = [0] * len(self.points)          # 0 غير مرصود، 1 مرصود بلا فيضان، 2 فيضان
        for it in items:
            if FLOOD not in it["assets"] or EXCL not in it["assets"]:
                continue                        # مقطع بلا قناع استبعاد (بعض مقاطع 2025): يُعدّ غير مرصود
            idx = self.indices(it)
            if not idx:
                continue
            cells = [(c, r) for _, c, r in idx]
            fl = retry_reset(lambda: self.values(it["assets"][FLOOD]["href"], cells))
            if all(f == 255 for f in fl):       # المقطع لا يغطي المربع: لا حاجة إلى قناع الاستبعاد
                continue
            ex = retry_reset(lambda: self.values(it["assets"][EXCL]["href"], cells))
            for (k, _, _), f, e in zip(idx, fl, ex):
                if f == 255 or e == 1:
                    continue
                state[k] = max(state[k], 2 if f == 1 else 1)
        return [state.count(2), 0, sum(s > 0 for s in state), len(state)]


# ------------------------------------------------------------------ العينة

def targets(events=None):
    """[(مفتاح العينة، اليوم الهدف، أول يوم، آخر يوم)]: اليوم 15 من كل شهر، ووسط أحداث EM-DAT."""
    out = []
    for y in range(FIRST, LAST + 1):
        for m in range(1, 13):
            first = date(y, m, 1)
            last = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
            out.append((f"{y}-{m:02d}", date(y, m, 15), first, last))
    for a, b in events or []:
        mid = a + (b - a) / 2
        if FIRST <= mid.year <= LAST:
            out.append((f"ev-{mid.isoformat()}", mid, mid - timedelta(days=EVENT_DAYS), mid + timedelta(days=EVENT_DAYS)))
    return out


def sample_gov(gid, point, tg, log=print, done=None, save=None):
    """{مفتاح العينة: {"pass": مفتاح، "day": تاريخ، "c": العدّ}} لمحافظة واحدة. done: عينات محفوظة تُستكمل."""
    lat0, lon0 = point
    items = search([lon0 - M.BOX, lat0 - M.BOX, lon0 + M.BOX, lat0 + M.BOX], f"{FIRST}-01-01", f"{LAST}-12-31")
    by_pass = passes(items)
    rd = Reader(box_points(lat0, lon0))
    out, lock = dict(done or {}), threading.Lock()

    def slot(key, target, lo, hi):
        rec = {"pass": None, "day": None, "c": None, "tried": 0}
        for pk in candidates(by_pass, target, lo, hi):
            c = rd.read_pass(by_pass[pk])
            rec["tried"] += 1
            if M.observed(c) is not None:
                rec.update({"pass": pk, "day": pass_day(pk).isoformat(), "c": c})
                break
        with lock:
            out[key] = rec
            if save:
                save(gid, out)

    with ThreadPoolExecutor(SLOT_THREADS) as pool:     # أشهر المحافظة الواحدة بالتوازي؛ النتيجة لا تتغير
        list(pool.map(lambda a: slot(*a), [x for x in tg if x[0] not in out]))
    log(f"  {gid}: {len(items)} عنصراً، {len(by_pass)} مروراً، أشهر مرصودة {sum(r['c'] is not None for r in out.values())}/{len(out)}", flush=True)
    return out


def fetch(store, govs, tg, log=print):
    todo = [g for g in govs if g.get("river_point") and set(k for k, *_ in tg) - set(store["govs"].get(g["id"], {}))]
    log(f"GFM: محافظات ناقصة {len(todo)}", flush=True)
    lock, n = threading.Lock(), [0]
    CACHE.parent.mkdir(parents=True, exist_ok=True)

    def save(gid, recs, force=False):
        with lock:
            store["govs"][gid] = dict(recs)
            n[0] += 1
            if force or n[0] % 5 == 0:
                tmp = CACHE.with_suffix(".tmp")
                tmp.write_text(json.dumps(store, ensure_ascii=False), "utf-8")
                tmp.replace(CACHE)
                log(f"  حُفظت {sum(len(v) for v in store['govs'].values())} عينة", flush=True)
    with ThreadPoolExecutor(7) as pool:
        for g, res in zip(todo, pool.map(lambda g: sample_gov(g["id"], g["river_point"], tg, log, store["govs"].get(g["id"]), save), todo)):
            save(g["id"], res, force=True)
    return store


def as_days(store):
    """صيغة MCDWD: {"days": {اليوم: {محافظة: العدّ}}}، لتُعاد مقارنتها بالدالة نفسها."""
    days = {}
    for g, recs in store["govs"].items():
        for rec in recs.values():
            if rec["c"] is not None:
                days.setdefault(rec["day"], {})[g] = rec["c"]
    return {"days": days}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    store = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {"govs": {}}
    events = M.emdat_floods()
    if not a.offline:
        store = fetch(store, govs, targets(events))
    daily = {}
    with contextlib.redirect_stdout(io.StringIO()):
        PF.hazard_hindcasts(cfg, govs, levels=daily, only="flood")
    fl = daily.get("flood", {})
    flat = as_days(store)
    valid = sum(len(v) for v in flat["days"].values())
    months = sum(len(v) for v in store["govs"].values())
    out = {"_note": "سياق الفيضان (GloFAS) مقابل خرائط الفيضان الرادارية Copernicus GFM (Sentinel-1). قياس فقط، لا يغيّر عتبة. يولّده verify_flood_gfm.py.",
           "generated": date.today().isoformat(), "source": f"Copernicus EMS GFM (ensemble_flood_extent، exclusion_mask)، {FIRST}–{LAST}",
           "params": {"box_deg": M.BOX, "grid_step_deg": STEP, "min_flood_points": M.MIN_FLOOD, "min_valid_share": M.MIN_VALID,
                      "window_days": M.WINDOW, "max_passes_tried": MAX_TRIES},
           "emdat_event_samples": len(events), "sample_slots": months, "observed_governorate_days": valid,
           "flood": M.compare(flat, fl, 0)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("عينات", months, "محافظة-يوم مرصودة", valid)
    for at, s in out["flood"].items():
        print(f"GFM L{at}: POD {s['pod']} {s['pod_ci']} FAR {s['far']} {s['far_ci']} مشمول {s['alerted_share']} فيضان {s['observed_flood_share']} ({s['hits']}/{s['misses']}/{s['false_alarms']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
