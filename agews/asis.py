"""استيراد أرشيف FAO ASIS (منظومة مؤشر الإجهاد الزراعي) للمحافظات العراقية.

المصدر: خدمات الصور العامة لـ FAO على https://asis-esri.fao.org/image/rest/services
(الترخيص: CC BY 4.0، حسب فهرس بيانات FAO).
- VHI_M: مؤشر صحة الغطاء النباتي الشهري، دقة 1 كم، القيم 0–1.
- ASI_D: مؤشر الإجهاد الزراعي العشري للأراضي الزراعية (LC-C)، النسبة المئوية للمساحة
  الزراعية المتأثرة بالجفاف ضمن الوحدة الإدارية. نأخذ العشرية الأخيرة من كل شهر (D3)
  وللموسمين الزراعيين GS1 وGS2.

الطريقة: شبكة 5×5 نقاط حول مركز كل محافظة (±0.3°)، ثم:
- VHI: متوسط القيم الصالحة، ونسبة النقاط التي يقل فيها VHI عن 0.35.
- ASI: متوسط القيم الصالحة (0–100) لكل موسم، ثم الأعلى بين الموسمين.
هذا تقريب نقطي وليس متوسطاً على حدود المحافظة الرسمية. يُستبدل بالحدود حين تتوفر.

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


def import_archive(govs, start_year=1991, log=print):
    """يسحب ما ينقص من الأرشيف ويعيد عدد الأشهر الجديدة لكل منتج."""
    pts, owner = grid(govs)
    gids = [g["id"] for g in govs]
    stats = {}

    # ---------- VHI الشهري ----------
    vhi = _load("asis_vhi.json")
    items = [i for i in catalog("VHI_M", f"Year>={start_year}") if re.search(r"VHI-M\.(\d{4}-\d{2})$", i["Name"])]
    todo = [i for i in items if re.search(r"(\d{4}-\d{2})$", i["Name"])[1] not in vhi]
    log(f"  ASIS VHI: {len(items)} شهراً في الأرشيف، ينقص {len(todo)}")
    for n, it in enumerate(todo, 1):
        month = re.search(r"(\d{4}-\d{2})$", it["Name"])[1]
        vals = sample("VHI_M", it["OBJECTID"], pts)
        rec = {}
        for gid in gids:
            v = [vals[i] for i, o in enumerate(owner) if o == gid and i in vals and 0 <= vals[i] <= 1]
            if v:
                rec[gid] = {"mean": round(sum(v) / len(v), 3), "stress_pct": round(100 * sum(x < 0.35 for x in v) / len(v), 1), "n": len(v)}
        vhi[month] = rec
        if n % 25 == 0 or n == len(todo):
            _save("asis_vhi.json", vhi)
            log(f"    VHI {n}/{len(todo)} (آخرها {month})")
    _save("asis_vhi.json", vhi)
    stats["vhi_months"] = len(vhi)

    # ---------- ASI العشري (العشرية الأخيرة من الشهر، أراضٍ زراعية) ----------
    asi = _load("asis_asi.json")
    items = catalog("ASI_D", f"Year>={start_year} AND Name LIKE '%-D3.%LC-C'")
    rx = re.compile(r"ASI-D\.(\d{4}-\d{2})-D3\.(GS\d)\.LC-C$")
    items = [i for i in items if rx.search(i["Name"])]
    todo = [i for i in items if rx.search(i["Name"])[2] not in asi.get(rx.search(i["Name"])[1], {}).get("_seasons", [])]
    log(f"  ASIS ASI: {len(items)} صورة (شهر × موسم)، ينقص {len(todo)}")
    for n, it in enumerate(todo, 1):
        m = rx.search(it["Name"])
        month, season = m[1], m[2]
        vals = sample("ASI_D", it["OBJECTID"], pts)
        rec = asi.setdefault(month, {"_seasons": []})
        for gid in gids:
            v = [vals[i] for i, o in enumerate(owner) if o == gid and i in vals and 0 <= vals[i] <= 100]
            if v:
                rec.setdefault(gid, {})[season] = round(sum(v) / len(v), 1)
        rec["_seasons"].append(season)
        if n % 25 == 0 or n == len(todo):
            _save("asis_asi.json", asi)
            log(f"    ASI {n}/{len(todo)} (آخرها {month} {season})")
    _save("asis_asi.json", asi)
    stats["asi_months"] = len(asi)
    return stats


def monthly_series():
    """إرجاع {vhi: {gov: {YYYY-MM: mean}}, vhi_stress: {...}, asi: {gov: {YYYY-MM: max_season}}}."""
    vhi, asi = _load("asis_vhi.json"), _load("asis_asi.json")
    out = {"vhi": {}, "vhi_stress": {}, "asi": {}}
    for month, rec in vhi.items():
        for gid, v in rec.items():
            out["vhi"].setdefault(gid, {})[month] = v["mean"]
            out["vhi_stress"].setdefault(gid, {})[month] = v["stress_pct"]
    for month, rec in asi.items():
        for gid, v in rec.items():
            if gid.startswith("_") or not v:
                continue
            out["asi"].setdefault(gid, {})[month] = max(v.values())
    return out
