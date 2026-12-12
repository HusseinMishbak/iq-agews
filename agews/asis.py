"""استيراد أرشيف FAO ASIS (منظومة مؤشر الإجهاد الزراعي) للمحافظات العراقية.

المصدر: خدمات الصور العامة لـ FAO على https://asis-esri.fao.org/image/rest/services
(الترخيص: CC BY 4.0، حسب فهرس بيانات FAO).
- VHI_M: مؤشر صحة الغطاء النباتي الشهري، دقة 1 كم، القيم 0–1.
- ASI_D: مؤشر الإجهاد الزراعي العشري للأراضي الزراعية (LC-C)، النسبة المئوية للمساحة
  الزراعية المتأثرة بالجفاف ضمن الوحدة الإدارية. نأخذ العشرية الأخيرة من كل شهر (D3)
  وللموسمين الزراعيين GS1 وGS2.

الطريقة (v2، الافتراضية): نقاط الأراضي الزراعية داخل حدود المحافظة الرسمية
(config/asis_cropland_points.json، انظر agews/cropmask.py)، ثم:
- VHI: متوسط القيم الصالحة، ونسبة الأراضي الزراعية التي يقل فيها VHI عن 0.35.
- ASI: متوسط القيم الصالحة (0–100) لكل موسم، ثم الأعلى بين الموسمين.
الطريقة القديمة (v1): شبكة 5×5 حول مركز المحافظة (±0.3°)، وكانت تقع غالباً على صحراء
في المحافظات الكبيرة. تبقى ملفاتها (asis_vhi.json/asis_asi.json) للرجوع فقط، ولا تُخلط بـ v2.

الأرشيف يُخزن ويُستأنف: التشغيل التالي يسحب الأشهر الجديدة فقط.
"""
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://asis-esri.fao.org/image/rest/services"
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
UA = "IQ-AgEWS-asis/0.1"
OFFSETS = (-0.3, -0.15, 0, 0.15, 0.3)


