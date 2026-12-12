"""أداء المنظومة: اختبار رجعي لكل خطر، ومهارة الجفاف، وانتظام تغذية البيانات، والتحقق من التوقع الموسمي.

أربعة أشياء منفصلة لا يُستدل بأحدها على الآخر:
1. تقييم العتبات على السجل (Reanalysis-based Threshold Evaluation): للحر والصقيع والماشية والغبار
   والفيضان. لكل يوم تُؤخذ الأيام التالية من إعادة التحليل بدل التوقع وتُطبَّق القواعد نفسها.
   يقيس كم مرة تُتجاوز العتبة، ولا يقيس مهارة توقع. (الدوال *_hindcast تعني هذا، لا hindcast لنموذج توقع.)
2. كشف أحداث تاريخية: مواسم الجفاف المرجعية، بجدول توافق كامل (POD وFAR وCSI)، داخل عينة المعايرة.
3. مهارة توقع حقيقية: agews/verification.py، بتوقعات صدرت فعلاً (الحرارة، 1–7 أيام).
4. جودة تغذية البيانات.
- التوقع الموسمي: يُحفظ كل توقع يصدر، ويُقارن بالهطول المرصود حين تكتمل أشهره الثلاثة.
  لا توجد أرشيفات hindcast لـ SEAS5 في المصادر المفتوحة المستخدمة، فالمهارة تتراكم من الآن.
"""
import json
from datetime import date, datetime
from pathlib import Path

from . import forecast_log as FL
from . import indicators as I
from . import thresholds as TH
from . import verification as VF
from .triggers import evaluate

ROOT = Path(__file__).resolve().parent.parent
HEAT_WINDOW, FLOOD_WINDOW = 16, 30


# ------------------------------------------------------------------ أدوات عامة

def _years_summary(levels_by_day, times, base_years=None):
    """من مستوى كل يوم: فترة العودة لكل مستوى وأيام الإنذار في السنة."""
    by_year, days = {}, {}
    for t, lv in zip(times, levels_by_day):
        y = t[:4]
        if base_years and not (base_years[0] <= int(y) <= base_years[1]):
            continue
        by_year[y] = max(by_year.get(y, 0), lv)
        for k in (1, 2, 3):
            if lv >= k:
                days.setdefault(k, {}).setdefault(y, 0)
                days[k][y] += 1
    n = len(by_year) or 1
    freq = {str(k): sum(1 for v in by_year.values() if v >= k) for k in (1, 2, 3)}
    return {
        "years": len(by_year),
        "by_year": by_year,
        "freq": freq,
        "return_period": {k: (round(n / c, 1) if c else None) for k, c in freq.items()},
        "days_per_year": {str(k): round(sum(days.get(k, {}).values()) / n, 1) for k in (1, 2, 3)},
    }


def _complete_years(times):
    """السنوات الكاملة في السجل (تستبعد السنة الجارية الناقصة)."""
    if not times:
        return None
    first, last = int(times[0][:4]), int(times[-1][:4])
    if times[-1][5:] < "12-31":
        last -= 1
    if times[0][5:] > "01-01":
        first += 1
    return (first, last) if last >= first else None


# ------------------------------------------------------------------ الحر

def heat_hindcast(daily, hazard, labels, base, today=None):
    """مستوى الحر لكل يوم لو كان التوقع مطابقاً للمرصود في الأيام الستة عشر التالية."""
    today = (today or date.today()).isoformat()
    clim = I.tmax_climatology(daily, base)
    times, tmax = [], []
    for t, v in zip(daily["time"], daily["temperature_2m_max"]):
        if t < today:
            times.append(t)
            tmax.append(v)
    p90 = [v is not None and v >= clim[t[5:7]]["p90"] for t, v in zip(times, tmax)]
    p95 = [v is not None and v >= clim[t[5:7]]["p95"] for t, v in zip(times, tmax)]
    p99 = [v is not None and v >= clim[t[5:7]]["p99"] for t, v in zip(times, tmax)]
    levels, starts = [], []
    for i in range(0, len(times) - HEAT_WINDOW + 1):
        w = tmax[i:i + HEAT_WINDOW]
        vals = [v for v in w if v is not None]
        if not vals:
            continue
        ind = {"heat_run_p90": I._max_run(p90[i:i + HEAT_WINDOW]),
               "heat_run_p95": I._max_run(p95[i:i + HEAT_WINDOW]),
               "heat_run_p99": I._max_run(p99[i:i + HEAT_WINDOW]),
               "tmax_fc_max": round(max(vals), 1)}
        levels.append(evaluate(hazard, ind, labels)["level"])
        starts.append(times[i])
    return levels, starts


