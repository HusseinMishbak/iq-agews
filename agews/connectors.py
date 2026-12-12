"""موصلات البيانات الخارجية: وزارة البيئة (EIS Iraq، المنصة المناخية) وأي مصدر مشابه.

الأنواع المدعومة: folder | csv_url | geojson_url | rest_json | wfs | arcgis_feature
الأغراض: observations (تدخل القرار عبر مسار الإدخال اليدوي وفحص جودته)،
         context (سياق للتخطيط فقط)، boundaries (حدود إدارية للخريطة).

قواعد أمان ثابتة:
- التحقق من شهادة TLS إلزامي ولا يوجد خيار لتعطيله. لشهادة حكومية خاصة: ca_bundle.
- الأسرار من متغيرات البيئة فقط، ولا تُكتب في ملفات الإعداد.
"""
import csv
import io
import json
import math
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from agews import csvsafe, manual

ROOT = Path(__file__).resolve().parent.parent
UA = "IQ-AgEWS-connector/0.1"
OBS_FIELDS = ["date", "governorate_id", "indicator", "value", "source", "reporter", "note", "report_status", "subject", "district", "area_ha"]


class ConnectorError(Exception):
    pass


# ---------------------------------------------------------------- HTTP
def http_get(url, params=None, auth=None, ca_bundle=None, timeout=60):
    if params:
        url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params)}"
    if not url.lower().startswith("https://"):
        raise ConnectorError(f"يُسمح بـ https فقط: {url}")
    headers = {"User-Agent": UA, "Accept": "application/json, application/xml, text/csv, */*"}
    auth = auth or {"type": "none"}
    if auth.get("type") == "token":
        tok = os.environ.get(auth.get("env", ""))
        if not tok:
            raise ConnectorError(f"متغير البيئة {auth.get('env')} غير مضبوط")
        headers["Authorization"] = f"Bearer {tok}"
    elif auth.get("type") == "basic":
        import base64
        u, p = os.environ.get(auth.get("env_user", "")), os.environ.get(auth.get("env_password", ""))
        if not (u and p):
            raise ConnectorError("بيانات الدخول غير مضبوطة في متغيرات البيئة")
        headers["Authorization"] = "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()
    ctx = ssl.create_default_context(cafile=str(ROOT / ca_bundle) if ca_bundle else None)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout, context=ctx) as r:
            return r.read(), r.headers.get("Content-Type", "")
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise ConnectorError(
                f"فشل التحقق من شهادة TLS للموقع ({reason.verify_message}). "
                "لا يُتجاوز هذا الفحص. يجب أن يجدد مالك الموقع الشهادة، أو يُضاف ca_bundle رسمي.") from e
        raise ConnectorError(f"تعذر الاتصال: {reason}") from e


# ---------------------------------------------------------------- القراءة
def _records_from_geojson(obj):
    out = []
    for f in obj.get("features", []):
        props = dict(f.get("properties") or {})
        c = _centroid(f.get("geometry"))
        if c:
            props["__lat"], props["__lon"] = c
        props["__geometry"] = f.get("geometry")
        out.append(props)
    return out


def _records_from_csv(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))


def _dig(obj, path):
    for part in [p for p in (path or "").split(".") if p]:
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def fetch_records(conn):
    t = conn["type"]
    auth, ca = conn.get("auth"), conn.get("ca_bundle")
    if t == "folder":
        folder = ROOT / conn["path"]
        folder.mkdir(parents=True, exist_ok=True)
        recs = []
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() == ".csv":
                rs = _records_from_csv(p.read_text("utf-8-sig"))
            elif p.suffix.lower() in (".geojson", ".json"):
                rs = _records_from_geojson(json.loads(p.read_text("utf-8")))
            else:
                continue
            for r in rs:
                r["__file"] = p.name
            recs += rs
        return recs
    if "TO_CONFIRM" in json.dumps({k: conn.get(k) for k in ("url", "layer")}):
        raise ConnectorError("الإعداد غير مكتمل (TO_CONFIRM): شغّل أداة الاستكشاف أولاً")
    if t == "csv_url":
        body, _ = http_get(conn["url"], auth=auth, ca_bundle=ca)
        return _records_from_csv(body.decode("utf-8-sig"))
    if t == "geojson_url":
        body, _ = http_get(conn["url"], auth=auth, ca_bundle=ca)
        return _records_from_geojson(json.loads(body))
    if t == "rest_json":
        body, _ = http_get(conn["url"], params=conn.get("params"), auth=auth, ca_bundle=ca)
        recs = _dig(json.loads(body), conn.get("records_path"))
        if not isinstance(recs, list):
            raise ConnectorError("records_path لا يشير إلى قائمة")
        return recs
    if t == "wfs":
        body, _ = http_get(conn["url"], params={
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": conn["layer"],
            "outputFormat": "application/json", "count": conn.get("max_features", 5000), "srsName": "EPSG:4326",
            **({"CQL_FILTER": conn["cql_filter"]} if conn.get("cql_filter") else {}),
        }, auth=auth, ca_bundle=ca)
        return _records_from_geojson(json.loads(body))
    if t == "arcgis_feature":
        body, _ = http_get(conn["url"].rstrip("/") + "/query", params={
            "where": conn.get("where", "1=1"), "outFields": "*", "f": "geojson", "outSR": 4326,
            "resultRecordCount": conn.get("max_features", 5000),
        }, auth=auth, ca_bundle=ca)
        return _records_from_geojson(json.loads(body))
    raise ConnectorError(f"نوع موصل غير مدعوم: {t}")


