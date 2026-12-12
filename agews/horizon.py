"""تحقق التوقع بأفق 1–14 يوماً، على محطات رصد، بتوقعات صدرت فعلاً.

التوقع: Open-Meteo Single Runs API، نموذج ECMWF IFS، تشغيل 00Z كما صدر. يمتد 360 ساعة، فآخر يوم محلي مكتمل هو
اليوم 14. التشغيلات قبل خريف 2024 محفوظة إلى 240 ساعة فقط، فعيّنة الأيام 10–14 أقصر.
المرجع: محطات GSOD وGHCNh من NOAA (agews/stations.py)، وERA5-Land للمقارنة.

الفرق عن verification.py: ذاك بأفق 7 أيام ونموذج best_match ومرجعه إعادة تحليل.
الحدود: المنظومة تستخدم best_match بأفق 16 يوماً، وهذا ECMWF وحده، فالنتيجة تقريب لمهارة المنظومة لا قياس لها.
"""
import json
import random
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://single-runs-api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs"
START = date(2024, 3, 14)   # أول ما توفر في الأرشيف تقريباً
STEP = 3                    # تشغيل كل 3 أيام: ضمن الحد اليومي المجاني، والأيام المتتالية مترابطة أصلاً
LEADS = tuple(range(1, 15))
UTC_SHIFT = 3               # العراق UTC+3 بلا توقيت صيفي


def issue_dates(end, start=START, step=STEP):
    """تواريخ إصدار ثابتة سلفاً، لا تُختار بعد رؤية النتائج."""
    return [(start + timedelta(days=i)).isoformat() for i in range(0, (end - start).days + 1, step)]


def run_days(run, hourly):
    """{أفق: (عظمى، صغرى)} للأيام المحلية المكتملة (24 ساعة). run للتوثيق: الساعة 0 هي 00Z منه."""
    out = {}
    for k in LEADS:
        w = hourly[24 * k - UTC_SHIFT:24 * (k + 1) - UTC_SHIFT]
        if len(w) == 24 and None not in w:
            out[k] = (max(w), min(w))
    return out


def fetch(govs, issues, store, get=None, sleep=time.sleep, log=print):
    """{إصدار: {محافظة: {أفق: [عظمى، صغرى]}}}، وNone لتشغيل غير محفوظ في الأرشيف. يُستأنف من store."""
    from . import sources as S
    get = get or S._get
    store = Path(store)
    done = json.loads(store.read_text("utf-8")) if store.exists() else {}
    q = {"latitude": ",".join(str(g["lat"]) for g in govs), "longitude": ",".join(str(g["lon"]) for g in govs),
         "hourly": "temperature_2m", "models": MODEL, "forecast_days": 16}
    for d in issues:
        if d in done:
            continue
        for n in range(30):
            try:
                r = get(URL, {**q, "run": d + "T00:00"}, retries=1)
                r = r if isinstance(r, list) else [r]
                done[d] = {g["id"]: {str(k): list(v) for k, v in run_days(d, x["hourly"]["temperature_2m"]).items()} for g, x in zip(govs, r)}
                break
            except S.RateLimited as e:       # حد الدقيقة أو الساعة يُنتظر، والحد اليومي يوقف الجلب
                S._BLOCKED.pop(urllib.parse.urlparse(URL).netloc, None)
                if "daily" in str(e).lower():
                    raise
                sleep(600 if "hourly" in str(e).lower() else 65)
            except (OSError, RuntimeError) as e:
                if "not available" in str(e):
                    done[d] = None
                    break
                if n == 29:
                    raise
                sleep(20)
        else:
            raise RuntimeError("تجاوز حد الطلبات لم ينته")
        store.write_text(json.dumps(done), "utf-8")
        log(f"  {d}: {'لا تشغيل محفوظ' if done[d] is None else 'ok'}", flush=True)
    return done


# ---------------------------------------------------------------- القياس
WINDOWS = {"1-7": (1, 7), "8-14": (8, 14)}
BLOCK_DAYS = 30             # إعادة المعاينة بالأشهر لا بالصفوف: الأيام والمحافظات المتجاورة مترابطة
BOOT = 1000
MIN_EVENTS = 10


def _rates(h, m, f):
    return (h / (h + m) if h + m else None, f / (h + f) if h + f else None)


def _block(d):
    return date.fromisoformat(d).toordinal() // BLOCK_DAYS


def _interval(values):
    v = sorted(x for x in values if x is not None)
    return [round(v[int(0.025 * len(v))], 2), round(v[min(int(0.975 * len(v)), len(v) - 1)], 2)] if len(v) >= 0.9 * BOOT else None