# ------------------------------------------------------------------ الصقيع

def frost_hindcast(daily, hazard, labels, base=(1991, 2020), today=None, zone=None):
    """مستوى الصقيع لكل يوم لو كانت الصغرى في الأيام الستة عشر التالية معروفة (ERA5-Land فقط:
    أرشيف Open-Meteo المستخدم هنا بلا حرارة صغرى)."""
    if not daily.get("temperature_2m_min"):
        return [], []
    today = (today or date.today()).isoformat()
    times = [t for t in daily["time"] if t < today]
    tmin = daily["temperature_2m_min"][:len(times)]
    clim = I.tmin_climatology(daily, base)
    # شرط أشهر الإزهار معلّق كإنذار (exploratory). يُقاس هنا كعتبة مرشحة: كم مرة كان سيتحقق
    hazard = {**hazard, "levels": [{**b, "any": [{k: v for k, v in c.items() if k != "validation"} for c in b["any"]]} for b in hazard["levels"]]}
    levels, starts = [], []
    for i in range(0, len(times) - HEAT_WINDOW + 1):
        fi = I.frost_indicators({"time": times[i:i + HEAT_WINDOW], "temperature_2m_min": tmin[i:i + HEAT_WINDOW]},
                                hazard["active_months"], clim, I.frost_sensitive_months(hazard, zone))
        if fi is None:
            levels.append(0)
        elif fi:
            levels.append(evaluate(hazard, fi, labels)["level"])
        else:
            continue
        starts.append(times[i])
    return levels, starts


# ------------------------------------------------------------------ الإجهاد الحراري للماشية

def thi_hindcast(daily, hazard, labels, today=None, base=(1991, 2020)):
    """مستوى THI لكل يوم لو كانت العظمى والرطوبة الصغرى في الأيام الستة عشر التالية معروفة
    (ERA5-Land بعد إضافة الرطوبة)."""
    if not daily.get("relative_humidity_2m_min"):
        return [], []
    today = (today or date.today()).isoformat()
    n = sum(1 for t in daily["time"] if t < today)
    times, tmax, rh = daily["time"][:n], daily["temperature_2m_max"][:n], daily["relative_humidity_2m_min"][:n]
    clim = I.thi_climatology(daily, base)
    levels, starts = [], []
    for i in range(0, n - HEAT_WINDOW + 1):
        ti = I.thi_indicators({"time": times[i:i + HEAT_WINDOW], "temperature_2m_max": tmax[i:i + HEAT_WINDOW],
                               "relative_humidity_2m_min": rh[i:i + HEAT_WINDOW]}, clim)
        if not ti:
            continue
        levels.append(evaluate(hazard, {k: v for k, v in ti.items() if not k.startswith("_")}, labels)["level"])
        starts.append(times[i])
    return levels, starts


# ------------------------------------------------------------------ الغبار

DUST_WINDOW = 4  # أفق توقع CAMS المستخدم


def dust_hindcast(hist, hazard, labels, today=None):
    """مستوى الغبار لكل يوم لو كان أقصى الأيام الأربعة التالية معروفاً (أرشيف CAMS Global)."""
    if not hist or not hist.get("dust"):
        return [], []
    today = (today or date.today()).isoformat()
    clim = I.dust_climatology(hist)
    if not clim:
        return [], []
    pairs = [(t, v) for t, v in zip(hist["time"], hist["dust"]) if t < today and t >= I.DUST_MODEL_SINCE]
    levels, starts = [], []
    for i in range(0, len(pairs) - DUST_WINDOW + 1):
        w = [v for _, v in pairs[i:i + DUST_WINDOW] if v is not None]
        if not w:
            continue
        levels.append(evaluate(hazard, I.dust_indicators({"dust": w}, clim), labels)["level"])
        starts.append(pairs[i][0])
    return levels, starts


