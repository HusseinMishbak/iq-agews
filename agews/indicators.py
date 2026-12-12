"""حساب المؤشرات. مكتبة Python القياسية فقط.

SPI/SPEI هنا بصيغة لا-معلمية (Non-parametric): يُحوَّل الترتيب التجريبي للمجموع
مقابل فترة الأساس إلى قيمة على التوزيع الطبيعي المعياري (صيغة Gringorten).
هذه الصيغة شائعة في المنظومات التشغيلية حين تكون السلاسل قصيرة أو كثيرة الأصفار،
وتعطي قيماً قريبة من SPI القائم على توزيع غاما في معظم الحالات.
"""
import calendar
import math
import random
from datetime import date
from statistics import NormalDist, mean

ND = NormalDist()


def ym(t):
    return t[:7]


def prev_months(key, k):
    y, m = int(key[:4]), int(key[5:7])
    out = []
    for _ in range(k):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return out


def monthly_aggregate(daily):
    """إرجاع {YYYY-MM: {p, wb, sm, complete}} من السلسلة اليومية."""
    acc = {}
    for i, t in enumerate(daily["time"]):
        k = ym(t)
        a = acc.setdefault(k, {"p": 0.0, "et0": 0.0, "sm": [], "np": 0, "ne": 0})
        p = daily["precipitation_sum"][i]
        e = daily["et0_fao_evapotranspiration"][i]
        s = daily["soil_moisture_0_to_7cm_mean"][i]
        if p is not None:       # اكتمال كل متغير على حدة: نقص ET0 يُسقط SPEI وحده
            a["p"] += p
            a["np"] += 1
        if e is not None:
            a["et0"] += e
            a["ne"] += 1
        if s is not None:
            a["sm"].append(s)
    out = {}
    for k, a in acc.items():
        days = calendar.monthrange(int(k[:4]), int(k[5:7]))[1]
        out[k] = {
            "p": a["p"], "wb": a["p"] - a["et0"] if a["ne"] >= days else None,
            "sm": mean(a["sm"]) if a["sm"] else None,
            "complete": a["np"] >= days,
        }
    return out


def empirical_prob(x, sample):
    """احتمال تجريبي بصيغة Gringorten مع معالجة القيم المتساوية."""
    n = len(sample)
    below = sum(1 for s in sample if s < x)
    equal = sum(1 for s in sample if s == x)
    rank = below + (equal + 1) / 2.0
    p = (rank - 0.44) / (n + 0.12)
    return min(max(p, 0.001), 0.999)


def percentile(x, sample):
    return 100.0 * empirical_prob(x, sample)


def quantile(sample, q):
    s = sorted(sample)
    if not s:
        return None
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def standardized_index(monthly, var, k, base, min_clim=None):
    """SPI (var=p) أو SPEI (var=wb) لنافذة k أشهر، لكل شهر مكتمل."""
    keys = sorted(m for m in monthly if monthly[m]["complete"])
    keyset = set(keys)
    totals = {}
    for key in keys:
        win = prev_months(key, k)
        if all(w in keyset and monthly[w][var] is not None for w in win):
            totals[key] = sum(monthly[w][var] for w in win)
    by_cal = {}
    for key, v in totals.items():
        if base[0] <= int(key[:4]) <= base[1]:
            by_cal.setdefault(key[5:7], []).append(v)
    out = {}
    for key, v in totals.items():
        sample = by_cal.get(key[5:7], [])
        if len(sample) < 20:
            continue
        if min_clim is not None and var == "p" and mean(sample) < min_clim:
            out[key] = None  # موسم جاف مناخياً: المؤشر بلا معنى
            continue
        out[key] = round(ND.inv_cdf(empirical_prob(v, sample)), 2)
    return out


