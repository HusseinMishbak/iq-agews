"""خط المعالجة: سحب ← مؤشرات ← محفزات ← تاريخ واختبار رجعي."""
from datetime import date, datetime

from . import asis as AS
from . import health as HL
from . import indicators as I
from . import sources as S
from .triggers import evaluate


def _safe(fn, *a, offline=False, kind=None, gov_id=None, errors=None):
    if offline:
        return S.cached_only(kind, gov_id)
    try:
        return fn(*a)
    except Exception as e:  # الشبكة قد تفشل: نكمل بآخر نسخة مخزنة
        errors.append(f"{kind}/{gov_id}: {e}")
        return S.cached_only(kind, gov_id)


def hydro_year(key):
    y, m = int(key[:4]), int(key[5:7])
    start = y if m >= 10 else y - 1
    return f"{start}-{str(start + 1)[2:]}"


def persist(seq, pers):
    """المستوى الفعلي k: لكل مستوى j من 1 إلى k، تحقق j خاماً في آخر pers[j] أشهر متتالية.
    بذلك لا يقفز المستوى إلى "تنبيه" ما لم يستمر "إنذار" المدة المطلوبة (المنطق المتسلسل)."""
    def held(j):
        p = pers.get(j, 1)
        return len(seq) >= p and all(x >= j for x in seq[-p:])
    level = 0
    for k in (1, 2, 3):
        if held(k):
            level = k
        else:
            break
    return level


def backtest(by_year, cfg, current_hy, ref):
    # نستبعد الموسم الأول الناقص والموسم الجاري غير المكتمل
    full = {y: l for y, l in by_year.items() if int(y[:4]) >= int(cfg["archive_start"][:4]) and y != current_hy}
    n = len(full) or 1
    freq = {str(k): sum(1 for l in full.values() if l >= k) for k in (1, 2, 3)}
    hits = sum(1 for s in ref if (by_year.get(s) or 0) >= 2)
    others = [l for y, l in full.items() if y not in ref]
    return {
        "years": n,
        "by_year": by_year,
        "freq": freq,
        "return_period": {k: (round(n / c, 1) if c else None) for k, c in freq.items()},
        "reference": [{"season": s, "level": by_year.get(s)} for s in ref],
        "ref_hits": hits,
        "ref_total": len(ref),
        # نسبة المواسم غير المرجعية التي بلغت "إنذار": ليست إنذاراً كاذباً بالضرورة
        # (القائمة المرجعية غير شاملة)، لكنها مؤشر على الإفراط في الإطلاق
        "other_warning_rate": round(sum(1 for l in others if l >= 2) / len(others), 2) if others else None,
    }


def is_operational(hazard_cfg):
    """خطر يدخل التقييم والإنذار. الغياب يعني تشغيلياً حفاظاً على الإعدادات القديمة."""
    return bool(hazard_cfg) and hazard_cfg.get("operational", True) is not False


def operational_hazards(cfg):
    return [k for k, h in cfg["hazards"].items() if is_operational(h)]


def no_data(res):
    conds = [c for e in res["evidence"] for c in e["conditions"]]
    return bool(conds) and all(c["value"] is None for c in conds)


