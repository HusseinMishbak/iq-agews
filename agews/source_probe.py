"""اختبار اتصال مصادر البيانات وجودتها الفعلية.

القاعدة: HTTP 200 لا يعني بيانات صالحة. كل فحص يقرأ المحتوى ويتحقق من:
- وجود المتغيرات أو المنتجات المتوقعة.
- نسبة القيم المفقودة وقيم nodata (مثل ‎-999 في NASA POWER).
- تاريخ آخر قيمة فعلية، لا تاريخ الطلب.

قواعد أمان ثابتة:
- https فقط، والتحقق من شهادة TLS إلزامي ولا يُعطَّل.
- لا مصادقة ولا تسجيل حسابات: المصدر الذي يطلب مصادقة يُسجَّل auth_required فقط.
- طلبات صغيرة (أيام قليلة لنقطة واحدة) لاحترام حدود الطلبات.
"""
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = "IQ-AgEWS-source-probe/0.1 (+https://github.com/HusseinMishbak/iq-agews)"

AVAILABILITY = {
    "ok": "متاح وتمت قراءة البيانات",
    "reachable": "الخدمة تستجيب؛ البيانات نفسها لم تُقرأ (بوابة أو فهرس)",
    "empty": "يستجيب بلا بيانات للطلب المختبر",
    "auth_required": "يتطلب مصادقة",
    "forbidden": "مرفوض أو محجوب (403)",
    "rate_limited": "تجاوز حد الطلبات (429)",
    "tls_error": "فشل التحقق من شهادة TLS",
    "dns_error": "تعذر حل اسم النطاق",
    "http_error": "خطأ HTTP",
    "unreachable": "تعذر الاتصال أو انتهت المهلة",
    "invalid_response": "استجابة غير متوقعة أو غير قابلة للقراءة",
}
QUALITY = {"pass": "اجتاز الفحص", "warn": "ملاحظات", "fail": "فشل", "not_assessed": "لم يُقيَّم"}


class Fetch:
    """نتيجة طلب HTTP واحد."""

    def __init__(self, status=None, body=b"", ctype="", latency_ms=None, error=None, availability=None):
        self.status, self.body, self.ctype = status, body, ctype
        self.latency_ms, self.error, self.availability = latency_ms, error, availability

    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def text(self):
        return self.body.decode("utf-8", "ignore")