def monthly_precip(daily):
    """{YYYY-MM: {p, complete}} من سلسلة هطول يومية فقط (مثل CHIRPS). الشهر ناقص إذا نقص يوم."""
    acc = {}
    for t, v in zip(daily["time"], daily["precipitation_sum"]):
        a = acc.setdefault(t[:7], {"p": 0.0, "n": 0})
        if v is not None:
            a["p"] += v
            a["n"] += 1
    return {k: {"p": a["p"], "complete": a["n"] >= calendar.monthrange(int(k[:4]), int(k[5:7]))[1]}
            for k, a in acc.items()}


def series_agreement(a, b, threshold=-1.0):
    """اتفاق سلسلتين شهريتين من SPI: ارتباط بيرسون، ونسبة الأشهر التي يتفقان فيها على الجفاف (≤ العتبة)
    من أشهر الجفاف في أيٍّ منهما."""
    keys = sorted(k for k in a if a.get(k) is not None and b.get(k) is not None)
    if len(keys) < 60:
        return None
    x, y = [a[k] for k in keys], [b[k] for k in keys]
    mx, my = mean(x), mean(y)
    sxy = sum((p - mx) * (q - my) for p, q in zip(x, y))
    sx = sum((p - mx) ** 2 for p in x) ** 0.5
    sy = sum((q - my) ** 2 for q in y) ** 0.5
    either = [k for k in keys if a[k] <= threshold or b[k] <= threshold]
    both = [k for k in either if a[k] <= threshold and b[k] <= threshold]
    return {"n_months": len(keys), "r": round(sxy / (sx * sy), 2) if sx and sy else None,
            "drought_agreement": round(len(both) / len(either), 2) if either else None, "drought_months": len(either)}


def monthly_percentile(monthly, var, base):
    by_cal = {}
    for key, a in monthly.items():
        if a["complete"] and a[var] is not None and base[0] <= int(key[:4]) <= base[1]:
            by_cal.setdefault(key[5:7], []).append(a[var])
    out = {}
    for key, a in monthly.items():
        if a["complete"] and a[var] is not None and len(by_cal.get(key[5:7], [])) >= 20:
            out[key] = round(percentile(a[var], by_cal[key[5:7]]), 1)
    return out


def river_monthly_q30_pct(river, base, today=None):
    """مئين متوسط التصريف لآخر 30 يوماً من كل شهر مقابل الأشهر نفسها في فترة الأساس."""
    if not river:
        return {}
    times, q = river["time"], river["river_discharge"]
    today = (today or date.today()).isoformat()
    month_end_idx = {}
    for i, t in enumerate(times):
        if t <= today and q[i] is not None:
            month_end_idx[ym(t)] = i
    q30 = {}
    for key, i in month_end_idx.items():
        last_day = calendar.monthrange(int(key[:4]), int(key[5:7]))[1]
        if times[i][8:10] != f"{last_day:02d}":
            continue
        win = [v for v in q[max(0, i - 29): i + 1] if v is not None]
        if len(win) >= 25:
            q30[key] = mean(win)
    by_cal = {}
    for key, v in q30.items():
        if base[0] <= int(key[:4]) <= base[1]:
            by_cal.setdefault(key[5:7], []).append(v)
    return {k: round(percentile(v, by_cal[k[5:7]]), 1) for k, v in q30.items() if len(by_cal.get(k[5:7], [])) >= 20}


def seasonal_pct_normal(seas, months=3):
    """نسبة هطول الأشهر الثلاثة القادمة إلى معدل النموذج نفسه (المتوسط − الشذوذ)."""
    if not seas or not seas.get("precipitation_mean"):
        return None, []
    mean_ = seas["precipitation_mean"][:months]
    anom = seas["precipitation_anomaly"][:months]
    if any(v is None for v in mean_ + anom):
        return None, []
    clim = sum(m - a for m, a in zip(mean_, anom))
    if clim <= 1:
        return None, []
    detail = [{"month": seas["time"][i][:7], "mean": round(mean_[i], 1), "clim": round(mean_[i] - anom[i], 1)} for i in range(months)]
    return round(100.0 * sum(mean_) / clim, 0), detail