# ---------------------------------------------------------------- المطابقة
def _norm(s):
    s = str(s or "").strip().lower()
    s = re.sub("[ً-ْـ]", "", s)          # تشكيل وتطويل
    s = re.sub("[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r"^(محافظه|محافظة)\s+", "", s)
    s = re.sub(r"[\s\-_']+", "", s)
    return s.replace("ال", "", 1) if s.startswith("ال") else s


def alias_index(aliases):
    idx = {}
    for gid, names in aliases.items():
        for n in names + [gid]:
            idx[_norm(n)] = gid
    return idx


def _centroid(geom):
    if not geom:
        return None
    pts = []

    def walk(c):
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            pts.append(c)
        elif isinstance(c, (list, tuple)):
            for x in c:
                walk(x)
    walk(geom.get("coordinates"))
    if not pts:
        return None
    return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)


def nearest_gov(lat, lon, govs, max_km=150):
    best, dist = None, 1e9
    for g in govs:
        d = math.hypot((g["lat"] - lat) * 111, (g["lon"] - lon) * 111 * math.cos(math.radians(lat)))
        if d < dist:
            best, dist = g["id"], d
    return best if dist <= max_km else None


def parse_date(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):  # ArcGIS: مللي ثانية منذ 1970
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).date()
    s = str(v).strip()
    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", s)  # DD/MM/YYYY
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    return None


def to_observations(recs, conn, aliases, govs):
    fm = conn.get("field_map", {})
    idx = alias_index(aliases)
    imap = {_norm(k): v for k, v in conn.get("indicator_map", {}).items()}
    rows, rejected = [], []
    for i, r in enumerate(recs, start=1):
        where = f"{conn['id']} سجل {i}" + (f" ({r['__file']})" if r.get("__file") else "")
        d = parse_date(r.get(fm.get("date", "date")))
        graw = r.get(fm.get("governorate", "governorate"))
        gid = idx.get(_norm(graw)) if graw not in (None, "") else None
        if not gid and "__lat" in r:
            gid = nearest_gov(r["__lat"], r["__lon"], govs)
        ind = conn.get("indicator")
        if not ind:
            iraw = r.get(fm.get("indicator", "indicator"))
            ind = imap.get(_norm(iraw), iraw)
        try:
            val = float(str(r.get(fm.get("value", "value"))).replace(",", "."))
            val *= conn.get("unit_scale", 1)
        except (TypeError, ValueError):
            val = None
        problems = [n for n, ok in (("التاريخ", d), ("المحافظة", gid), ("المؤشر", ind), ("القيمة", val is not None)) if not ok]
        if problems:
            rejected.append(f"{where}: تعذّر استخراج {'، '.join(problems)}")
            continue
        extra = {k: str(r[fm[k]]).strip() for k in ("subject", "district", "area_ha") if k in fm and r.get(fm[k]) not in (None, "")}
        if "district" not in extra and "__lat" in r:  # محطة بلا قضاء: إحداثياتها تميزها عن محطات المحافظة الأخرى
            extra["district"] = f"{r['__lat']:.3f};{r['__lon']:.3f}"
        # حالة غير معروفة تُترك فارغة ("غير محددة") ولا تُسقط البلاغ
        sraw = str(r.get(fm.get("report_status", "report_status")) or "").strip()
        st = {_norm(k): v for k, v in conn.get("status_map", {}).items()}.get(_norm(sraw), sraw.lower())
        extra["report_status"] = st if st in manual.REPORT_STATUS else ""
        rows.append({**extra, "date": d.isoformat(), "governorate_id": gid, "indicator": ind, "value": val,
                     "source": conn["provider"], "reporter": f"connector:{conn['id']}",
                     "note": r.get("__file") or conn.get("url", "")})
    return rows, rejected