def run_governorate(gov, cfg, manual, offline=False, today=None, health_rows=None, asis_series=None):
    today = today or date.today()
    base = cfg["base_period"]
    labels = cfg["indicators"]
    H = cfg["hazards"]
    errors = []
    out = {"id": gov["id"], "name": gov["name"], "zone": gov["zone"], "pilot": gov["pilot"],
           "lat": gov["lat"], "lon": gov["lon"], "hazards": {}, "errors": errors}

    manual_ind = {ind: rec["value"] for (g, ind), rec in manual.items() if g == gov["id"]}
    out["manual"] = {ind: {**rec, "date": rec["date"].isoformat()} for (g, ind), rec in manual.items() if g == gov["id"]}

    # ---------- الجفاف ----------
    arch = _safe(S.archive_daily, gov, cfg["archive_start"], today, offline=offline, kind="archive_era5", gov_id=gov["id"], errors=errors)
    river = _safe(S.river_daily, gov, cfg["archive_start"], today, offline=offline, kind="river", gov_id=gov["id"], errors=errors) if gov.get("river_point") else None
    seas = _safe(S.seasonal_monthly, gov, offline=offline, kind="seas", gov_id=gov["id"], errors=errors)

    if arch:
        dh = H["drought"]
        monthly = I.monthly_aggregate(arch)
        series = {
            "spi1": I.standardized_index(monthly, "p", 1, base, dh["min_clim_mm"]),
            "spi3": I.standardized_index(monthly, "p", 3, base, dh["min_clim_mm"]),
            "spi6": I.standardized_index(monthly, "p", 6, base, dh["min_clim_mm"]),
            "spei3": I.standardized_index(monthly, "wb", 3, base),
            "spei6": I.standardized_index(monthly, "wb", 6, base),
            "sm_pct": I.monthly_percentile(monthly, "sm", base),
            "q30_pct": I.river_monthly_q30_pct(river, base),
            # أرشيف FAO ASIS (يُستورد بـ import_asis.py)
            "vhi": (asis_series or {}).get("vhi", {}).get(gov["id"], {}),
            "asi": (asis_series or {}).get("asi", {}).get(gov["id"], {}),
        }
        months = sorted(k for k in monthly if monthly[k]["complete"])
        cur = months[-1]
        seas_pct, seas_detail = I.seasonal_pct_normal(seas)

        def ind_at(key, with_forecast):
            d = {name: s.get(key) for name, s in series.items()}
            # الإدخال اليدوي الأحدث (مثل VHI من الوزارة) يتقدم على الأرشيف للشهر الحالي
            d.update({k: v for k, v in manual_ind.items() if k in ("vhi", "reservoir_pct")} if with_forecast else {})
            if with_forecast:
                d["seas3_pct_normal"] = seas_pct
            return d

        obs_rules = {k: v for k, v in dh.items() if k != "forecast_rule"}
        pers = {int(k): int(v) for k, v in dh.get("persistence_months", {}).items()}

        # المستوى الخام لكل شهر (رصد فقط)، ثم المستوى الفعلي بعد شرط الاستمرار
        raw = [evaluate(obs_rules, ind_at(key, False), labels)["level"] for key in months]
        cur_ind = ind_at(cur, True)
        cur_obs = evaluate(obs_rules, cur_ind, labels)  # يشمل الإدخال اليدوي للشهر الحالي
        raw[-1] = cur_obs["level"]
        eff = [persist(raw[: i + 1], pers) for i in range(len(raw))]

        res = evaluate(dh, cur_ind, labels, month=today.month)  # للأدلة والمحفز الاستشرافي
        level = eff[-1]
        fr = dh.get("forecast_rule")
        fc_ev = next((e for e in res["evidence"] if e["level"] == "forecast"), None)
        res["forecast_raised"] = bool(fr and fc_ev and fc_ev["met"] and level < fr["max_level"])
        if res["forecast_raised"]:
            level = fr["max_level"]
        res["raw_level"] = cur_obs["level"]
        res["level"] = level
        res["persistence"] = {str(k): v for k, v in pers.items()}
        res["held_back"] = cur_obs["level"] > eff[-1]  # الشروط متحققة لكن لم تستمر بعد
        res["recovery"] = len(eff) > 1 and eff[-2] >= 2 and level < eff[-2]
        res["data_month"] = cur
        res["indicators"] = cur_ind
        res["seasonal"] = {"pct_normal": seas_pct, "months": seas_detail}

        # تاريخ 36 شهراً + اختبار رجعي على كامل السجل (رصد فقط، بلا توقع)
        hist, by_year = [], {}
        for i, key in enumerate(months):
            if int(key[5:7]) in dh["active_months"]:
                hy = hydro_year(key)
                by_year[hy] = max(by_year.get(hy, 0), eff[i])
            hist.append({"m": key, "level": eff[i], "raw": raw[i], "spi3": series["spi3"].get(key), "spei3": series["spei3"].get(key),
                         "sm_pct": series["sm_pct"].get(key), "vhi": series["vhi"].get(key), "asi": series["asi"].get(key),
                         "p": round(monthly[key]["p"], 1)})
        res["history"] = hist[-36:]
        res["backtest"] = backtest(by_year, cfg, hydro_year(cur), dh.get("reference_droughts", {}).get("seasons", []))
        out["rain_season"] = I.season_rain(monthly, cur, base)
        out["hazards"]["drought"] = res
    else:
        out["hazards"]["drought"] = {"level": None, "no_data": True, "evidence": [], "missing": ["ERA5"]}

    # ---------- الحر ----------
    fc16 = _safe(S.forecast_16d, gov, offline=offline, kind="fc16", gov_id=gov["id"], errors=errors)
    if fc16 and arch:
        hi = I.heat_indicators(fc16, I.tmax_climatology(arch, base))
        r = evaluate(H["heat"], hi, labels)
        r["indicators"] = {k: v for k, v in hi.items() if not k.startswith("_")}
        r["series"] = hi["_series"]
        out["hazards"]["heat"] = r

    # ---------- الغبار ----------
    dust = _safe(S.dust_forecast, gov, offline=offline, kind="dust", gov_id=gov["id"], errors=errors)
    if dust:
        di = I.dust_indicators(dust)
        r = evaluate(H["dust"], di, labels)
        r["indicators"] = di
        r["series"] = I.dust_daily(dust)
        out["hazards"]["dust"] = r

    # ---------- الفيضان ----------
    if river:
        fi = I.flood_indicators(river, base)
        if fi:
            r = evaluate(H["flood"], fi, labels)
            r["indicators"] = {k: v for k, v in fi.items() if not k.startswith("_")}
            r["discharge"] = fi["_q"]
            out["hazards"]["flood"] = r
        q30 = I.river_monthly_q30_pct(river, base)
        out["water"] = {"river": gov.get("river"), "series": I.river_series(river),
                        "thresholds": (fi or {}).get("_q"),
                        "status": I.hydro_status(q30.get(max(q30)) if q30 else None),
                        "status_month": max(q30) if q30 else None}

    # ---------- المخاطر اليدوية ----------
    for hz in ("salinity", "pests", "animal_disease"):
        r = evaluate(H[hz], manual_ind, labels)
        if no_data(r):
            r["level"], r["no_data"] = None, True
        r["indicators"] = {c["ind"]: c["value"] for e in r["evidence"] for c in e["conditions"]}
        out["hazards"][hz] = r

    # ---------- الصحة البشرية: خارج النطاق الزراعي ----------
    # تُقيَّم فقط إذا فُعّلت صراحة (operational=true)؛ الإعداد الحالي يبقيها مؤرشفة بلا إنذارات
    if is_operational(H.get("health")):
        out["hazards"]["health"] = HL.evaluate_gov(gov["id"], health_rows or {}, cfg, today=today)

    # غياب البيانات لا يعني انخفاض الخطر: كل خطر آلي لم يُحسب يُسجَّل صراحة "بلا بيانات"
    for hz, need in (("heat", "توقع 16 يوماً + ERA5"), ("dust", "CAMS"), ("flood", "GloFAS")):
        if hz not in out["hazards"] and is_operational(H.get(hz)) and (hz != "flood" or gov.get("river_point")):
            out["hazards"][hz] = {"level": None, "no_data": True, "evidence": [], "missing": [need]}

    levels = [h["level"] for hz, h in out["hazards"].items()
              if h.get("level") is not None and is_operational(H.get(hz))]
    out["overall"] = max(levels) if levels else None
    out["coverage"] = coverage(out["hazards"], cfg)
    return out