def skill(rows):
    """rows: [(تاريخ الإصدار، توقع، رصد)]. POD وFAR بفواصل 95% من إعادة معاينة كتل زمنية."""
    blocks = {}
    for d, f, o in rows:
        b = blocks.setdefault(_block(d), [0, 0, 0])
        if f or o:
            b[0 if f and o else 1 if o else 2] += 1
    b = [blocks[k] for k in sorted(blocks)]
    h, m, fa = (sum(x[i] for x in b) for i in range(3))
    out = {"n": len(rows), "hits": h, "misses": m, "false_alarms": fa, "pod": None, "far": None, "pod_ci": None, "far_ci": None}
    pod, far = _rates(h, m, fa)
    if h + m >= MIN_EVENTS:
        out["pod"] = round(pod, 2)
    if h + fa >= MIN_EVENTS:
        out["far"] = round(far, 2)
    live = [x for x in b if any(x)]
    if len(live) > 1:
        rng = random.Random(1)
        s = [_rates(*(sum(x[i] for x in pick) for i in range(3))) for pick in (rng.choices(b, k=len(b)) for _ in range(BOOT))]
        out["pod_ci"] = _interval([x[0] for x in s]) if out["pod"] is not None else None
        out["far_ci"] = _interval([x[1] for x in s]) if out["far"] is not None else None
    return out


def _target(issue, k):
    return (date.fromisoformat(issue) + timedelta(days=k)).isoformat()


def pairs(fc, obs, k, var):
    """[(إصدار، محافظة، يوم، توقع، رصد)] لأفق واحد. var: 0 العظمى، 1 الصغرى."""
    out = []
    for d, govs in fc.items():
        t = _target(d, k)
        for g, leads in (govs or {}).items():
            if str(k) in leads and t in obs.get(g, {}):
                out.append((d, g, t, leads[str(k)][var], obs[g][t][var]))
    return out


def lead_errors(fc, obs, k, var, clim):
    """الانحياز والخطأ المطلق، ومعهما خطأ من يتوقع متوسط الشهر دائماً: ما دونه فيه مهارة."""
    p = [x for x in pairs(fc, obs, k, var) if x[2][5:7] in clim.get(x[1], {})]
    if not p:
        return None
    n, blocks = len(p), {}
    for d, g, t, f, o in p:
        b = blocks.setdefault(_block(d), [0.0, 0])
        b[0] += abs(clim[g][t[5:7]] - o) - abs(f - o)
        b[1] += 1
    b, rng = [blocks[k] for k in sorted(blocks)], random.Random(1)
    gain = _interval([sum(x[0] for x in pick) / sum(x[1] for x in pick) for pick in (rng.choices(b, k=len(b)) for _ in range(BOOT))]) if len(b) > 1 else None
    return {"gain_ci": gain, "n": n, "bias": round(sum(f - o for *_, f, o in p) / n, 2), "mae": round(sum(abs(f - o) for *_, f, o in p) / n, 2),
            "clim_mae": round(sum(abs(clim[g][t[5:7]] - o) for _, g, t, _, o in p) / n, 2)}


def skill_to_day(leads):
    """آخر أفق متصل يقل فيه خطأ العظمى عن خطأ من يتوقع متوسط الشهر دائماً، بفاصل ثقة لا يبلغ الصفر."""
    last = 0
    for k in sorted(leads, key=int):
        e = leads[k]["tmax"]
        if not e or not e["gain_ci"] or e["gain_ci"][0] <= 0:
            break
        last = int(k)
    return last


def window_rows(fc, obs, span, level_fc, level_obs, var=0):
    """[(إصدار، محافظة، مستوى التوقع، المستوى المتحقق)]. نافذة ينقصها يوم في أي طرف تُهمل."""
    out = []
    for d, govs in fc.items():
        ks = range(span[0], span[1] + 1)
        days = [_target(d, k) for k in ks]
        for g, leads in (govs or {}).items():
            if all(str(k) in leads for k in ks) and all(t in obs.get(g, {}) for t in days):
                f, o = level_fc(g, days, [leads[str(k)][var] for k in ks]), level_obs(g, days, [obs[g][t][var] for t in days])
                if f is not None and o is not None:
                    out.append((d, g, f, o))
    return out


def verdict(target, m, first_issue):
    """هدف تضعه الجهة قبل رؤية النتائج، ويُحكم بطرف فاصل الثقة لا بالقيمة الوسطى."""
    if not target or target.get("pod_min") is None or target.get("far_max") is None or not target.get("set_by") or not target.get("set_on"):
        return "no_target"
    if target["set_on"] > first_issue:
        return "target_after_data"
    ok = m.get("pod_ci") and m.get("far_ci") and m["pod_ci"][0] >= target["pod_min"] and m["far_ci"][1] <= target["far_max"]
    return "met" if ok else "not_shown"
