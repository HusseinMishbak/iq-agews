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
BIAS = ROOT / "config" / "forecast_bias.json"
SPLIT = "2025-06-30"     # ما قبله لتقدير الانحياز، وما بعده لاختباره
MIN_GAIN = 0.10           # يُعتمد التصحيح فقط إن خفّض الخطأ المطلق خارج العينة 10% على الأقل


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


def windows(fc, obs, level, var):
    """[(يوم الإصدار، مستوى التوقع، المستوى المتحقق)] على الأيام السبعة التالية. var: 0 العظمى، 1 الصغرى.
    level(days, values) يطبق القواعد التشغيلية نفسها ويعيد المستوى، أو None خارج الموسم."""
    rows = []
    for d in sorted(fc[1]):
        t0 = date.fromisoformat(d) - timedelta(days=1)
        days = [(t0 + timedelta(days=k)).isoformat() for k in LEADS]
        f, o = [fc[k].get(x, (None, None))[var] for k, x in zip(LEADS, days)], [obs.get(x) for x in days]
        if None in f or None in o:
            continue
        lv = level(days, f), level(days, o)
        if None not in lv:
            rows.append((t0.isoformat(), *lv))
    return rows


def heat_windows(fc, obs, clim, hazard, labels):
    def level(days, s):
        ind = I.heat_indicators({"time": days, "temperature_2m_max": s}, clim)
        return evaluate(hazard, {k: v for k, v in ind.items() if not k.startswith("_")}, labels)["level"]
    return windows(fc, obs, level, 0)


def winter_windows(fc, obs, clim, hazard, labels, zone):
    """مستوى برد الشتاء وحده (فترة العودة المحلية)، خارج أشهر الإزهار ذات العتبات المطلقة."""
    spring = I.frost_sensitive_months(hazard, zone)

    def level(days, s):
        if any(int(d[5:7]) not in I.WINTER_MONTHS or int(d[5:7]) in spring for d in days):
            return None
        ind = I.frost_indicators({"time": days, "temperature_2m_min": s}, hazard["active_months"], clim, spring)
        return evaluate(hazard, ind, labels)["level"]
    return windows(fc, obs, level, 1)


# ---------------------------------------------------------------- تصحيح الانحياز
MIN_BIAS_DAYS = 60


def fit_bias(fc, daily, until=None):
    """{"tmax"|"tmin": {"01".."12": °م}}: متوسط (توقع − ERA5-Land) للشهر وجاريه، على الآفاق 1–7."""
    obs = {"tmax": dict(zip(daily["time"], daily["temperature_2m_max"])), "tmin": dict(zip(daily["time"], daily["temperature_2m_min"]))}
    out = {}
    for i, v in enumerate(("tmax", "tmin")):
        by = {}
        for k in LEADS:
            for d, x in fc[k].items():
                if obs[v].get(d) is not None and (until is None or d <= until):
                    by.setdefault(int(d[5:7]), []).append(x[i] - obs[v][d])
        out[v] = {}
        for m in range(1, 13):
            e = [x for j in ((m - 2) % 12 + 1, m, m % 12 + 1) for x in by.get(j, [])]
            if len(e) >= MIN_BIAS_DAYS * len(LEADS):
                out[v][f"{m:02d}"] = round(sum(e) / len(e), 2)
    return out


def corrected(fc, bias):
    b = lambda v, d: bias[v].get(d[5:7], 0.0)  # noqa: E731
    return {k: {d: (x[0] - b("tmax", d), x[1] - b("tmin", d)) for d, x in days.items()} for k, days in fc.items()}


def bias_trial(fc, daily, cfg, zone, split):
    """يُقدَّر الانحياز حتى split، ويُقاس أثره على ما بعده فقط: {"raw"|"corrected": {...}}."""
    tx, tn = dict(zip(daily["time"], daily["temperature_2m_max"])), dict(zip(daily["time"], daily["temperature_2m_min"]))
    cx, cn = I.tmax_climatology(daily, cfg["base_period"]), I.tmin_climatology(daily, cfg["base_period"])
    H, L = cfg["hazards"], cfg["indicators"]
    res = {}
    for name, f in (("raw", fc), ("corrected", corrected(fc, fit_bias(fc, daily, split)))):
        f = {k: {d: v for d, v in days.items() if d > split} for k, days in f.items()}
        hw, ww = heat_windows(f, tx, cx, H["heat"], L), winter_windows(f, tn, cn, H["frost"], L, zone)
        res[name] = {"tmax": errors({d: v[0] for d, v in f[3].items()}, tx), "tmin": errors({d: v[1] for d, v in f[3].items()}, tn),
                     "heat": {str(n): contingency([(a >= n, o >= n) for _, a, o in hw]) for n in (1, 2, 3)},
                     "winter_cold": {str(n): contingency([(a >= n, o >= n) for _, a, o in ww]) for n in (1, 2, 3)}}
    return res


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


MIN_GOVS_EVENT = 3


def spatial_hits(rows_by_gov, level, min_govs=MIN_GOVS_EVENT):
    """الإصابة المكانية: في كل يوم إصدار تحقق بعده المستوى في min_govs محافظات فأكثر، كم منها حددها التوقع؟

    pod: متوسط (محافظات أصابها التوقع / محافظات متأثرة). overlap: المشترك / اتحاد المتوقع والمتأثر، ويعاقب التوسع الزائد.
    نوافذ الأيام المتتالية متداخلة، فعدد الأيام ليس عدد أحداث مستقلة."""
    days = {}
    for gid, rows in rows_by_gov.items():
        for d, f, o in rows:
            days.setdefault(d, []).append((gid, f >= level, o >= level))
    pods, over, whole = [], [], 0
    for rs in days.values():
        obs, fc = {g for g, _, o in rs if o}, {g for g, f, _ in rs if f}
        if len(rs) == len(rows_by_gov) and len(obs) >= min_govs:
            pods.append(len(obs & fc) / len(obs))
            over.append(len(obs & fc) / len(obs | fc))
            whole += not obs & fc
    n = len(pods)
    return {"days": n, "min_govs": min_govs, "pod": round(sum(pods) / n, 2) if n else None,
            "overlap": round(sum(over) / n, 2) if n else None, "days_fully_missed": whole}


def winter_bias(gov_id, path=None):
    """انحياز الصغرى الشهري للمحافظة إن اجتاز الاختبار خارج العينة، وإلا None."""
    b = (load(path or BIAS) or {}).get("governorates", {}).get(gov_id)
    return b["tmin"] if b and b["apply"] else None


def load(path=OUT):
    p = Path(path)
    return json.loads(p.read_text("utf-8")) if p.exists() else None