def coverage(hazards, cfg):
    """حالة تغطية المخاطر الآلية: complete / partial / none.
    المخاطر اليدوية (بلاغات الوزارات) تُسرد منفصلة لأن غيابها هو الوضع المعتاد حتى ربط التدفقات المؤسسية."""
    ops = [k for k in operational_hazards(cfg) if k in hazards]
    auto = [k for k in ops if cfg["hazards"][k].get("type") != "manual"]
    evaluated = [k for k in ops if hazards[k].get("level") is not None]
    missing = [k for k in auto if hazards[k].get("level") is None]
    missing_manual = [k for k in ops if k not in auto and hazards[k].get("level") is None]
    ok_auto = [k for k in auto if k not in missing]
    status = "none" if not ok_auto else ("partial" if missing else "complete")
    return {"status": status, "evaluated": evaluated, "missing": missing, "missing_manual": missing_manual}


def run(cfg, govs, manual, offline=False, only_pilots=True, today=None, health_rows=None):
    asis_series = AS.monthly_series()
    results = []
    for g in govs:
        if only_pilots and not g["pilot"]:
            results.append({"id": g["id"], "name": g["name"], "zone": g["zone"], "pilot": False,
                            "lat": g["lat"], "lon": g["lon"], "hazards": {}, "overall": None, "skipped": True, "errors": []})
            continue
        print(f"• {g['name']}")
        results.append(run_governorate(g, cfg, manual, offline=offline, today=today, health_rows=health_rows, asis_series=asis_series))
    return {"generated": datetime.now().isoformat(timespec="minutes"), "results": results}