def tmax_climatology(daily, base):
    by_m = {}
    for i, t in enumerate(daily["time"]):
        v = daily["temperature_2m_max"][i]
        if v is not None and base[0] <= int(t[:4]) <= base[1]:
            by_m.setdefault(t[5:7], []).append(v)
    return {m: {"p90": quantile(v, 0.90), "p95": quantile(v, 0.95), "p99": quantile(v, 0.99)} for m, v in by_m.items()}


def _max_run(flags):
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def heat_indicators(fc16, clim):
    tmax = fc16["temperature_2m_max"]
    times = fc16["time"]
    p90 = [v is not None and v >= clim[t[5:7]]["p90"] for t, v in zip(times, tmax)]
    p95 = [v is not None and v >= clim[t[5:7]]["p95"] for t, v in zip(times, tmax)]
    p99 = [v is not None and clim[t[5:7]].get("p99") is not None and v >= clim[t[5:7]]["p99"] for t, v in zip(times, tmax)]
    vals = [v for v in tmax if v is not None]
    return {
        "heat_run_p90": _max_run(p90),
        "heat_run_p95": _max_run(p95),
        "heat_run_p99": _max_run(p99),
        "tmax_fc_max": round(max(vals), 1) if vals else None,
        "_series": [{"t": t, "tmax": v} for t, v in zip(times, tmax)],
    }


FROST_SPRING_MONTHS = (3, 4)  # افتراضي؛ الإعداد يحدد الأشهر الحساسة لكل منطقة زراعية


def frost_sensitive_months(hazard, zone):
    """أشهر طرد السنابل والإزهار حسب المنطقة الزراعية (تتأخر شمالاً ومع الارتفاع)."""
    return tuple((hazard.get("sensitive_months_by_zone") or {}).get(zone, FROST_SPRING_MONTHS))


WINTER_MONTHS = (11, 12, 1, 2)


def tmin_climatology(daily, base):
    """GEV لأدنى حرارة صغرى في كل شتاء (تشرين الثاني–شباط) خلال فترة الأساس.
    يُلاءَم التوزيع على سالب القيم الدنيا (قيم قصوى)، فيُقدَّر تكرار برد بعينه محلياً."""
    if not daily or not daily.get("temperature_2m_min"):
        return None
    seasons = {}
    for t, v in zip(daily["time"], daily["temperature_2m_min"]):
        m, y = int(t[5:7]), int(t[:4])
        if v is None or m not in WINTER_MONTHS:
            continue
        sy = y if m >= 11 else y - 1
        if base[0] <= sy <= base[1] - 1:
            seasons[sy] = min(seasons.get(sy, 99), v)
    if len(seasons) < 20 or len(set(seasons.values())) < 5:
        return None
    params = gev_fit([-v for v in seasons.values()])
    if params[1] <= 0:
        return None
    return {"gev_neg_min": params, "n_seasons": len(seasons)}


def gev_cdf(params, x):
    xi, alpha, k = params
    if k == 0:
        return math.exp(-math.exp(-(x - xi) / alpha))
    z = 1 - k * (x - xi) / alpha
    if z <= 0:
        return 1.0 if k > 0 else 0.0
    return math.exp(-z ** (1 / k))


def cold_return_period(clim, tmin):
    """فترة العودة (سنوات) لأدنى صغرى بهذه البرودة في الشتاء، من GEV المحلي."""
    f = gev_cdf(clim["gev_neg_min"], -tmin)
    return round(min(1 / (1 - f), 1000.0), 1) if f < 1 else 1000.0