def _req(url, params, post=False, retries=4):
    ctx = ssl.create_default_context()  # التحقق من الشهادة إلزامي
    body = urllib.parse.urlencode(params).encode()
    for attempt in range(retries):
        try:
            if post:
                req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
            else:
                req = urllib.request.Request(f"{url}?{body.decode()}", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
                d = json.loads(r.read())
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def catalog(service, where):
    items, offset = [], 0
    while True:
        d = _req(f"{BASE}/{service}/ImageServer/query", {
            "where": where, "outFields": "OBJECTID,Name", "returnGeometry": "false",
            "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": 1000, "f": "json"})
        feats = [f["attributes"] for f in d.get("features", [])]
        items += feats
        if len(feats) < 1000:
            return items
        offset += 1000


def grid(govs):
    pts, owner = [], []
    for g in govs:
        for a in OFFSETS:
            for b in OFFSETS:
                pts.append([round(g["lon"] + b, 3), round(g["lat"] + a, 3)])
                owner.append(g["id"])
    return pts, owner


def sample(service, oid, pts):
    d = _req(f"{BASE}/{service}/ImageServer/getSamples", {
        "geometry": json.dumps({"points": pts, "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryMultipoint", "returnFirstValueOnly": "true",
        "mosaicRule": json.dumps({"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": [oid]}),
        "f": "json"}, post=True)
    out = {}
    for s in d.get("samples", []):
        try:
            out[s["locationId"]] = float(s["value"])
        except (TypeError, ValueError, KeyError):
            pass
    return out


def _load(name):
    p = CACHE / name
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def _save(name, obj):
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / name).write_text(json.dumps(obj, ensure_ascii=False), "utf-8")


def cropland_grid(govs, points):
    pts, owner = [], []
    for g in govs:
        for p in points.get(g["id"], []):
            pts.append(p)
            owner.append(g["id"])
    return pts, owner


def sample_many(service, oid, pts, chunk=1000):
    out = {}
    for k in range(0, len(pts), chunk):
        out.update({k + i: v for i, v in sample(service, oid, pts[k:k + chunk]).items()})
    return out


def _files(version):
    return ("asis_vhi.json", "asis_asi.json") if version == 1 else ("asis_vhi_v2.json", "asis_asi_v2.json")


def import_archive(govs, start_year=1991, log=print, points=None):
    """يجلب ما ينقص للجميع، ثم يعيد جلب المحافظات التي تغيّرت نقاطها كاملةً في ملف تجهيز ويدمجها دفعة واحدة."""
    from . import cropmask
    fresh = not _load(_files(2)[0])
    stats = _import(govs, start_year, log, points)
    if points is not None or not cropmask.load():
        return stats
    redo = set() if fresh else cropmask.outdated("asis", CACHE) & {g["id"] for g in govs}
    if redo:
        log(f"  إعادة جلب لتغيّر النقاط: {'، '.join(sorted(redo))}")
        pts = cropmask.load()
        part = tuple(f"part_{f}" for f in _files(2))
        _import([g for g in govs if g["id"] in redo], start_year, log, {gid: pts[gid] for gid in redo}, part)
        for name, pname in zip(_files(2), part):
            main, new = _load(name), _load(pname)
            for month, rec in main.items():   # أشهر الملف الرئيس فقط: شهر جديد يُجلب لاحقاً لكل المحافظات
                for gid in redo:
                    rec.pop(gid, None)
                    if gid in new.get(month, {}):
                        rec[gid] = new[month][gid]
            _save(name, main)
    cropmask.stamp("asis", [g["id"] for g in govs], CACHE)
    for f in _files(2):
        (CACHE / f"part_{f}").unlink(missing_ok=True)
    return stats


def _import(govs, start_year, log, points, files=None):
    """يسحب ما ينقص من الأرشيف ويعيد عدد الأشهر الجديدة لكل منتج.

    points: {gov_id: [[lon, lat], ...]} نقاط الأراضي الزراعية (v2). None → يُقرأ من config،
    وإن لم يوجد فالطريقة القديمة (v1)."""
    from . import cropmask
    points = points if points is not None else cropmask.load()
    version = 2 if points else 1
    pts, owner = cropland_grid(govs, points) if points else grid(govs)
    vhi_file, asi_file = files or _files(version)
    log(f"  ASIS v{version}: {len(pts)} نقطة")
    gids = [g["id"] for g in govs]
    stats = {}

    # ---------- VHI الشهري ----------
    vhi = _load(vhi_file)
    items = [i for i in catalog("VHI_M", f"Year>={start_year}") if re.search(r"VHI-M\.(\d{4}-\d{2})$", i["Name"])]
    todo = [i for i in items if re.search(r"(\d{4}-\d{2})$", i["Name"])[1] not in vhi]
    log(f"  ASIS VHI: {len(items)} شهراً في الأرشيف، ينقص {len(todo)}")
    for n, it in enumerate(todo, 1):
        month = re.search(r"(\d{4}-\d{2})$", it["Name"])[1]
        vals = sample_many("VHI_M", it["OBJECTID"], pts)
        rec = {}
        for gid in gids:
            v = [vals[i] for i, o in enumerate(owner) if o == gid and i in vals and 0 <= vals[i] <= 1]
            if v:
                rec[gid] = {"mean": round(sum(v) / len(v), 3), "stress_pct": round(100 * sum(x < 0.35 for x in v) / len(v), 1), "n": len(v)}
        vhi[month] = rec
        if n % 25 == 0 or n == len(todo):
            _save(vhi_file, vhi)
            log(f"    VHI {n}/{len(todo)} (آخرها {month})")
    _save(vhi_file, vhi)
    stats["vhi_months"] = len(vhi)

    # ---------- ASI العشري (العشرية الأخيرة من الشهر، أراضٍ زراعية) ----------
    asi = _load(asi_file)
    items = catalog("ASI_D", f"Year>={start_year} AND Name LIKE '%-D3.%LC-C'")
    rx = re.compile(r"ASI-D\.(\d{4}-\d{2})-D3\.(GS\d)\.LC-C$")
    items = [i for i in items if rx.search(i["Name"])]
    todo = [i for i in items if rx.search(i["Name"])[2] not in asi.get(rx.search(i["Name"])[1], {}).get("_seasons", [])]
    log(f"  ASIS ASI: {len(items)} صورة (شهر × موسم)، ينقص {len(todo)}")
    for n, it in enumerate(todo, 1):
        m = rx.search(it["Name"])
        month, season = m[1], m[2]
        vals = sample_many("ASI_D", it["OBJECTID"], pts)
        rec = asi.setdefault(month, {"_seasons": []})
        for gid in gids:
            v = [vals[i] for i, o in enumerate(owner) if o == gid and i in vals and 0 <= vals[i] <= 100]
            if v:
                rec.setdefault(gid, {})[season] = round(sum(v) / len(v), 1)
        rec["_seasons"].append(season)
        if n % 25 == 0 or n == len(todo):
            _save(asi_file, asi)
            log(f"    ASI {n}/{len(todo)} (آخرها {month} {season})")
    _save(asi_file, asi)
    stats["asi_months"] = len(asi)
    return stats


def monthly_series():
    """إرجاع {vhi: {gov: {YYYY-MM: mean}}, vhi_stress: {...}, asi: {gov: {YYYY-MM: max_season}}, method}.

    v2 (الأراضي الزراعية) إن وُجد أرشيفها، وإلا v1. لا خلط بين الطريقتين."""
    version = 2 if (CACHE / _files(2)[0]).exists() else 1
    vhi, asi = _load(_files(version)[0]), _load(_files(version)[1])
    out = {"vhi": {}, "vhi_stress": {}, "vhi_n": {}, "asi": {},
           "method": "cropland_mask_adm1" if version == 2 else "centroid_grid_5x5"}
    from . import cropmask
    old = cropmask.outdated("asis", CACHE) if version == 2 else set()
    for month, rec in vhi.items():
        for gid, v in rec.items():
            if gid in old:
                continue
            out["vhi"].setdefault(gid, {})[month] = v["mean"]
            out["vhi_stress"].setdefault(gid, {})[month] = v["stress_pct"]
            out["vhi_n"].setdefault(gid, {})[month] = v.get("n", 0)
    for month, rec in asi.items():
        for gid, v in rec.items():
            if gid.startswith("_") or not v or gid in old:
                continue
            out["asi"].setdefault(gid, {})[month] = max(v.values())
    return out
