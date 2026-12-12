"""استيراد WaPOR v3 (FAO) على نقاط الأراضي الزراعية لكل محافظة، منذ 2018.

المنتجات (المستوى 2):
- aeti: التبخر-نتح الفعلي والاعتراض، شهري (mm/month).
- npp:  الإنتاجية الأولية الصافية، شهري (gC/m²/month).
- rsm:  رطوبة التربة النسبية في منطقة الجذور، عشري، ثم متوسط العشريات الثلاث للشهر (كسر 0–1 بعد المعامل).

القراءة من مستوى Overview بدقة ~870 م (متوسط خلايا 100 م)، وهي قريبة من دقة قناع ASIS (1 كم).
النقاط هي نقاط ASIS نفسها (config/asis_cropland_points.json).

السلسلة قصيرة (منذ 2018): تُستخدم للعرض والشذوذ عن متوسط الشهر نفسه، ولا تدخل في مستوى الإنذار.
"""
import json
import re
import ssl
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import cog, cropmask

CATALOG = "https://data.apps.fao.org/gismgr/api/v2/catalog/workspaces/WAPOR-3/mapsets"
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
PRODUCTS = {"aeti": "L2-AETI-M", "npp": "L2-NPP-M", "rsm": "L2-RSM-D"}
TARGET_RES = 0.009   # درجات
MIN_VALID = 0.5      # أقل نسبة نقاط صالحة لقبول متوسط المحافظة
MIN_YEARS = 5        # أقل عدد سنوات سابقة لحساب الشذوذ
MAX_LAG_MONTHS = 3   # أقدم من ذلك: لا تُعرض القيمة كحالة راهنة


def _json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "IQ-AgEWS-wapor/0.1"})
    with urllib.request.urlopen(req, timeout=120, context=ssl.create_default_context()) as r:
        return json.loads(r.read())


def rasters(code, get=_json):
    """{period: {url, scale, offset}} لكل صور المنتج. الصفحات تبدأ من 0 وغير مرتبة، فتُقرأ كلها."""
    out, page = {}, 0
    while True:
        resp = get(f"{CATALOG}/{code}/rasters?paged=true&size=100&page={page}").get("response") or {}
        items = resp if isinstance(resp, list) else resp.get("items", [])
        for i in items:
            m = re.search(r"\.(\d{4}-\d{2}(?:-D[123])?)$", i["code"])
            if m:
                out[m[1]] = {"url": i["downloadUrl"], "scale": i.get("scale") or 1.0, "offset": i.get("offset") or 0.0}
        if not items or (isinstance(resp, dict) and not resp.get("hasNext")):
            return out
        page += 1


def summarize(values, owner, scale, offset, nodata):
    """متوسط القيم الصالحة لكل محافظة. لا متوسط إن قلّت النقاط الصالحة عن MIN_VALID."""
    acc = {}
    for v, gid in zip(values, owner):
        a = acc.setdefault(gid, [0, []])
        a[0] += 1
        if v is not None and v != nodata and v >= 0:
            a[1].append(v * scale + offset)
    return {gid: {"mean": round(sum(v) / len(v), 4), "n": len(v)}
            for gid, (total, v) in acc.items() if v and len(v) >= MIN_VALID * total}


def read_raster(info, pts, owner, retries=3, sleep=time.sleep, opener=cog.COG):
    for attempt in range(retries):
        try:
            c = opener(info["url"])
            return summarize(c.sample(pts, c.level_for(TARGET_RES)), owner, info["scale"], info["offset"], c.nodata)
        except Exception:
            if attempt == retries - 1:
                raise
            sleep(5 * (attempt + 1))


def _path(key):
    return CACHE / f"wapor_{key}.json"