def frost_indicators(fc16, active_months, clim=None, spring_months=FROST_SPRING_MONTHS, winter_bias=None):
    """مؤشرات الصقيع في أيام التوقع الواقعة ضمن موسمه.
    - tmin_fc_min_spring: أدنى صغرى في أشهر طرد السنابل والإزهار للمنطقة (عتبات مطلقة).
    - winter_cold_rp: فترة عودة أبرد صغرى متوقعة في الشتاء حسب GEV المحلي، بشرط الصقيع (≤ 0°م).
      المحاصيل الشتوية متأقلمة مع البرد المعتاد محلياً، فالضرر من البرد النادر لا المعتاد.
    - winter_bias: {"MM": °م} انحياز التوقع عن ERA5-Land، يُطرح قبل حساب winter_cold_rp وحده، لأن مناخه
      المرجعي من ERA5-Land. العتبات المطلقة (tmin_fc_min_spring) تبقى على التوقع الخام.
    ترجع None إذا لم يقع أي يوم في الأشهر النشطة (خارج الموسم، لا غياب بيانات)."""
    tmin = fc16.get("temperature_2m_min")
    if not tmin:
        return {}
    days = [(t, v) for t, v in zip(fc16["time"], tmin) if int(t[5:7]) in active_months]
    if not days:
        return None
    vals = [v for _, v in days if v is not None]
    if not vals:
        return {}
    spring = [v for t, v in days if v is not None and int(t[5:7]) in spring_months]
    wb = winter_bias or {}
    winter = [v - wb.get(t[5:7], 0.0) for t, v in days if v is not None and int(t[5:7]) in WINTER_MONTHS and int(t[5:7]) not in spring_months]
    rp = None
    if winter and clim:
        w = min(winter)
        rp = cold_return_period(clim, w) if w <= 0 else 0.0
    return {"tmin_fc_min": round(min(vals), 1), "frost_days_fc": sum(1 for v in vals if v <= 0),
            "tmin_fc_min_spring": round(min(spring), 1) if spring else None,
            "winter_cold_rp": rp,
            **({"tmin_winter_adjusted": round(min(winter), 1)} if winter and winter_bias else {})}


def thi(t, rh):
    """مؤشر الحرارة والرطوبة للماشية (NRC 1971؛ المعادلة المستخدمة في دليل Armstrong 1994)."""
    return (1.8 * t + 32) - (0.55 - 0.0055 * rh) * (1.8 * t - 26)


THI_FLOORS = {1: 79, 2: 84, 3: 89}         # 79 "خطر" و84 "طوارئ": Livestock Weather Hazard Guide (Missouri G2099). 89: قرب بداية "شديد" عند Armstrong 1994 (90)
THI_PCTL = {1: 0.90, 2: 0.95, 3: 0.99}


def thi_climatology(daily, base):
    """المئينات 90 و95 و99 الشهرية لمؤشر THI اليومي في فترة الأساس (يحتاج الرطوبة)."""
    if not daily or not daily.get("relative_humidity_2m_min"):
        return None
    by_m = {}
    for t, x, h in zip(daily["time"], daily["temperature_2m_max"], daily["relative_humidity_2m_min"]):
        if x is not None and h is not None and base[0] <= int(t[:4]) <= base[1]:
            by_m.setdefault(t[5:7], []).append(thi(x, h))
    if not by_m:
        return None
    return {m: {k: quantile(v, q) for k, q in THI_PCTL.items()} for m, v in by_m.items()}


def thi_indicators(fc16, clim=None):
    """THI اليومي من الحرارة العظمى والرطوبة الصغرى المتوقعتين (ذروة الإجهاد بعد الظهر).
    الإجهاد الصيفي المزمن معتاد في العراق، فالإنذار للإجهاد غير المعتاد محلياً: يوم المستوى k
    يتجاوز المئين الشهري المحلي والحد الفسيولوجي (THI_FLOORS) معاً. بلا مناخ مرجعي تُستخدم الحدود وحدها."""
    tmax, rh = fc16.get("temperature_2m_max"), fc16.get("relative_humidity_2m_min")
    if not tmax or not rh:
        return {}
    daily = [round(thi(t, h), 1) if t is not None and h is not None else None for t, h in zip(tmax, rh)]
    vals = [v for v in daily if v is not None]
    if not vals:
        return {}

    def lim(t, k):
        c = (clim or {}).get(t[5:7])
        return max(THI_FLOORS[k], c[k]) if c else THI_FLOORS[k]
    flags = {k: [v is not None and v >= lim(t, k) for t, v in zip(fc16["time"], daily)] for k in (1, 2, 3)}
    return {"thi_fc_max": max(vals),
            "thi_run_l1": _max_run(flags[1]), "thi_run_l2": _max_run(flags[2]), "thi_days_l3": sum(flags[3]),
            "thi_relative": bool(clim),
            "_series": [{"t": t, "thi": v} for t, v in zip(fc16["time"], daily)]}