# ------------------------------------------------------------------ الفيضان

flood_thresholds = I.flood_thresholds


def flood_hindcast(river, hazard, labels, base, today=None):
    """مستوى الفيضان لكل يوم لو كانت ذروة الثلاثين يوماً التالية معروفة (إعادة تحليل GloFAS)."""
    today = (today or date.today()).isoformat()
    th = flood_thresholds(river, base)
    if not th:
        return [], []
    times, q = [], []
    for t, v in zip(river["time"], river["river_discharge"]):
        if t < today:
            times.append(t)
            q.append(v)
    levels, starts = [], []
    for i in range(0, len(times) - FLOOD_WINDOW + 1):
        vals = [v for v in q[i:i + FLOOD_WINDOW] if v is not None]
        if not vals:
            continue
        peak = max(vals)
        ind = {"flood_ratio_p95": round(peak / th["p95"], 2), "flood_ratio_p99": round(peak / th["p99"], 2),
               "flood_ratio_rp5": round(peak / th["rp5"], 2) if th["rp5_stable"] else None}
        levels.append(evaluate(hazard, ind, labels)["level"])
        starts.append(times[i])
    return levels, starts


# ------------------------------------------------------------------ تغذية البيانات

def _lag_days(last, today):
    try:
        return (today - date.fromisoformat(last[:10])).days
    except (TypeError, ValueError):
        return None


def data_feeds(data, cache_dir=None, today=None):
    """حداثة كل مصدر: آخر تاريخ متاح والتأخر بالأيام، لكل محافظة مشمولة."""
    cache = Path(cache_dir or ROOT / "data" / "cache")
    today = today or date.today()
    rows = []

    def last_time(name, observed_only=True):
        p = cache / f"{name}.json"
        if not p.exists():
            return None
        d = json.loads(p.read_text("utf-8"))
        ts = d.get("time") or []
        if observed_only:
            ts = [t for t in ts if t <= today.isoformat()]
        return ts[-1] if ts else None

    for r in data["results"]:
        if r.get("skipped"):
            continue
        gid = r["id"]
        for kind, label, observed in (("archive_era5land", "ERA5-Land (رصد، CDS)", True), ("archive_era5", "ERA5 (رصد)", True), ("river", "GloFAS (تصريف)", True),
                                      ("fc16", "توقع 16 يوماً", False), ("dust", "CAMS (غبار)", False),
                                      ("dust_hist", "CAMS (أرشيف الغبار)", True),
                                      ("seas", "SEAS5 (موسمي)", False)):
            last = last_time(f"{kind}_{gid}", observed)
            if last is None and kind in ("river", "archive_era5land", "archive_era5"):
                continue
            rows.append({"gov": r["name"], "source": label, "last": last,
                         "lag_days": _lag_days(last, today) if observed else None,
                         "state": "ok" if last else "missing"})
    for name, label in (("asis_vhi", "FAO ASIS (VHI)"), ("asis_asi", "FAO ASIS (ASI)"), ("wapor_aeti", "FAO WaPOR (AETI)"),
                        ("wapor_npp", "FAO WaPOR (NPP)"), ("wapor_rsm", "FAO WaPOR (RSM)"), ("chirps3", "CHIRPS v3")):
        p = cache / f"{name}_v2.json"  # ASIS على الأراضي الزراعية إن وُجد، كما في خط المعالجة
        p = p if p.exists() else cache / f"{name}.json"
        months = sorted(json.loads(p.read_text("utf-8"))) if p.exists() else []
        if months:
            rows.append({"gov": "كل المحافظات", "source": label, "last": months[-1],
                         "lag_days": _lag_days(months[-1][:7] + "-28", today), "state": "ok"})
    p = cache / "imerg.json"
    store = json.loads(p.read_text("utf-8")) if p.exists() else {}
    for label, key in (("GPM IMERG (Final)", "done_months"), ("GPM IMERG (Late)", "done_days")):
        if store.get(key):
            last = max(store[key])
            rows.append({"gov": "كل المحافظات", "source": label, "last": last,
                         "lag_days": _lag_days(last if len(last) == 10 else last + "-28", today), "state": "ok"})
    for c in data.get("connectors") or []:
        if c.get("enabled"):
            rows.append({"gov": "—", "source": f"موصل {c.get('id')}", "last": c.get("last_success") or c.get("time"),
                         "lag_days": None, "state": c.get("state")})
    # مؤشر واحد لكل مصدر: أسوأ تأخر
    worst = {}
    for x in rows:
        if x["lag_days"] is not None:
            worst[x["source"]] = max(worst.get(x["source"], 0), x["lag_days"])
    return {"rows": rows, "worst_lag_days": worst}


