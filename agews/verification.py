"""التحقق من مهارة توقع الحرارة بتوقعات حقيقية صدرت فعلاً، لا بالسجل المرصود.

المصدر: Open-Meteo Previous Runs API: لكل ساعة، القيمة التي توقعها النموذج قبل k يوماً (k = 1..7).
المرجع: ERA5-Land اليومي المخزن. هو إعادة تحليل لا محطة رصد، فالنتيجة "اتفاق مع ERA5-Land".

يختلف هذا عن agews/performance.py: ذاك يقيس تكرار تجاوز العتبات على السجل، وهذا يقيس خطأ التوقع.
الحدود: أفق 7 أيام فقط (المنظومة تستخدم 16)، وسجل منذ 2024، ونموذج "best_match" تغيّر خلاله.
"""
import json
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

from . import indicators as I
from .triggers import evaluate

ROOT = Path(__file__).resolve().parent.parent
URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
START = "2024-02-01"
LEADS = tuple(range(1, 8))
OUT = ROOT / "config" / "forecast_verification.json"


def daily_by_lead(hourly):
    """{lead: {day: (tmax, tmin)}} للأيام التي اكتملت ساعاتها الأربع والعشرون."""
    out = {}
    for k in LEADS:
        days = {}
        for t, v in zip(hourly["time"], hourly.get(f"temperature_2m_previous_day{k}") or []):
            days.setdefault(t[:10], []).append(v)
        out[k] = {d: (max(v), min(v)) for d, v in days.items() if len(v) == 24 and None not in v}
    return out


def _patient(get, params, sleep, log, tries=12):
    """حد الدقيقة أو الساعة في الخدمة المجانية يُنتظر؛ الحد اليومي يُوقف الجلب (يُستأنف لاحقاً من المخزن)."""
    from . import sources as S
    for n in range(tries):
        try:
            return get(URL, params, retries=1)
        except S.RateLimited as e:
            S._BLOCKED.pop(urllib.parse.urlparse(URL).netloc, None)
            if "daily" in str(e).lower() or n == tries - 1:
                raise
            wait = 600 if "hourly" in str(e).lower() else 65
            log(f"    {str(e)[-90:]} – انتظار {wait} ث")
            sleep(wait)
        except (OSError, RuntimeError):
            if n == tries - 1:
                raise
            sleep(20)


def fetch(gov, end, start=START, get=None, store=None, sleep=time.sleep, log=print):
    """توقعات محافظة واحدة على أجزاء من 90 يوماً. store: ملف يُحفظ فيه كل جزء ليُستأنف الجلب."""
    from . import sources as S
    get = get or S._get
    done = json.loads(Path(store).read_text("utf-8")) if store and Path(store).exists() else {}
    a = date.fromisoformat(start)
    while a <= end:
        b = min(a + timedelta(days=89), end)
        key = f"{a}/{b}"
        if key not in done:
            d = _patient(get, {"latitude": gov["lat"], "longitude": gov["lon"], "start_date": a.isoformat(), "end_date": b.isoformat(),
                               "hourly": ",".join(f"temperature_2m_previous_day{k}" for k in LEADS), "timezone": "Asia/Baghdad"}, sleep, log)
            done[key] = daily_by_lead(d["hourly"])
            if store:
                Path(store).write_text(json.dumps(done), "utf-8")
        a = b + timedelta(days=1)
    out = {k: {} for k in LEADS}
    for part in done.values():
        for k, days in part.items():
            out[int(k)].update(days)
    return out


def contingency(pairs):
    """pairs: [(توقع، رصد)] منطقياً. المقاييس None حين لا حالات تكفي لتعريفها."""
    h = sum(f and o for f, o in pairs)
    m = sum(o and not f for f, o in pairs)
    fa = sum(f and not o for f, o in pairs)
    div = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
    return {"n": len(pairs), "hits": h, "misses": m, "false_alarms": fa, "correct_negatives": len(pairs) - h - m - fa,
            "pod": div(h, h + m), "far": div(fa, h + fa), "precision": div(h, h + fa), "csi": div(h, h + m + fa),
            "frequency_bias": div(h + fa, h + m)}