DUST_PCTL = {"p90": 0.90, "p98": 0.98, "p995": 0.995}
# المناخ المرجعي من CAMS Global وحده (النموذج نفسه الذي يُصدر التوقع، انظر sources.DUST_DOMAIN)
DUST_MODEL_SINCE = "2022-08-04"


def dust_climatology(hist, min_years=4):
    """مئينات أقصى الغبار اليومي في أرشيف CAMS للمحافظة (منذ تغيير النموذج). النموذج يقلل الذروات
    مقارنة بالمحطات، فالعتبة تُقاس على مناخ النموذج نفسه الذي يُصدر التوقع، لا بقيم القياسات الأرضية."""
    if not hist or not hist.get("dust"):
        return None
    vals = [v for t, v in zip(hist["time"], hist["dust"]) if v is not None and t >= DUST_MODEL_SINCE]
    if len(vals) < 365 * min_years:
        return None
    return {k: quantile(vals, q) for k, q in DUST_PCTL.items()}


def dust_indicators(dust, clim=None):
    vals = [v for v in dust["dust"] if v is not None]
    out = {"dust_fc_max": round(max(vals), 0) if vals else None}
    for k in DUST_PCTL:
        out[f"dust_ratio_{k}"] = round(max(vals) / clim[k], 2) if vals and clim and clim[k] > 0 else None
    return out


# ---------------------------------------------------------------- فترات العودة (GEV)
def lmoments(sample):
    """أول ثلاثة عزوم-L (Hosking 1990) من عينة: l1, l2, t3."""
    x = sorted(sample)
    n = len(x)
    b0 = sum(x) / n
    b1 = sum(i * x[i] for i in range(n)) / (n * (n - 1))
    b2 = sum(i * (i - 1) * x[i] for i in range(n)) / (n * (n - 1) * (n - 2))
    l1, l2, l3 = b0, 2 * b1 - b0, 6 * b2 - 6 * b1 + b0
    return l1, l2, (l3 / l2 if l2 else 0.0)


def gev_fit(sample):
    """ملاءمة GEV بعزوم-L (Hosking وآخرون 1985). ترجع (xi, alpha, k) بصيغة Hosking."""
    l1, l2, t3 = lmoments(sample)
    c = 2 / (3 + t3) - math.log(2) / math.log(3)
    k = 7.8590 * c + 2.9554 * c * c
    if abs(k) < 1e-6:  # Gumbel
        alpha = l2 / math.log(2)
        return l1 - 0.5772156649 * alpha, alpha, 0.0
    g = math.gamma(1 + k)
    alpha = l2 * k / ((1 - 2 ** (-k)) * g)
    return l1 - alpha * (1 - g) / k, alpha, k


def gev_quantile(params, T):
    """قيمة فترة العودة T سنة."""
    xi, alpha, k = params
    y = -math.log(1 - 1 / T)
    return xi - alpha * math.log(y) if k == 0 else xi + alpha / k * (1 - y ** k)


# حدود قبول هندسية مقترحة لملاءمة GEV، لا معياراً معتمداً من جهة مائية
GEV_MIN_PPCC, GEV_MAX_REL_CI = 0.95, 1.0


