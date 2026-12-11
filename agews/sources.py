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
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
UA = "IQ-AgEWS-prototype/0.1"


def _get(url, params, retries=5):
    q = urllib.parse.urlencode(params, safe=",")
    full = f"{url}?{q}"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(full, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:  # حد الطلبات: انتظر ثم أعد
                wait = 65 * (attempt + 1)
                print(f"    حد الطلبات (429)، انتظار {wait} ث...")
                time.sleep(wait)
                continue
            body = e.read().decode("utf-8", "ignore")[:300]
            raise RuntimeError(f"HTTP {e.code} from {url}: {body}") from e
        except urllib.error.URLError as e:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"فشل الطلب بعد {retries} محاولات: {url}")


def _load(name):
    p = CACHE / f"{name}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def _save(name, obj):
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False), "utf-8")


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
    merged = _merge_daily(cached, data["daily"])
    _save(name, merged)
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
    _save(name, {"lat": best[0], "lon": best[1], "mean_q_2019_2020": round(best_q, 1)})
    print(f"  نقطة النهر {gov['name']}: {best} (متوسط {best_q:.0f} م³/ث)")
    return best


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
        cached = hist
    fc = _get("https://flood-api.open-meteo.com/v1/flood", {
        "latitude": lat, "longitude": lon, "daily": "river_discharge",
        "past_days": 30, "forecast_days": 30,
    })["daily"]
    merged = _merge_daily(cached, fc)
    _save(name, merged)
    return merged


def forecast_16d(gov):
    d = _get("https://api.open-meteo.com/v1/forecast", {
        "latitude": gov["lat"], "longitude": gov["lon"],
        "daily": "temperature_2m_max,precipitation_sum", "forecast_days": 16,
        "timezone": "Asia/Baghdad",
    })["daily"]
    _save(f"fc16_{gov['id']}", d)
    return d


def dust_forecast(gov):
    d = _get("https://air-quality-api.open-meteo.com/v1/air-quality", {
        "latitude": gov["lat"], "longitude": gov["lon"], "hourly": "dust",
        "forecast_days": 4, "timezone": "Asia/Baghdad",
    })["hourly"]
    _save(f"dust_{gov['id']}", d)
    return d


def seasonal_monthly(gov):
    d = _get("https://seasonal-api.open-meteo.com/v1/seasonal", {
        "latitude": gov["lat"], "longitude": gov["lon"],
        "monthly": "precipitation_mean,precipitation_anomaly",
    })["monthly"]
    _save(f"seas_{gov['id']}", d)
    return d


def cached_only(kind, gov_id):
    """للتشغيل بلا إنترنت: إرجاع آخر نسخة مخزنة."""
    return _load(f"{kind}_{gov_id}")