def errors(fc, obs):
    e = [fc[d] - obs[d] for d in fc if obs.get(d) is not None]
    return {"n": len(e), "bias": round(sum(e) / len(e), 2), "mae": round(sum(map(abs, e)) / len(e), 2)} if e else None


def heat_windows(fc, obs, clim, hazard, labels):
    """[(يوم الإصدار، مستوى التوقع، المستوى المتحقق)] على نافذة الأيام السبعة التالية، بالقواعد التشغيلية نفسها."""
    rows = []
    for d in sorted(fc[1]):
        t0 = date.fromisoformat(d) - timedelta(days=1)
        days = [(t0 + timedelta(days=k)).isoformat() for k in LEADS]
        f, o = [fc[k].get(x, (None,))[0] for k, x in zip(LEADS, days)], [obs.get(x) for x in days]
        if None in f or None in o:
            continue
        lv = [evaluate(hazard, {k: v for k, v in I.heat_indicators({"time": days, "temperature_2m_max": s}, clim).items()
                                if not k.startswith("_")}, labels)["level"] for s in (f, o)]
        rows.append((t0.isoformat(), *lv))
    return rows


def verify_governorate(fc, daily, cfg):
    tx = dict(zip(daily["time"], daily["temperature_2m_max"]))
    tn = dict(zip(daily["time"], daily.get("temperature_2m_min") or []))
    clim = I.tmax_climatology(daily, cfg["base_period"])
    res = {"leads": {}}
    for k in LEADS:
        fx, fn = {d: v[0] for d, v in fc[k].items()}, {d: v[1] for d, v in fc[k].items()}
        days = [d for d in fx if tx.get(d) is not None]
        res["leads"][str(k)] = {
            "tmax": errors(fx, tx), "tmin": errors(fn, tn),
            "tmax_p95": contingency([(fx[d] >= clim[d[5:7]]["p95"], tx[d] >= clim[d[5:7]]["p95"]) for d in days]),
            "frost": contingency([(fn[d] <= 0, tn[d] <= 0) for d in fn if tn.get(d) is not None])}
    rows = heat_windows(fc, tx, clim, cfg["hazards"]["heat"], cfg["indicators"])
    res["heat_level"] = {str(n): contingency([(f >= n, o >= n) for _, f, o in rows]) for n in (1, 2, 3)}
    res["period"] = [rows[0][0], rows[-1][0]] if rows else None
    return res


def pool(items):
    """جمع جداول التوافق عبر المحافظات، ثم حساب المقاييس من المجموع (لا متوسط النسب)."""
    items = [x for x in items if x]
    s = {k: sum(x[k] for x in items) for k in ("hits", "misses", "false_alarms", "correct_negatives")}
    return contingency([(True, True)] * s["hits"] + [(False, True)] * s["misses"] + [(True, False)] * s["false_alarms"]
                       + [(False, False)] * s["correct_negatives"])


def summarize(per_gov):
    g = list(per_gov.values())
    wavg = lambda xs, f: round(sum(x[f] * x["n"] for x in xs) / sum(x["n"] for x in xs), 2) if xs else None  # noqa: E731
    leads = {}
    for k in map(str, LEADS):
        L = [x["leads"][k] for x in g]
        leads[k] = {v: {f: wavg([x[v] for x in L if x[v]], f) for f in ("bias", "mae")} for v in ("tmax", "tmin")}
        leads[k].update({e: pool([x[e] for x in L]) for e in ("tmax_p95", "frost")})
    return {"leads": leads, "heat_level": {n: pool([x["heat_level"][n] for x in g]) for n in ("1", "2", "3")}}


def load(path=OUT):
    p = Path(path)
    return json.loads(p.read_text("utf-8")) if p.exists() else None