# ---------------------------------------------------------------- التشغيل
def run_all(cfg_path=None, govs=None, only=None):
    cfg = json.loads((cfg_path or ROOT / "config" / "connectors.json").read_text("utf-8"))
    obs_dir = ROOT / "inputs" / "connectors"
    ext_dir = ROOT / "data" / "external"
    obs_dir.mkdir(parents=True, exist_ok=True)
    ext_dir.mkdir(parents=True, exist_ok=True)
    status = []
    for conn in cfg["connectors"]:
        if only and conn["id"] != only:
            continue
        st = {"id": conn["id"], "provider": conn["provider"], "purpose": conn["purpose"], "type": conn["type"],
              "enabled": conn.get("enabled", False), "note": conn.get("_status", ""), "when": datetime.now().isoformat(timespec="minutes")}
        if not conn.get("enabled") and not only:
            st["state"] = "معطّل"
            status.append(st)
            continue
        try:
            recs = fetch_records(conn)
            st["records"] = len(recs)
            if conn["purpose"] == "observations":
                rows, rejected = to_observations(recs, conn, cfg["governorate_aliases"], govs)
                with (obs_dir / f"{conn['id']}.csv").open("w", encoding="utf-8-sig", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=OBS_FIELDS)
                    w.writeheader()
                    w.writerows(csvsafe.row(r) for r in rows)
                st.update(state="ناجح", written=len(rows), rejected=rejected[:20], rejected_count=len(rejected))
            elif conn["purpose"] == "boundaries":
                idx = alias_index(cfg["governorate_aliases"])
                feats = []
                for r in recs:
                    gid = idx.get(_norm(r.get(conn.get("field_map", {}).get("governorate", "governorate"))))
                    if gid and r.get("__geometry"):
                        feats.append({"type": "Feature", "properties": {"gov_id": gid}, "geometry": r["__geometry"]})
                (ext_dir / "boundaries.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False), "utf-8")
                st.update(state="ناجح", written=len(feats))
            else:  # context
                clean = [{k: v for k, v in r.items() if not k.startswith("__")} for r in recs]
                (ext_dir / f"{conn['id']}.json").write_text(json.dumps(clean, ensure_ascii=False, default=str), "utf-8")
                st.update(state="ناجح", written=len(clean))
        except (ConnectorError, json.JSONDecodeError, KeyError, ValueError) as e:
            st.update(state="فشل", error=str(e))
        status.append(st)
    (ROOT / "data" / "connectors_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1), "utf-8")
    return status


# ---------------------------------------------------------------- الاستكشاف
PROBES = [
    ("GeoServer/OGC WMS", "/geoserver/ows", {"service": "WMS", "request": "GetCapabilities"}),
    ("GeoServer/OGC WFS", "/geoserver/ows", {"service": "WFS", "request": "GetCapabilities"}),
    ("GeoServer/OGC WCS", "/geoserver/ows", {"service": "WCS", "request": "GetCapabilities"}),
    ("OGC WFS (جذر)", "/ows", {"service": "WFS", "request": "GetCapabilities"}),
    ("ArcGIS REST", "/arcgis/rest/services", {"f": "json"}),
    ("ArcGIS REST (server)", "/server/rest/services", {"f": "json"}),
    ("GeoNode API", "/api/v2/datasets", {"page_size": 50}),
    ("CKAN API", "/api/3/action/package_list", None),
    ("STAC", "/stac", None),
    ("API عامة", "/api", None),
]


def probe(base, ca_bundle=None):
    base = base.rstrip("/")
    found = []
    for name, path, params in PROBES:
        try:
            body, ctype = http_get(base + path, params=params, ca_bundle=ca_bundle, timeout=20)
        except ConnectorError as e:
            msg = str(e)
            found.append({"probe": name, "ok": False, "detail": msg})
            if "شهادة TLS" in msg:
                return found  # لا فائدة من بقية المحاولات: الشهادة نفسها مرفوضة
            continue
        text = body[:200000].decode("utf-8", "ignore")
        layers = re.findall(r"<(?:Name|wfs:Name|ows:Identifier|wcs:Identifier)>([^<]{1,120})</", text)
        if not layers and "json" in ctype:
            try:
                j = json.loads(text)
                layers = [s.get("name") for s in j.get("services", [])] or [x.get("name") or x.get("title") for x in j.get("datasets", [])] or (j.get("result") if isinstance(j.get("result"), list) else [])
            except (json.JSONDecodeError, AttributeError):
                pass
        looks = ("Capabilities" in text) or ("services" in text and "json" in ctype) or bool(layers)
        found.append({"probe": name, "ok": looks, "detail": f"{ctype or '?'}، {len(layers)} طبقة/خدمة", "layers": [l for l in layers if l][:40]})
    return found
