"""سحب البيانات المفتوحة من Open-Meteo مع تخزين مؤقت على القرص.

المصادر (كلها مجانية وبلا مفتاح، للاستخدام غير التجاري):
- archive-api: ERA5 / ERA5-Land اليومي (هطول، تبخر-نتح، حرارة عظمى، رطوبة التربة)
- flood-api:   GloFAS (تصريف الأنهار) تاريخي وتوقع
- api:         توقع 16 يوماً
- air-quality: CAMS (غبار) توقع 4 أيام
- seasonal:    ECMWF SEAS5 شهري (متوسط وشذوذ)
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from . import cache as C
from . import cds as CDS
from . import era5land as EL
from . import qc as QC

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
UA = "IQ-AgEWS-prototype/0.1"


class RateLimited(RuntimeError):
    """تجاوز حد الطلبات. الحد اليومي لا ينفع معه الانتظار: يتوقف الطلب لذلك المضيف حتى نهاية التشغيل."""


_BLOCKED = {}  # المضيف → سبب الإيقاف (يُعاد تعيينه مع كل عملية Python)
MAX_WAIT = 120  # ثانية: أقصى انتظار لطلب واحد


def _reason(body):
    try:
        return str(json.loads(body).get("reason") or body)[:200]
    except ValueError:
        return body[:200]


def _retry_after(headers):
    """Retry-After بالثواني فقط؛ الصيغة التاريخية نادرة هنا فتُهمل."""
    ra = (headers or {}).get("Retry-After") if headers else None
    return int(ra) if ra and str(ra).strip().isdigit() else None


def _get(url, params, retries=3, sleep=time.sleep, opener=None):
    host = urllib.parse.urlparse(url).netloc
    if host in _BLOCKED:
        raise RateLimited(f"{host}: موقوف في هذا التشغيل – {_BLOCKED[host]}")
    q = urllib.parse.urlencode(params, safe=",")
    full = f"{url}?{q}"
    open_ = opener or (lambda req: urllib.request.urlopen(req, timeout=120))
    for attempt in range(retries):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": UA})
            with open_(req) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            if e.code == 429:
                reason = _reason(body)
                # الحد اليومي: الانتظار دقائق لا يفيد، ويؤخر بقية التشغيل (كان يستهلك ~16 دقيقة)
                if "daily" in reason.lower() or attempt == retries - 1:
                    _BLOCKED[host] = reason
                    raise RateLimited(f"HTTP 429 from {host}: {reason}") from e
                wait = min(_retry_after(e.headers) or 30 * (attempt + 1), MAX_WAIT)
                print(f"    حد الطلبات (429)، انتظار {wait} ث...")
                sleep(wait)
                continue
            raise RuntimeError(f"HTTP {e.code} from {url}: {body[:300]}") from e
        except urllib.error.URLError:
            if attempt == retries - 1:
                raise
            sleep(5 * (attempt + 1))
    raise RuntimeError(f"فشل الطلب بعد {retries} محاولات: {url}")


def _load(name):
    p = CACHE / f"{name}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def _save(name, obj, url=None, qc=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False), "utf-8")
    C.write_meta(name, obj, url=url, qc=qc, root=CACHE)


def _clean(block):
    """ضبط الجودة قبل الدمج والتخزين: القيم خارج المدى الفيزيائي تصبح None."""
    return QC.clean(block)


def _merge_daily(old, new):
    """دمج سلسلتين يوميتين {time:[], var:[]} مع تفضيل القيم الجديدة."""
    if not old:
        return new
    idx = {t: i for i, t in enumerate(old["time"])}
    for i, t in enumerate(new["time"]):
        if t in idx:
            for k in new:
                if k != "time":
                    old[k][idx[t]] = new[k][i]
        else:
            old["time"].append(t)
            for k in new:
                if k != "time":
                    old.setdefault(k, []).append(new[k][i])
    return old


ARCHIVE_VARS = "precipitation_sum,et0_fao_evapotranspiration,temperature_2m_max,soil_moisture_0_to_7cm_mean"


def archive_daily(gov, start, today=None):
    """سلسلة ERA5 اليومية من start حتى آخر يوم متاح، مع تحديث تزايدي."""
    today = today or date.today()
    end = (today - timedelta(days=6)).isoformat()  # تأخر ERA5 نحو 5 أيام
    name = f"archive_era5_{gov['id']}"
    cached = _load(name)
    fetch_from = start
    if cached and cached["time"]:
        last = date.fromisoformat(cached["time"][-1])
        fetch_from = (last - timedelta(days=10)).isoformat()  # إعادة سحب الأيام الأخيرة لتحديثها
        if fetch_from >= end:
            return cached
    print(f"  ERA5 {gov['name']}: {fetch_from} → {end}")
    data = _get("https://archive-api.open-meteo.com/v1/archive", {
        "latitude": gov["lat"], "longitude": gov["lon"],
        "start_date": fetch_from, "end_date": end,
        "daily": ARCHIVE_VARS, "timezone": "Asia/Baghdad",
        # نموذج واحد ثابت: الدمج الافتراضي (best_match) يخلط مصادر مختلفة في السنوات
        # الأخيرة فيكسر تجانس السلسلة ويشوّه المؤشرات المعيارية
        "models": "era5",
    })
    new, qc = _clean(data["daily"])
    merged = _merge_daily(cached, new)
    _save(name, merged, url="https://archive-api.open-meteo.com/v1/archive", qc=qc)
    return merged


CDS_DATASET = "reanalysis-era5-land-timeseries"
CDS_LAG_DAYS = 8  # آخر يوم متاح في CDS متأخر نحو 6–7 أيام


def archive_daily_cds(gov, start, today=None, client=None, log=print):
    """سلسلة ERA5-Land اليومية من Copernicus CDS مباشرة (بلا حد يومي مثل Open-Meteo).

    ملف Cache مستقل (archive_era5land_*) لأن ERA5-Land (9 كم) ليس ERA5 (31 كم):
    لا تُدمج السلسلتان، ويُحسب المناخ المرجعي من المصدر نفسه."""
    today = today or date.today()
    end = today - timedelta(days=CDS_LAG_DAYS)
    name = f"archive_era5land_{gov['id']}"
    cached = _load(name)
    fetch_from = start
    # ملف قديم بلا رطوبة (أُضيفت لاحقاً لمؤشر THI): يُعاد جلبه كاملاً مرة واحدة
    backfill = bool(cached and cached.get("time") and "relative_humidity_2m_min" not in cached)
    if cached and cached["time"] and not backfill:
        last = date.fromisoformat(cached["time"][-1])
        if (end - last).days < 7:  # أقل من أسبوع جديد: لا يستحق طابور CDS
            return cached
        fetch_from = (last - timedelta(days=3)).isoformat()
    if client is None:
        cred = CDS.credentials()
        if not cred:
            raise RuntimeError("لا مفتاح CDS (‎~/.cdsapirc أو CDSAPI_KEY)")
        client = CDS.Client(*cred)
    log(f"  ERA5-Land (CDS) {gov['name']}: {fetch_from} → {end}")
    payload = client.retrieve(CDS_DATASET, {
        "variable": EL.VARIABLES, "location": {"longitude": gov["lon"], "latitude": gov["lat"]},
        "date": [f"{fetch_from}/{end.isoformat()}"], "data_format": "csv"}, log=log, max_wait=3600)
    new = EL.daily(EL.parse_csvs(CDS.csv_texts(payload)), gov["lat"])
    # أيام الحافة الناقصة (بسبب فرق التوقيت) لا تحل محل قيم مخزنة كاملة
    keep = [i for i, t in enumerate(new["time"]) if new["precipitation_sum"][i] is not None]
    new = {k: [v[i] for i in keep] for k, v in new.items()}
    new, qc = _clean(new)
    merged = new if backfill else _merge_daily(cached, new)
    _save(name, merged, url=f"{client.url}/retrieve/v1/processes/{CDS_DATASET}", qc=qc)
    return merged


def snap_to_river(gov):
    """شبكة GloFAS دقتها 0.05°، والنقطة الاسمية قد تقع خارج المجرى.
    نفحص 25 خلية حول النقطة ونختار الخلية ذات أكبر تصريف متوسط (المجرى الرئيس)."""
    name = f"riverpt_{gov['id']}"
    cached = _load(name)
    if cached:
        return cached["lat"], cached["lon"]
    lat0, lon0 = gov["river_point"]
    offs = [-0.1, -0.05, 0, 0.05, 0.1]
    pts = [(round(lat0 + a, 3), round(lon0 + b, 3)) for a in offs for b in offs]
    data = _get("https://flood-api.open-meteo.com/v1/flood", {
        "latitude": ",".join(str(p[0]) for p in pts), "longitude": ",".join(str(p[1]) for p in pts),
        "daily": "river_discharge", "start_date": "2019-01-01", "end_date": "2020-12-31",
    })
    best, best_q = pts[len(pts) // 2], -1
    for p, d in zip(pts, data):
        q = [v for v in d["daily"]["river_discharge"] if v is not None]
        m = sum(q) / len(q) if q else 0
        if m > best_q:
            best, best_q = p, m
    _save(name, {"lat": best[0], "lon": best[1], "mean_q_2019_2020": round(best_q, 1)}, url="https://flood-api.open-meteo.com/v1/flood")
    print(f"  نقطة النهر {gov['name']}: {best} (متوسط {best_q:.0f} م³/ث)")
    return best


RIVER_PAST_DAYS = 30


def _river_gap(name, today):
    """تاريخ بدء إعادة الجلب إن مضى على آخر جلب ما لا يغطيه past_days، وإلا None."""
    from . import cache as C
    meta = C.read_meta(name, CACHE)
    if not meta:
        return None
    fetched = date.fromisoformat(meta["fetched_at"][:10])
    return (fetched - timedelta(days=2)).isoformat() if (today - fetched).days >= RIVER_PAST_DAYS - 2 else None


def river_daily(gov, start, today=None):
    """تصريف GloFAS اليومي التاريخي + توقع 30 يوماً."""
    if not gov.get("river_point"):
        return None
    today = today or date.today()
    name = f"river_{gov['id']}"
    cached = _load(name)
    lat, lon = snap_to_river(gov)
    if not cached:
        print(f"  GloFAS تاريخي {gov['name']}")
        hist = _get("https://flood-api.open-meteo.com/v1/flood", {
            "latitude": lat, "longitude": lon, "daily": "river_discharge",
            "start_date": start, "end_date": (today - timedelta(days=1)).isoformat(),
        })["daily"]
        cached, _ = _clean(hist)
    elif (gap_from := _river_gap(name, today)):
        # انقطاع تشغيل طويل: الأيام بعد آخر جلب محفوظة كتوقع لا كمحاكاة، وبعدها فجوة. تُستبدل كلها
        cached = {k: [v for t, v in zip(cached["time"], cached[k]) if t < gap_from] for k in cached}
        hist = _get("https://flood-api.open-meteo.com/v1/flood", {
            "latitude": lat, "longitude": lon, "daily": "river_discharge",
            "start_date": gap_from, "end_date": (today - timedelta(days=1)).isoformat()})["daily"]
        cached = _merge_daily(cached, _clean(hist)[0])
    fc = _get("https://flood-api.open-meteo.com/v1/flood", {
        "latitude": lat, "longitude": lon, "daily": "river_discharge",
        "past_days": RIVER_PAST_DAYS, "forecast_days": 30,
    })["daily"]
    fc, qc = _clean(fc)
    merged = _merge_daily(cached, fc)
    _save(name, merged, url="https://flood-api.open-meteo.com/v1/flood", qc=qc)
    return merged


def forecast_16d(gov):
    d = _get("https://api.open-meteo.com/v1/forecast", {
        "latitude": gov["lat"], "longitude": gov["lon"],
        "daily": "temperature_2m_max,temperature_2m_min,relative_humidity_2m_min,precipitation_sum", "forecast_days": 16,
        "timezone": "Asia/Baghdad",
    })["daily"]
    d, qc = _clean(d)
    _save(f"fc16_{gov['id']}", d, url="https://api.open-meteo.com/v1/forecast", qc=qc)
    return d


def dust_forecast(gov):
    d = _get("https://air-quality-api.open-meteo.com/v1/air-quality", {
        "latitude": gov["lat"], "longitude": gov["lon"], "hourly": "dust", "domains": DUST_DOMAIN,
        "forecast_days": 4, "timezone": "Asia/Baghdad",
    })["hourly"]
    d, qc = _clean(d)
    _save(f"dust_{gov['id']}", d, url="https://air-quality-api.open-meteo.com/v1/air-quality", qc=qc)
    return d


# نموذج واحد للعراق كله: الاختيار الآلي يعطي CAMS Europe غرب خط 45° شرقاً وCAMS Global شرقه،
# وبينهما فرق نحو عشرة أضعاف (وسيط أقصى بغداد اليومي 29 مقابل 305 μg/m³)، فينقسم العراق عند خط طول.
DUST_DOMAIN = "cams_global"
DUST_ARCHIVE_START = "2022-08-04"  # أول يوم في أرشيف CAMS Global لدى Open-Meteo


def dust_archive(gov, today=None):
    """أقصى تركيز غبار يومي (بتوقيت بغداد) من أرشيف CAMS منذ 2018، بتحديث تزايدي."""
    today = today or date.today()
    name = f"dust_hist_{gov['id']}"
    cached = _load(name)
    start = DUST_ARCHIVE_START
    if cached and cached.get("time"):
        last = date.fromisoformat(cached["time"][-1])
        if (today - last).days < 7:
            return cached
        start = (last - timedelta(days=2)).isoformat()
    h = _get("https://air-quality-api.open-meteo.com/v1/air-quality", {
        "latitude": gov["lat"], "longitude": gov["lon"], "hourly": "dust", "domains": DUST_DOMAIN,
        "timezone": "Asia/Baghdad", "start_date": start, "end_date": (today - timedelta(days=1)).isoformat(),
    })["hourly"]
    h, _ = _clean(h)
    days = {}
    for t, v in zip(h["time"], h["dust"]):
        if v is not None:
            days.setdefault(t[:10], []).append(v)
    new = {"time": sorted(d for d, v in days.items() if len(v) >= 20)}
    new["dust"] = [round(max(days[d]), 1) for d in new["time"]]
    merged = _merge_daily(cached, new)
    _save(name, merged, url="https://air-quality-api.open-meteo.com/v1/air-quality")
    return merged


def seasonal_monthly(gov):
    d = _get("https://seasonal-api.open-meteo.com/v1/seasonal", {
        "latitude": gov["lat"], "longitude": gov["lon"],
        "monthly": "precipitation_mean,precipitation_anomaly",
    })["monthly"]
    d, qc = _clean(d)
    _save(f"seas_{gov['id']}", d, url="https://seasonal-api.open-meteo.com/v1/seasonal", qc=qc)
    return d


def cached_only(kind, gov_id):
    """للتشغيل بلا إنترنت: إرجاع آخر نسخة مخزنة."""
    return _load(f"{kind}_{gov_id}")