def ppcc(sample, params):
    """معامل ارتباط الرسم الاحتمالي بين القمم المرتبة وكمّيات GEV (مواضع Gringorten): فحص حسن الملاءمة."""
    x = sorted(sample)
    n = len(x)
    q = [gev_quantile(params, 1 / (1 - (i - 0.44) / (n + 0.12))) for i in range(1, n + 1)]
    mx, mq = mean(x), mean(q)
    sx, sq = sum((v - mx) ** 2 for v in x), sum((v - mq) ** 2 for v in q)
    return sum((a - mx) * (b - mq) for a, b in zip(x, q)) / (sx * sq) ** 0.5 if sx and sq else 0.0


def return_level(annual_max, T=5, n_boot=500, seed=1991):
    """قيمة فترة العودة مع فاصل ثقة 90% بإعادة المعاينة (bootstrap)."""
    if len(annual_max) < 20:
        return None
    if len(set(annual_max)) < 4:  # سلسلة شبه ثابتة: لا توزيع يُلاءَم، والقيمة للعرض فقط
        top = max(annual_max)
        return {"value": top, "lo": top, "hi": top, "n_years": len(annual_max), "T": T, "method": "GEV غير قابل للملاءمة",
                "shape_k": None, "ppcc": 0.0, "rel_ci": 0.0, "stable": False}
    params = gev_fit(annual_max)
    est = gev_quantile(params, T)
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        s = [rng.choice(annual_max) for _ in annual_max]
        if len(set(s)) > 3:
            boots.append(gev_quantile(gev_fit(s), T))
    boots.sort()
    if len(boots) < 50:  # عينة شبه ثابتة: لا يمكن تقدير الفاصل
        lo = hi = est
    else:
        lo, hi = boots[int(0.05 * len(boots))], boots[int(0.95 * len(boots)) - 1]
    r = ppcc(annual_max, params)
    rel = (hi - lo) / est if est > 0 else float("inf")
    return {"value": est, "lo": lo, "hi": hi, "n_years": len(annual_max), "T": T, "method": "GEV (L-moments) + bootstrap 90%",
            "shape_k": params[2], "ppcc": r, "rel_ci": rel, "stable": est > 0 and r >= GEV_MIN_PPCC and rel <= GEV_MAX_REL_CI}


def flood_thresholds(river, base):
    """عتبات الفيضان من فترة الأساس: المئينان 95 و99 للتصريف اليومي، وفيضان 5 سنوات بملاءمة GEV
    على القمم السنوية مع فاصل ثقة. ترجع None إذا كان السجل أقصر من 10 سنوات."""
    hist = [v for t, v in zip(river["time"], river["river_discharge"]) if v is not None and base[0] <= int(t[:4]) <= base[1]]
    if len(hist) < 3650:
        return None
    ann = {}
    for t, v in zip(river["time"], river["river_discharge"]):
        if v is not None and base[0] <= int(t[:4]) <= base[1]:
            ann.setdefault(t[:4], []).append(v)
    ann = {y: max(v) for y, v in ann.items() if len(v) >= 350}  # سنة ناقصة قد تفوتها الذروة
    rl = return_level(list(ann.values()), 5)
    if not rl:
        return None
    return {"p95": quantile(hist, 0.95), "p99": quantile(hist, 0.99), "rp5": rl["value"],
            "rp5_lo": rl["lo"], "rp5_hi": rl["hi"], "n_years": rl["n_years"], "rp5_method": rl["method"],
            "rp5_stable": rl["stable"], "rp5_ppcc": round(rl["ppcc"], 3), "rp5_period": [min(ann), max(ann)]}