# ------------------------------------------------------------------ التوقع الموسمي

def _cat(pct, lo=80, hi=120):
    if pct is None:
        return None
    return "below" if pct < lo else ("above" if pct > hi else "normal")


def seasonal_archive_update(data, cache_dir=None, store_dir=None):
    """يحفظ التوقع الموسمي الصادر لكل محافظة مرة واحدة لكل شهر إصدار."""
    cache = Path(cache_dir or ROOT / "data" / "cache")
    store = Path(store_dir or ROOT / "data")
    p = store / "seasonal_forecasts.json"
    arch = json.loads(p.read_text("utf-8")) if p.exists() else {}
    for r in data["results"]:
        sp = cache / f"seas_{r['id']}.json"
        if r.get("skipped") or not sp.exists():
            continue
        seas = json.loads(sp.read_text("utf-8"))
        pct, detail = I.seasonal_pct_normal(seas)
        if pct is None or not detail:
            continue
        issue = detail[0]["month"]
        arch.setdefault(r["id"], {}).setdefault(issue, {"pct_normal": pct, "months": [d["month"] for d in detail],
                                                        "saved": data.get("generated")})
    store.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(arch, ensure_ascii=False, indent=1), "utf-8")
    return arch


def seasonal_verify(arch, monthly_by_gov, base):
    """يقارن فئة التوقع (أدنى/ضمن/أعلى من المعتاد) بفئة الهطول المرصود في ERA5."""
    out = []
    for gid, issues in arch.items():
        monthly = monthly_by_gov.get(gid)
        if not monthly:
            continue
        for issue, f in sorted(issues.items()):
            ms = f["months"]
            if not all(monthly.get(m, {}).get("complete") for m in ms):
                continue
            obs = sum(monthly[m]["p"] for m in ms)
            clim_vals = []
            for y in range(base[0], base[1] + 1):
                keys = [f"{y + (int(m[:4]) - int(ms[0][:4]))}-{m[5:7]}" for m in ms]
                if all(k in monthly for k in keys):
                    clim_vals.append(sum(monthly[k]["p"] for k in keys))
            if len(clim_vals) < 20:
                continue
            clim = sorted(clim_vals)[len(clim_vals) // 2]
            obs_pct = round(100 * obs / clim) if clim > 1 else None
            fc_cat, ob_cat = _cat(f["pct_normal"]), _cat(obs_pct)
            out.append({"gov_id": gid, "issue": issue, "fc_pct": f["pct_normal"], "obs_pct": obs_pct,
                        "fc_cat": fc_cat, "obs_cat": ob_cat, "hit": fc_cat == ob_cat})
    n = len(out)
    return {"verified": out, "n": n, "hit_rate": round(100 * sum(x["hit"] for x in out) / n, 1) if n else None,
            "chance_pct": 33.3,
            "pending": sum(len(v) for v in arch.values()) - n}


# ------------------------------------------------------------------ التجميع

def drought_skill(results):
    """كشف المواسم المرجعية بمستوى "إنذار" فأعلى. داخل العينة: العتبات عُويرت على السجل والمواسم نفسها،
    فالأرقام وصف للمعايرة لا تحقق مستقل. القائمة المرجعية وطنية وغير شاملة، فـFAR حدّ أعلى."""
    rows, hits, tot = [], 0, 0
    cont = {}
    for r in results:
        bt = (r.get("hazards") or {}).get("drought", {}).get("backtest")
        if not bt:
            continue
        rows.append({"gov": r["name"], "return_period": bt["return_period"], "ref_hits": bt["ref_hits"],
                     "ref_total": bt["ref_total"], "other_warning_rate": bt.get("other_warning_rate")})
        hits += bt["ref_hits"]
        for part, c in (bt.get("contingency") or {}).items():
            t = cont.setdefault(part, {"tp": 0, "fp": 0, "fn": 0, "tn": 0})
            for k in t:
                t[k] += c[k]
        tot += bt["ref_total"]
    return {"rows": rows, "pod_pct": round(100 * hits / tot, 1) if tot else None, "hits": hits, "total": tot,
            "in_sample": True, "contingency": {k: skill_scores(v) for k, v in cont.items()}}


def independent_check(results, study):
    """مقارنة بقائمة سنوات جفاف من دراسة محطات مستقلة، داخل نافذتها الزمنية فقط.
    by_gov: محافظة × موسم. national: موسم يُعدّ جافاً حين تبلغ نصف المحافظات "إنذار" فأعلى."""
    lo, hi = study["window"]
    seasons = {f"{y - 1}-{str(y)[2:]}": y in study["driest_years"] for y in range(lo, hi + 1)}
    bts = [b["by_year"] for r in results if (b := (r.get("hazards") or {}).get("drought", {}).get("backtest"))]
    if not bts:
        return None
    gov, nat = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}, {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    cell = lambda f, o: ("tp" if o else "fp") if f else ("fn" if o else "tn")  # noqa: E731
    share, n = {}, 0
    for s, dry in seasons.items():
        lv = [b[s] for b in bts if s in b]
        n = max(n, len(lv))
        for x in lv:
            gov[cell(x >= 2, dry)] += 1
        share[s] = round(sum(x >= 2 for x in lv) / len(lv), 2) if lv else None
        if lv:
            nat[cell(share[s] >= 0.5, dry)] += 1
    return {"citation": study["citation"], "url": study["url"], "window": study["window"], "by_gov": skill_scores(gov),
            "national": skill_scores(nat), "share_by_season": share, "governorates_n": n}


def skill_scores(c):
    tp, fp, fn = c["tp"], c["fp"], c["fn"]
    d = lambda a, b: round(a / b, 2) if b else None  # noqa: E731
    return {**c, "pod": d(tp, tp + fn), "far": d(fp, tp + fp), "precision": d(tp, tp + fp), "csi": d(tp, tp + fp + fn)}


def era5_path(cache, gid):
    """نفس اختيار خط المعالجة: ERA5-Land (CDS) إن وُجد مخزناً، وإلا ERA5 من Open-Meteo. لا خلط بينهما."""
    p = Path(cache) / f"archive_era5land_{gid}.json"
    return p if p.exists() else Path(cache) / f"archive_era5_{gid}.json"


def hazard_hindcasts(cfg, govs, cache_dir=None, today=None, only=None, levels=None, _cache={}):
    """فترات العودة للحر (كل المحافظات المشمولة) والفيضان (حيث يتوفر تصريف)."""
    cache = Path(cache_dir or ROOT / "data" / "cache")
    base, labels, H = cfg["base_period"], cfg["indicators"], cfg["hazards"]
    out = {"heat": [], "frost": [], "livestock_heat": [], "dust": [], "flood": []}

    def keep(hz, gid, lv, st):     # المستوى المتحقق لكل يوم بدء، للتحقق من التوقعات الصادرة
        if levels is not None:
            levels.setdefault(hz, {})[gid] = dict(zip(st, lv))
    for g in govs:
        ap = era5_path(cache, g["id"])
        if ap.exists() and "heat" in H and only in (None, "heat"):
            daily = _cache.get(ap) or _cache.setdefault(ap, json.loads(ap.read_text("utf-8")))
            lv, st = heat_hindcast(daily, H["heat"], labels, base, today)
            keep("heat", g["id"], lv, st)
            s = _years_summary(lv, st, _complete_years(st))
            out["heat"].append({"gov_id": g["id"], "gov": g["name"], **{k: s[k] for k in ("years", "return_period", "days_per_year")}})
        if ap.exists() and "frost" in H and H["frost"].get("operational", True) and only in (None, "frost"):
            daily = _cache.get(ap) or _cache.setdefault(ap, json.loads(ap.read_text("utf-8")))
            lv, st = frost_hindcast(daily, H["frost"], labels, base, today, g.get("zone"))
            keep("frost", g["id"], lv, st)
            if lv:
                s = _years_summary(lv, st, _complete_years(st))
                out["frost"].append({"gov_id": g["id"], "gov": g["name"], **{k: s[k] for k in ("years", "return_period", "days_per_year")}})
        if ap.exists() and "livestock_heat" in H and H["livestock_heat"].get("operational", True) and only in (None, "livestock_heat"):
            daily = _cache.get(ap) or _cache.setdefault(ap, json.loads(ap.read_text("utf-8")))
            lv, st = thi_hindcast(daily, H["livestock_heat"], labels, today, base)
            keep("livestock_heat", g["id"], lv, st)
            if lv:
                s = _years_summary(lv, st, _complete_years(st))
                out["livestock_heat"].append({"gov_id": g["id"], "gov": g["name"], **{k: s[k] for k in ("years", "return_period", "days_per_year")}})
        dp = cache / f"dust_hist_{g['id']}.json"
        if dp.exists() and "dust" in H and only in (None, "dust"):
            lv, st = dust_hindcast(json.loads(dp.read_text("utf-8")), H["dust"], labels, today)
            keep("dust", g["id"], lv, st)
            if lv:
                s = _years_summary(lv, st, _complete_years(st))
                out["dust"].append({"gov_id": g["id"], "gov": g["name"], **{k: s[k] for k in ("years", "return_period", "days_per_year")}})
        rp = cache / f"river_{g['id']}.json"
        if rp.exists() and "flood" in H and only in (None, "flood"):
            river = _cache.get(rp) or _cache.setdefault(rp, json.loads(rp.read_text("utf-8")))
            lv, st = flood_hindcast(river, H["flood"], labels, base, today)
            keep("flood", g["id"], lv, st)
            if lv:
                s = _years_summary(lv, st, _complete_years(st))
                out["flood"].append({"gov_id": g["id"], "gov": g["name"], **{k: s[k] for k in ("years", "return_period", "days_per_year")}})
    for hz in out:
        rows = out[hz]
        out[hz] = {"rows": rows, "avg_return_period": {
            # مستوى لم يقع قط: أطول من السجل، فيُحسب بطول السجل + 1 (حد أدنى)، ويُذكر عدده في never
            k: (round(sum(r["return_period"][k] or r["years"] + 1 for r in rows) / len(rows), 1) if rows else None) for k in ("1", "2", "3")},
            "never": {k: sum(r["return_period"][k] is None for r in rows) for k in ("1", "2", "3")}}
    return out


def build(data, cfg, govs, cache_dir=None, store_dir=None, today=None):
    """كل مؤشرات الأداء في قاموس واحد للوحة."""
    active = [g for g in govs if any(r["id"] == g["id"] and not r.get("skipped") for r in data["results"])]
    arch = seasonal_archive_update(data, cache_dir, store_dir)
    monthly = {}
    cache = Path(cache_dir or ROOT / "data" / "cache")
    for g in active:
        ap = era5_path(cache, g["id"])
        if ap.exists():
            monthly[g["id"]] = I.monthly_aggregate(json.loads(ap.read_text("utf-8")))
    observed = {}
    hind = hazard_hindcasts(cfg, active, cache_dir, today, levels=observed)
    return {
        "generated": datetime.now().isoformat(timespec="minutes"),
        "forecast_skill": VF.load(),
        "horizon": VF.load(ROOT / "config" / "horizon_verification.json"),
        "impact": VF.load(ROOT / "config" / "impact_verification.json"),
        "candidates": VF.load(ROOT / "config" / "candidate_evaluation.json"),
        "specific_thresholds": VF.load(ROOT / "config" / "candidates.json"),
        "threshold_register": {"n": len(reg["entries"]), "approved": sum(bool(e["approval"]) for e in reg["entries"])} if (reg := TH.load()) else None,
        "issued": FL.verify(FL.record(data, store_dir), observed),
        "drought": drought_skill(data["results"]),
        "drought_independent": (independent_check(data["results"], st) if (st := (cfg["hazards"].get("drought", {}).get("reference_droughts")
                                                                                      or {}).get("station_study")) else None),
        "hindcast": hind,
        "feeds": data_feeds(data, cache_dir, today),
        "seasonal": seasonal_verify(arch, monthly, cfg["base_period"]),
        "targets": {hz: H.get("calibration", {}).get("targets_return_period_years")
                    for hz, H in cfg["hazards"].items() if H.get("calibration")},
    }