def _load(key):
    p = _path(key)
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def import_archive(products=PRODUCTS, workers=4, log=print, get=_json, reader=read_raster, pool=ProcessPoolExecutor):
    """يسحب الصور الناقصة ويُستأنف. آخر فترتين تُعاد قراءتهما لأن FAO تحدّثهما بعد النشر."""
    # عمليات لا خيوط: فك ضغط LZW بلغة Python يشغل المعالج
    points = cropmask.load()
    if not points:
        raise RuntimeError("لا نقاط أراضٍ زراعية (config/asis_cropland_points.json)")
    CACHE.mkdir(parents=True, exist_ok=True)
    stats = {}
    for key, code in products.items():
        redo = cropmask.outdated(f"wapor_{key}", CACHE) if _load(key) else set()
        stats[key] = _import(key, code, points, workers, log, get, reader, pool)
        if redo:   # تغيّرت النقاط: تجهيز كامل للمحافظات المتأثرة ثم دمج دفعة واحدة
            log(f"  إعادة جلب لتغيّر النقاط: {'، '.join(sorted(redo))}")
            st = _import(f"part_{key}", code, {gid: points[gid] for gid in redo}, workers, log, get, reader, pool)
            if st["failed"]:   # يُستأنف في التشغيل التالي، وتبقى القيم القديمة مستبعدة
                stats[key]["failed"] += st["failed"]
                continue
            main, new = _load(key), _load(f"part_{key}")
            for p in main:
                main[p] = {**{g: v for g, v in main[p].items() if g not in redo}, **{g: v for g, v in new.get(p, {}).items()}}
            _path(key).write_text(json.dumps(main), "utf-8")
        cropmask.stamp(f"wapor_{key}", points, CACHE)
        _path(f"part_{key}").unlink(missing_ok=True)
    return stats


def _import(key, code, points, workers, log, get, reader, pool):
    pts = [p for ps in points.values() for p in ps]
    owner = [gid for gid, ps in points.items() for _ in ps]
    data, avail = _load(key), rasters(code, get)
    latest = set(sorted(avail)[-2:])
    todo = [p for p in sorted(avail) if p not in data or p in latest]
    log(f"  WaPOR {code}: {len(avail)} صورة، ينقص {len(todo)}")
    failed = []
    with pool(workers) as ex:
        jobs = [(p, ex.submit(reader, avail[p], pts, owner)) for p in todo]
        for n, (p, job) in enumerate(jobs, 1):
            try:
                data[p] = job.result()
            except Exception as e:  # noqa: BLE001 – الصورة تُعاد في التشغيل التالي
                failed.append(p)
                log(f"    {p}: {e}")
            if n % 10 == 0 or n == len(jobs):
                _path(key).write_text(json.dumps(data), "utf-8")
                log(f"    {key} {n}/{len(jobs)} ({p})")
    return {"periods": len(data), "failed": failed}


def monthly_series():
    """{key: {gov: {YYYY-MM: value}}}. شهر RSM يُحسب من ثلاث عشريات كاملة فقط."""
    out = {}
    for key in PRODUCTS:
        acc, old = {}, cropmask.outdated(f"wapor_{key}", CACHE)
        for period, rec in _load(key).items():
            for gid, v in rec.items():
                if gid in old:
                    continue
                acc.setdefault(gid, {}).setdefault(period[:7], []).append(v["mean"])
        need = 3 if key == "rsm" else 1
        out[key] = {gid: {m: round(sum(v) / len(v), 4) for m, v in ms.items() if len(v) == need}
                    for gid, ms in acc.items()}
    return out


def context(series, gid, today):
    """{key: شذوذ آخر شهر} للمحافظة، مع stale=True إن تأخر الشهر أكثر من MAX_LAG_MONTHS."""
    out = {}
    for key in PRODUCTS:
        a = latest_anomaly((series or {}).get(key, {}).get(gid))
        if a:
            y, m = map(int, a["month"].split("-"))
            a["stale"] = (today.year - y) * 12 + today.month - m > MAX_LAG_MONTHS
            out[key] = a
    return out


def latest_anomaly(series):
    """آخر شهر مقارنة بمتوسط الشهر نفسه في السنوات السابقة. None للشذوذ إن قلّت السنوات عن MIN_YEARS."""
    if not series:
        return None
    last = max(series)
    prev = [v for m, v in series.items() if m[5:] == last[5:] and m < last]
    mean = sum(prev) / len(prev) if len(prev) >= MIN_YEARS else None
    return {"month": last, "value": series[last], "years": len(prev),
            "mean": round(mean, 4) if mean is not None else None,
            "pct_of_mean": round(100 * series[last] / mean, 1) if mean else None}