def flood_indicators(river, base, today=None):
    if not river:
        return {}
    today = (today or date.today()).isoformat()
    fc = [v for t, v in zip(river["time"], river["river_discharge"]) if v is not None and t >= today]
    th = flood_thresholds(river, base)
    if not th or not fc:
        return {}
    peak = max(fc)
    return {
        "flood_ratio_p95": round(peak / th["p95"], 2),
        "flood_ratio_p99": round(peak / th["p99"], 2),
        # ملاءمة غير مستقرة: لا قيمة لفترة العودة، فلا يُبنى عليها مستوى
        "flood_ratio_rp5": round(peak / th["rp5"], 2) if th["rp5_stable"] else None,
        "_q": {"peak_fc": round(peak, 0), "p95": round(th["p95"], 0), "p99": round(th["p99"], 0), "rp5": round(th["rp5"], 0),
               "rp5_lo": round(th["rp5_lo"], 0), "rp5_hi": round(th["rp5_hi"], 0), "rp5_years": th["n_years"],
               "rp5_method": th["rp5_method"], "rp5_stable": th["rp5_stable"], "rp5_ppcc": th["rp5_ppcc"],
               "rp5_period": th["rp5_period"]},
    }


# ---------------------------------------------------------------- منتجات الأقسام
HYDRO_CLASSES = [  # على نمط HydroSOS (WMO): خمس فئات حسب المئين
    (10, "much_below", "أدنى كثيراً من المعتاد"),
    (25, "below", "أدنى من المعتاد"),
    (75, "normal", "ضمن المعتاد"),
    (90, "above", "أعلى من المعتاد"),
    (101, "much_above", "أعلى كثيراً من المعتاد"),
]


def hydro_status(pct):
    if pct is None:
        return None
    for lim, code, label in HYDRO_CLASSES:
        if pct < lim:
            return {"code": code, "label": label, "pct": pct}


def river_series(river, days_back=60, today=None):
    """هيدروغراف على نمط GloFAS: آخر 60 يوماً (محاكاة تاريخية) + توقع 30 يوماً."""
    today = today or date.today()
    start, today = date.fromordinal(today.toordinal() - days_back).isoformat(), today.isoformat()
    out = []
    for t, v in zip(river["time"], river["river_discharge"]):
        if v is not None and t >= start:
            out.append({"t": t, "q": round(v, 1), "fc": t >= today})
    return out


def season_rain(monthly, cur, base):
    """الهطول التراكمي للموسم المطري الجاري (من تشرين الأول) مقابل المناخ – على نمط FEWS NET EWX."""
    y, m = int(cur[:4]), int(cur[5:7])
    start_y = y if m >= 10 else y - 1
    order = [10, 11, 12, 1, 2, 3, 4, 5]
    rows = []
    for i, mm in enumerate(order):
        yy = start_y if mm >= 10 else start_y + 1
        key = f"{yy:04d}-{mm:02d}"
        clim = []
        for by in range(base[0], base[1]):
            tot, ok = 0.0, True
            for mm2 in order[: i + 1]:
                k2 = f"{by if mm2 >= 10 else by + 1:04d}-{mm2:02d}"
                if k2 not in monthly or not monthly[k2]["complete"]:
                    ok = False
                    break
                tot += monthly[k2]["p"]
            if ok:
                clim.append(tot)
        actual = None
        if key <= cur and all(f"{start_y if x >= 10 else start_y + 1:04d}-{x:02d}" in monthly for x in order[: i + 1]):
            actual = round(sum(monthly[f"{start_y if x >= 10 else start_y + 1:04d}-{x:02d}"]["p"] for x in order[: i + 1]), 1)
        rows.append({"m": key, "actual": actual, "p20": round(quantile(clim, 0.2), 1) if clim else None,
                     "median": round(quantile(clim, 0.5), 1) if clim else None, "p80": round(quantile(clim, 0.8), 1) if clim else None})
    return {"season": f"{start_y}-{str(start_y + 1)[2:]}", "months": rows}


def dust_daily(dust):
    days = {}
    for t, v in zip(dust["time"], dust["dust"]):
        if v is not None:
            days[t[:10]] = max(days.get(t[:10], 0), v)
    return [{"t": d, "max": round(v)} for d, v in sorted(days.items())]