def fetch(url, params=None, timeout=45, opener=None):
    if params:
        url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(params, safe=',')}"
    if not url.lower().startswith("https://"):
        return Fetch(error="يُسمح بـ https فقط", availability="invalid_response")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/html, */*"})
    t0 = time.monotonic()
    ms = lambda: round((time.monotonic() - t0) * 1000)  # noqa: E731
    try:
        open_ = opener or (lambda r: urllib.request.urlopen(r, timeout=timeout, context=ssl.create_default_context()))
        with open_(req) as r:
            body = r.read(5_000_000)
            status = getattr(r, "status", 200)
            return Fetch(status, body, r.headers.get("Content-Type", ""), ms(),
                         availability="empty" if status == 204 or not body.strip() else None)
    except urllib.error.HTTPError as e:
        body = e.read(2000) if hasattr(e, "read") else b""
        av = {401: "auth_required", 403: "forbidden", 429: "rate_limited"}.get(e.code, "http_error")
        return Fetch(e.code, body, "", ms(), error=f"HTTP {e.code}", availability=av)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, ssl.SSLCertVerificationError):
            return Fetch(error=f"TLS: {reason.verify_message}", latency_ms=ms(), availability="tls_error")
        if isinstance(reason, ssl.SSLError):
            return Fetch(error=f"TLS: {reason}", latency_ms=ms(), availability="tls_error")
        if isinstance(reason, socket.gaierror):
            return Fetch(error=f"DNS: {reason}", latency_ms=ms(), availability="dns_error")
        return Fetch(error=f"اتصال: {reason}", latency_ms=ms(), availability="unreachable")
    except (TimeoutError, socket.timeout) as e:
        return Fetch(error=f"مهلة: {e}", latency_ms=ms(), availability="unreachable")


# ---------------------------------------------------------------- الفحوص حسب نوع المصدر
def _series_quality(values, nodata=(), times=None):
    """نسبة المفقود وآخر قيمة صالحة لسلسلة واحدة."""
    nod = set(nodata)
    valid = [i for i, v in enumerate(values) if v is not None and v not in nod]
    n = len(values)
    out = {"n_values": n, "n_valid": len(valid), "missing_fraction": round(1 - len(valid) / n, 3) if n else None,
           "nodata_count": sum(1 for v in values if v in nod)}
    if times is not None and valid:
        out["last_valid_time"] = times[valid[-1]]
    return out


def check_open_meteo(f, spec):
    """Open-Meteo: الخطأ يعود JSON بحقل reason حتى مع 429."""
    try:
        d = f.json()
    except ValueError:
        return {"availability": "invalid_response", "quality": "fail", "findings": ["ليست JSON"]}
    if d.get("error"):
        av = "rate_limited" if f.status == 429 or "limit" in str(d.get("reason", "")).lower() else (f.availability or "http_error")
        return {"availability": av, "quality": "not_assessed", "findings": [str(d.get("reason"))]}
    block = d.get(spec["block"]) or {}
    times = block.get("time") or []
    findings, series, worst = [], {}, 0.0
    for var in spec["variables"]:
        if var not in block:
            findings.append(f"المتغير {var} غير موجود")
            worst = 1.0
            continue
        q = _series_quality(block[var], times=times)
        series[var] = q
        worst = max(worst, q["missing_fraction"] or 0)
        if q["missing_fraction"]:
            findings.append(f"{var}: نسبة المفقود {q['missing_fraction']}")
    last = max((q.get("last_valid_time") for q in series.values() if q.get("last_valid_time")), default=None)
    units = d.get(f"{spec['block']}_units") or {}
    return {"availability": "ok" if series else "invalid_response",
            "quality": "fail" if worst >= 1 else ("warn" if worst > spec.get("max_missing", 0.0) else "pass"),
            "findings": findings, "series": series, "last_data_timestamp": last,
            "units": {k: units.get(k) for k in spec["variables"] if k in units},
            "grid": {"latitude": d.get("latitude"), "longitude": d.get("longitude")}}


def check_nasa_power(f, spec):
    d = f.json()
    fill = d.get("header", {}).get("fill_value", -999.0)
    params = d.get("properties", {}).get("parameter", {})
    findings, series = [], {}
    for var in spec["variables"]:
        v = params.get(var)
        if v is None:
            findings.append(f"المتغير {var} غير موجود")
            continue
        times = list(v)
        series[var] = _series_quality(list(v.values()), nodata=(fill,), times=times)
        if series[var]["nodata_count"]:
            findings.append(f"{var}: {series[var]['nodata_count']} قيمة بـ {fill} (nodata)، أغلبها في الأيام الأخيرة")
    last = min((q.get("last_valid_time") for q in series.values() if q.get("last_valid_time")), default=None)
    bad = not series or any(q["n_valid"] == 0 for q in series.values())
    return {"availability": "ok" if series else "invalid_response",
            "quality": "fail" if bad else ("warn" if findings else "pass"),
            "findings": findings, "series": series, "last_data_timestamp": last, "nodata_value": fill,
            "units": {k: d.get("parameters", {}).get(k, {}).get("units") for k in spec["variables"]}}


_ASIS_DATE = re.compile(r"\.(\d{4}-\d{2}(?:-D\d)?)")


def check_arcgis_services(f, spec, fetcher=fetch):
    """ASIS: وجود الخدمات، وآخر صورة لكل خدمة، وقراءة قيمة فعلية من آخر صورة عند نقطة الاختبار."""
    names = {s.get("name") for s in f.json().get("services", [])}
    missing = sorted(set(spec["expected"]) - names)
    out = {"availability": "ok" if names else "empty", "findings": [], "found": sorted(names & set(spec["expected"])),
           "latest": {}}
    if missing:
        out["findings"].append(f"خدمات غير موجودة: {', '.join(missing)}")
    for svc in spec.get("latest_for", []):
        r = fetcher(f"{spec['url']}/{svc}/ImageServer/query",
                    {"where": "1=1", "outFields": "OBJECTID,Name", "returnGeometry": "false",
                     "orderByFields": "OBJECTID DESC", "resultRecordCount": 1, "f": "json"})
        feats = (r.json().get("features") or []) if not r.error else []
        if not feats:
            out["findings"].append(f"{svc}: تعذر قراءة آخر صورة ({r.error or 'لا نتائج'})")
            continue
        a = feats[0]["attributes"]
        m = _ASIS_DATE.search(a.get("Name", ""))
        out["latest"][svc] = {"name": a.get("Name"), "objectid": a.get("OBJECTID"), "date": m.group(1) if m else None}
    sample = spec.get("sample")
    if sample and sample["service"] in out["latest"]:
        oid = out["latest"][sample["service"]]["objectid"]
        r = fetcher(f"{spec['url']}/{sample['service']}/ImageServer/getSamples",
                    {"geometry": json.dumps({"x": sample["lon"], "y": sample["lat"], "spatialReference": {"wkid": 4326}}),
                     "geometryType": "esriGeometryPoint", "returnFirstValueOnly": "true",
                     "mosaicRule": json.dumps({"mosaicMethod": "esriMosaicLockRaster", "lockRasterIds": [oid]}), "f": "json"})
        try:
            val = float((r.json().get("samples") or [{}])[0].get("value"))
            out["sample_value"] = {"service": sample["service"], "value": val, "lat": sample["lat"], "lon": sample["lon"]}
        except (TypeError, ValueError, AttributeError):
            out["findings"].append(f"{sample['service']}: لا قيمة رقمية عند نقطة الاختبار ({r.error or 'NoData'})")
    dates = [v["date"] for v in out["latest"].values() if v.get("date")]
    out["last_data_timestamp"] = max(dates) if dates else None
    out["quality"] = "fail" if missing or not out["latest"] else ("warn" if out["findings"] else "pass")
    return out


def check_wapor(f, spec, fetcher=fetch):
    resp = f.json().get("response", [])
    codes = {m.get("code") for m in (resp if isinstance(resp, list) else resp.get("items", []))}
    missing = sorted(set(spec["expected"]) - codes)
    out = {"availability": "ok" if codes else "empty", "findings": [], "found": sorted(codes & set(spec["expected"])),
           "latest": {}}
    if missing:
        out["findings"].append(f"منتجات غير موجودة: {', '.join(missing)}")
    # آخر صورة لكل منتج: الصفحات غير مرتبة، فنجمع كل الصفحات
    for code in spec.get("latest_for", []):
        seen, units = [], None
        for page in range(0, 15):  # الصفحات تبدأ من 0
            r = fetcher(f"{spec['url']}/{code}/rasters", {"paged": "true", "size": 100, "page": page})
            if r.error:
                out["findings"].append(f"{code}: {r.error}")
                break
            items = r.json().get("response", [])
            items = items if isinstance(items, list) else items.get("items", [])
            if not items:
                break
            seen += [i["code"] for i in items]
            units = units or {"unit": items[0].get("measureUnit"), "scale": items[0].get("scale"),
                              "nodata": items[0].get("noDataValue")}
        if seen:
            out["latest"][code] = {"n_rasters": len(set(seen)), "first": min(seen).split(".")[-1],
                                   "last": max(seen).split(".")[-1], **(units or {})}
    lasts = [v["last"] for v in out["latest"].values()]
    out["last_data_timestamp"] = max(lasts) if lasts else None
    out["quality"] = "fail" if missing else "pass"
    return out


def check_cmr(f, spec):
    entries = f.json().get("feed", {}).get("entry", [])
    if not entries:
        return {"availability": "empty", "quality": "fail", "findings": ["لا توجد مجموعة بهذا الاسم في CMR"]}
    e = entries[0]
    return {"availability": "reachable", "quality": "not_assessed",
            "findings": ["البيانات الوصفية فقط؛ تنزيل الملفات يتطلب حساب NASA Earthdata"],
            "collection": {"short_name": e.get("short_name"), "version": e.get("version_id"),
                           "title": (e.get("title") or "")[:120], "time_start": e.get("time_start"),
                           "time_end": e.get("time_end")},
            "last_data_timestamp": e.get("time_end")}


def check_stac(f, spec, fetcher=fetch):
    """فهرس STAC مقسّم إلى صفحات، فيُطلب كل مجموعة متوقعة باسمها."""
    f.json()  # يتحقق أن الجذر JSON صالح
    found, ext = [], {}
    for cid in spec["expected"]:
        r = fetcher(f"{spec['url']}/{cid}")
        if r.error:
            continue
        found.append(cid)
        interval = (((r.json().get("extent") or {}).get("temporal") or {}).get("interval") or [[None, None]])[0]
        ext[cid] = {"start": interval[0], "end": interval[1]}
    missing = sorted(set(spec["expected"]) - set(found))
    return {"availability": "reachable", "quality": "fail" if missing else "not_assessed",
            "findings": ([f"مجموعات غير موجودة: {', '.join(missing)}"] if missing else [])
            + ["فهرس STAC فقط؛ لم تُقرأ صور فعلية"], "found": found, "temporal_extent": ext}


def check_json_keys(f, spec):
    d = f.json()
    findings, values = [], {}
    for path in spec.get("paths", []):
        cur = d
        for part in path.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        values[path] = cur
        if cur is None:
            findings.append(f"الحقل {path} غير موجود")
    for path, want in spec.get("equals", {}).items():
        if values.get(path) != want:
            findings.append(f"{path} = {values.get(path)!r}، المتوقع {want!r}")
    if spec.get("empty_list_is_empty") and isinstance(d, list) and not d:
        return {"availability": "empty", "quality": "fail", "findings": ["قائمة فارغة للطلب المختبر"]}
    return {"availability": spec.get("availability_on_ok", "ok"), "quality": "fail" if findings else "pass",
            "findings": findings, "values": {k: v for k, v in values.items() if not isinstance(v, (dict, list))}}


def check_html(f, spec):
    text = f.text()
    found = sorted(set(re.findall(spec["pattern"], text))) if spec.get("pattern") else []
    out = {"availability": "reachable", "quality": "not_assessed", "findings": list(spec.get("notes", []))}
    if spec.get("pattern"):
        out["found"] = found[-12:]
        if not found:
            out["quality"], out["availability"] = "fail", "invalid_response"
            out["findings"].append("لم يُعثر على المحتوى المتوقع في الصفحة")
        else:
            out["last_data_timestamp"] = max(found)
    return out


_TPL = re.compile(r"\{d-(\d+)(?::([^}]+))?\}|\{year\}")


def expand(value, today):
    """يستبدل {d-N} و{d-N:%Y%m%d} و{year} بتواريخ نسبية لليوم، حتى تبقى الطلبات حديثة وصغيرة."""
    from datetime import timedelta

    if isinstance(value, dict):
        return {k: expand(v, today) for k, v in value.items()}
    if not isinstance(value, str):
        return value

    def sub(m):
        if m.group(0) == "{year}":
            return str(today.year)
        d = today - timedelta(days=int(m.group(1)))
        return d.strftime(m.group(2)) if m.group(2) else d.isoformat()
    return _TPL.sub(sub, value)


CHECKS = {"open_meteo": check_open_meteo, "nasa_power": check_nasa_power, "arcgis_services": check_arcgis_services,
          "wapor": check_wapor, "cmr": check_cmr, "stac": check_stac, "json_keys": check_json_keys, "html": check_html}
NEEDS_FETCHER = {"wapor", "arcgis_services", "stac"}


def probe(source, fetcher=fetch, now=None, today=None):
    """فحص مصدر واحد وفق probe في السجل. لا يرفع استثناء: الفشل نتيجة تُسجَّل."""
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    spec = source.get("probe")
    if spec:
        spec = {**spec, "url": expand(spec["url"], today or datetime.now(timezone.utc).date()),
                "params": expand(spec.get("params"), today or datetime.now(timezone.utc).date())}
    base = {"source_id": source["source_id"], "checked_at": now}
    if not spec:
        return {**base, "availability": "not_tested", "quality": "not_assessed",
                "findings": ["لا توجد نقطة عامة قابلة للاختبار الآلي"]}
    f = fetcher(spec["url"], spec.get("params"))
    base.update({"http_status": f.status, "latency_ms": f.latency_ms, "url": spec["url"]})
    if f.error and not (spec["kind"] == "open_meteo" and f.status == 429):
        return {**base, "availability": f.availability, "quality": "not_assessed", "findings": [f.error]}
    if f.availability == "empty":
        if spec.get("empty_note"):
            return {**base, "availability": "empty", "quality": "not_assessed", "findings": [spec["empty_note"]]}
        return {**base, "availability": "empty", "quality": "fail", "findings": ["لا محتوى للطلب المختبر"]}
    try:
        check = CHECKS[spec["kind"]]
        res = check(f, spec, fetcher) if spec["kind"] in NEEDS_FETCHER else check(f, spec)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        res = {"availability": "invalid_response", "quality": "fail", "findings": [f"تعذر قراءة الاستجابة: {e}"]}
    out = {**base, **res}
    if out["availability"] == "ok" and out["quality"] in ("pass", "warn"):
        out["last_successful_fetch"] = now
    return out


def probe_all(registry, fetcher=fetch, only=None, pause=0.5):
    results = []
    for s in registry["sources"]:
        if only and s["source_id"] not in only:
            continue
        results.append(probe(s, fetcher))
        time.sleep(pause)
    return {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "results": results}


def load_agri_sources(root):
    """السجل مع آخر نتيجة فحص لكل مصدر، للعرض في اللوحة. يحذف مواصفة probe الداخلية."""
    from pathlib import Path

    root = Path(root)
    reg = json.loads((root / "config" / "source_registry.json").read_text("utf-8"))
    probe_path = root / "data" / "source_probe.json"
    report = json.loads(probe_path.read_text("utf-8")) if probe_path.exists() else {}
    last = {r["source_id"]: r for r in report.get("results", [])}
    sources = []
    for s in reg["sources"]:
        s = {k: v for k, v in s.items() if k != "probe"}
        r = last.get(s["source_id"])
        if r:  # الحقول التشغيلية من الفحص لا من الملف
            s["availability_status"] = r.get("availability")
            s["quality_status"] = r.get("quality")
            s["last_data_timestamp"] = r.get("last_data_timestamp")
            s["last_successful_fetch"] = r.get("last_successful_fetch")
            s["probe_checked_at"] = r.get("checked_at")
            s["probe_findings"] = r.get("findings", [])
            s["http_status"] = r.get("http_status")
        sources.append(s)
    return {"policy_ar": reg.get("policy_ar"), "enums": reg.get("enums"), "probe_generated": report.get("generated"),
            "availability_labels": AVAILABILITY, "quality_labels": QUALITY, "sources": sources}
