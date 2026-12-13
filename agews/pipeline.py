"""خط المعالجة: سحب ← مؤشرات ← محفزات ← تاريخ واختبار رجعي."""
from datetime import date, datetime, timedelta

from . import asis as AS
from . import chirps as CH
from . import imerg as IM
from . import wapor as WP
from . import verification as VF
from . import cache as C
from . import cds as CDS
from . import firms as FI
from . import exposure as EX
from . import health as HL
from . import indicators as I
from . import soilcrop as SC
from . import sources as S
from .triggers import evaluate


def _safe(fn, *a, offline=False, kind=None, gov_id=None, errors=None, today=None, status=None, drop_expired=True):
    """جلب حي أو آخر نسخة مخزنة، مع تسجيل مصدر البيانات وصلاحيتها في status[kind].
    الملف المنتهي الصلاحية (توقع قديم) لا يُعاد إن كان drop_expired."""
    mode = "offline" if offline else "live"
    if offline:
        data = S.cached_only(kind, gov_id)
    else:
        try:
            data = fn(*a)
        except Exception as e:  # الشبكة قد تفشل: نكمل بآخر نسخة مخزنة
            errors.append(f"{kind}/{gov_id}: {e}")
            data = S.cached_only(kind, gov_id)
            mode = "cache_fallback"
    f = C.freshness(f"{kind}_{gov_id}", today=today)
    f["mode"] = mode
    if status is not None:
        status[kind] = f
    if data is not None and drop_expired and f["status"] == "expired":
        return None
    return data


def _missing(need, st):
    """سجل "بلا بيانات" مع السبب الفعلي (ملف غير موجود، أو توقع منتهي الصلاحية)."""
    reasons = [r for f in st for r in (f or {}).get("reasons", [])] if st else []
    return {"level": None, "no_data": True, "evidence": [], "missing": [need], "reasons": reasons}


def archive_series(gov, cfg, today, offline, kw):
    """السلسلة التاريخية من مصدر واحد للمحافظة كلها: ERA5-Land (CDS) أو ERA5 (Open-Meteo).

    auto: CDS إن وُجد ملف مخزن أو مفتاح (والجلب الحي ممكن)، وإلا Open-Meteo.
    إن فشل CDS ولا ملف مخزن له، يُستخدم Open-Meteo بالكامل. لا خلط بين المصدرين."""
    mode = cfg.get("era5_source", "auto")
    start = cfg["archive_start"]
    if mode in ("auto", "cds"):
        has_cache = S.cached_only("archive_era5land", gov["id"]) is not None
        if has_cache or (not offline and CDS.credentials()):
            arch = _safe(S.archive_daily_cds, gov, start, today, kind="archive_era5land", **kw)
            if arch is not None or mode == "cds":
                return arch, "archive_era5land"
    return _safe(S.archive_daily, gov, start, today, kind="archive_era5", **kw), "archive_era5"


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

    def table(seasons):
        c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
        for y, l in seasons.items():
            c[("tp" if y in ref else "fp") if l >= 2 else ("fn" if y in ref else "tn")] += 1
        return c
    return {
        "years": n,
        "by_year": by_year,
        "freq": freq,
        "return_period": {k: (round(n / c, 1) if c else None) for k, c in freq.items()},
        "reference": [{"season": s, "level": by_year.get(s)} for s in ref],
        "ref_hits": hits,
        "ref_total": len(ref),
        "contingency": {"all": table(full), "to_2010": table({y: l for y, l in full.items() if int(y[:4]) < 2010}),
                        "from_2010": table({y: l for y, l in full.items() if int(y[:4]) >= 2010})},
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


# الأسبوع الأول من التوقع هو ما تحققت مهارته (verification.py). بلا أيامه كلها لا يُعلن "عادي"
FULL_DAYS = {"heat": 7, "frost": 7, "livestock_heat": 7, "dust": 3}
FC_FIELDS = {"heat": ("temperature_2m_max",), "frost": ("temperature_2m_min",),
             "livestock_heat": ("temperature_2m_max", "relative_humidity_2m_min")}


def forecast_gaps(hz, fc, today):
    """أيام بلا قيمة ضمن الأيام الأولى اللازمة للحكم. الغبار ساعي: اليوم يحتاج 12 ساعة على الأقل."""
    need = [(today + timedelta(days=i)).isoformat() for i in range(FULL_DAYS[hz])]
    count = {}
    for i, t in enumerate(fc["time"]):
        if all(i < len(fc.get(k) or []) and fc[k][i] is not None for k in FC_FIELDS.get(hz, ("dust",))):
            count[t[:10]] = count.get(t[:10], 0) + 1
    return [d for d in need if count.get(d, 0) < (12 if hz == "dust" else 1)]


def flag_forecast_gaps(hazards, hz, fc, today):
    """نقص الأيام: مستوى 0 يصير "بلا بيانات". المستوى الأعلى يبقى، ويُذكر أنه قد يكون أدنى من الواقع."""
    h = hazards.get(hz)
    if not h or not fc or h.get("out_of_season"):
        return
    gaps = forecast_gaps(hz, fc, today)
    if gaps:
        why = f"توقع ناقص: {len(gaps)} من أول {FULL_DAYS[hz]} أيام بلا قيمة، فلا يُحكم بأن الوضع عادي"
        h["forecast_gaps"] = gaps
        if h.get("level") == 0:
            h.update(level=None, no_data=True, reasons=[why])


def run_governorate(gov, cfg, manual, offline=False, today=None, health_rows=None, asis_series=None, wapor_series=None, chirps_series=None, imerg_series=None):
    today = today or date.today()
    base = cfg["base_period"]
    labels = cfg["indicators"]
    H = cfg["hazards"]
    errors = []
    status = {}  # حالة كل مدخل: mode وfetched_at وlast_data_time وstatus
    out = {"id": gov["id"], "name": gov["name"], "zone": gov["zone"], "pilot": gov["pilot"],
           "lat": gov["lat"], "lon": gov["lon"], "hazards": {}, "errors": errors, "data_status": status}
    kw = {"offline": offline, "gov_id": gov["id"], "errors": errors, "today": today, "status": status}

    manual_ind = {ind: rec["value"] for (g, ind), rec in manual.items() if g == gov["id"]}
    out["manual"] = {ind: {**rec, "date": rec["date"].isoformat()} for (g, ind), rec in manual.items() if g == gov["id"]}

    # ---------- الجفاف ----------
    arch, arch_kind = archive_series(gov, cfg, today, offline, kw)
    out["archive_source"] = arch_kind
    out["asis_method"] = (asis_series or {}).get("method")
    # GloFAS يجمع تاريخاً ومحاكاة وتوقعاً: الجزء التاريخي يبقى صالحاً، والتوقع يُفحص عند تقييم الفيضان
    river = _safe(S.river_daily, gov, cfg["archive_start"], today, kind="river", drop_expired=False, **kw) if gov.get("river_point") else None
    seas = _safe(S.seasonal_monthly, gov, kind="seas", **kw)
    arch_stale = status.get(arch_kind, {}).get("status") == "stale"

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
            "q30_pct": I.river_monthly_q30_pct(river, base, today),
            # أرشيف FAO ASIS (يُستورد بـ import_asis.py)
            "vhi": (asis_series or {}).get("vhi", {}).get(gov["id"], {}),
            "asi": (asis_series or {}).get("asi", {}).get(gov["id"], {}),
        }
        # رطوبة التربة: نقطة المركز أو الأراضي الزراعية (config: soil_moisture_source). مصدر واحد للسلسلة كلها
        crop_pct, crop_share = ({}, {})
        if cfg.get("soil_moisture_source", "centre") != "centre" and arch_kind == "archive_era5land":
            crop_pct, crop_share = SC.percentiles(SC.load(gov["id"]), base)
            # متأخرة عن آخر شهر مكتمل: تعود السلسلة كلها إلى نقطة المركز بدل فقدان دليل الشهر الجاري
            if max((k for k in monthly if monthly[k]["complete"]), default=None) in crop_pct:
                series["sm_pct"] = crop_pct
            else:
                crop_pct, crop_share = {}, {}
        out["soil_moisture_source"] = "cropland" if crop_pct else "centre"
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
        raw = [evaluate(obs_rules, ind_at(key, False), labels, zone=gov["zone"])["level"] for key in months]
        cur_ind = ind_at(cur, True)
        cur_obs = evaluate(obs_rules, cur_ind, labels, zone=gov["zone"])  # يشمل الإدخال اليدوي للشهر الحالي
        raw[-1] = cur_obs["level"]
        eff = [persist(raw[: i + 1], pers) for i in range(len(raw))]

        res = evaluate(dh, cur_ind, labels, month=today.month, zone=gov["zone"])  # للأدلة والمحفز الاستشرافي
        level = eff[-1]
        fr = dh.get("forecast_rule")
        fc_ev = next((e for e in res["evidence"] if e["level"] == "forecast"), None)
        res["forecast_raised"] = bool(fr and fc_ev and fc_ev["met"] and level < fr["max_level"])
        if res["forecast_raised"]:
            level = fr["max_level"]
        if level == 0 and int(cur[5:7]) in dh["active_months"] and cur_ind["spi1"] is None and cur_ind["spi3"] is None:
            level, res["no_data"] = None, True       # تصريف النهر وحده لا يثبت غياب الجفاف
            res["reasons"] = [f"لا مؤشر هطول لشهر {cur} (سجل ناقص أو شهر جاف مناخياً)، فلا يُحكم بأن الوضع عادي"]
        res["raw_level"] = cur_obs["level"]
        res["level"] = level
        res["persistence"] = {str(k): v for k, v in pers.items()}
        res["held_back"] = cur_obs["level"] > eff[-1]  # الشروط متحققة لكن لم تستمر بعد
        res["recovery"] = level is not None and len(eff) > 1 and eff[-2] >= 2 and level < eff[-2]
        res["data_month"] = cur
        res["indicators"] = cur_ind
        # CHIRPS v3 على الأراضي الزراعية: دليل مستقل مكانياً يدخل الثقة، ولا يدخل قواعد المستوى
        cm, spi_ch = (chirps_series or {}).get(gov["id"]), {}
        if cm:
            spi_ch = I.standardized_index(cm, "p", 3, base, dh["min_clim_mm"])
            last = max(spi_ch, default=None)   # قيمته None في الأشهر الجافة مناخياً
            if last:
                res["chirps"] = {"month": last, "spi3": spi_ch[last], "spi3_era5": series["spi3"].get(last), "prelim": cm[last]["prelim"],
                                 "usable": CH.usable(last, cur), "agreement": I.series_agreement(series["spi3"], spi_ch)}
                res["indicators"]["spi3_chirps"] = spi_ch[last] if res["chirps"]["usable"] else None
        # IMERG: للشهر نفسه الذي تُقيَّم عنده الإشارة. يدخل الثقة مع CHIRPS كدليل واحد (alerts.satellite_rain)
        im = IM.context((imerg_series or {}).get(gov["id"]), cur, dh["min_clim_mm"])
        if im:
            res["imerg"] = im
            res["indicators"]["imerg_pct_normal"] = im["pct_normal"]
        # WaPOR على الأراضي الزراعية: سياق فقط. القيمة القديمة تبقى في res["wapor"] موسومة ولا تُعرض كحالة راهنة
        wp = WP.context(wapor_series, gov["id"], today)
        if wp:
            res["wapor"] = wp
            for key, a in wp.items():
                res["indicators"][f"{key}_pct_mean"] = None if a["stale"] else a["pct_of_mean"]
        # نسبة الأراضي الزراعية المجهدة: سياق فقط، من أرشيف VHI نفسه فلا تُعدّ دليلاً إضافياً
        ex = EX.context(asis_series, gov["id"], today, base)
        if ex:
            res["exposure"] = ex
            res["indicators"]["vhi_stress_share"] = None if ex["stale"] else ex["pct"]
        if cur in crop_share:
            res["dry_cropland_share"] = {"month": cur, "pct": crop_share[cur], "points": SC.N_POINTS}
        res["seasonal"] = {"pct_normal": seas_pct, "months": seas_detail}
        res["stale_data"] = arch_stale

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
        # السلسلة كاملة لحزمة الباحثين (agews/research.py). report.build لا يكتبها في data.js
        out["monthly_series"] = {"complete": months, "p_mm": {k: monthly[k]["p"] for k in months}, "wb_mm": {k: monthly[k]["wb"] for k in months},
                                 **series, "drought_level": dict(zip(months, eff)), "drought_level_raw": dict(zip(months, raw)), "p_chirps_mm": {k: v["p"] for k, v in (cm or {}).items()}, "spi3_chirps": spi_ch,
                                 "chirps_prelim": {k: v["prelim"] for k, v in (cm or {}).items()}}
        res["backtest"] = backtest(by_year, cfg, hydro_year(cur), dh.get("reference_droughts", {}).get("seasons", []))
        out["rain_season"] = I.season_rain(monthly, cur, base)
        out["hazards"]["drought"] = res
    else:
        out["hazards"]["drought"] = _missing("ERA5", [status.get(k) for k in ("archive_era5land", "archive_era5") if k in status])

    # ---------- الحر ----------
    fc16 = C.future_only(_safe(S.forecast_16d, gov, kind="fc16", **kw), today)
    if fc16 and fc16["time"] and arch:
        hi = I.heat_indicators(fc16, I.tmax_climatology(arch, base))
        r = evaluate(H["heat"], hi, labels)
        r["indicators"] = {k: v for k, v in hi.items() if not k.startswith("_")}
        r["series"] = hi["_series"]
        r["stale_data"] = arch_stale  # المناخ المرجعي من ERA5
        out["hazards"]["heat"] = r

    # ---------- الصقيع (المحاصيل والأشجار) ----------
    if fc16 and fc16["time"] and is_operational(H.get("frost")):
        fi = I.frost_indicators(fc16, H["frost"]["active_months"], I.tmin_climatology(arch, base),
                                I.frost_sensitive_months(H["frost"], gov.get("zone")),
                                winter_bias=VF.winter_bias(gov["id"]) if arch_kind == "archive_era5land" else None)
        if fi is None:  # خارج موسم الصقيع: مستوى عادي صريح، لا "بلا بيانات"
            out["hazards"]["frost"] = {"level": 0, "evidence": [], "out_of_season": True, "missing": [],
                                       "reason": "خارج موسم الصقيع"}
        elif fi:
            r = evaluate(H["frost"], fi, labels)
            r["indicators"] = fi
            if r["level"] == 0 and fi.get("tmin_fc_min_spring") is not None:   # شرطه استكشافي: لا إنذار ولا طمأنة
                r.update(level=None, context_only=True, context_reason=H["frost"]["context_reason"])
            r["stale_data"] = arch_stale
            out["hazards"]["frost"] = r

    # ---------- الإجهاد الحراري للماشية (THI) ----------
    if fc16 and fc16["time"] and is_operational(H.get("livestock_heat")):
        ti = I.thi_indicators(fc16, I.thi_climatology(arch, base))
        if ti:
            r = evaluate(H["livestock_heat"], ti, labels)
            r["indicators"] = {k: v for k, v in ti.items() if not k.startswith("_")}
            r["series"] = ti["_series"]
            r["stale_data"] = arch_stale
            out["hazards"]["livestock_heat"] = r

    # ---------- الحرائق الزراعية (NASA FIRMS، رصد) ----------
    # بلا قناع للشعلات الغازية أو بكشوف قديمة: "لا توجد أدلة كافية"، لا "عادي"
    if is_operational(H.get("fire")):
        dets, why = FI.by_governorate(datetime.combine(today, datetime.now().time()))
        thr = FI.climatology().get(gov["id"])
        if dets is not None and not thr:
            dets, why = None, "لم تُعاير عتبات الحرائق لهذه المحافظة"
        if dets is None:
            out["hazards"]["fire"] = {"level": None, "no_data": True, "evidence": [], "missing": ["NASA FIRMS"], "reasons": [why]}
        else:
            fi = FI.indicators(dets.get(gov["id"], []), today, why, thr)
            if fi["fire_ratio_1"] is None:
                r = {"level": None, "no_data": True, "evidence": [], "missing": ["NASA FIRMS"],
                     "reasons": ["لا رصد كافياً من أقمار VIIRS في آخر ثلاثة أيام، فلا يُحكم على الحرائق"]}
            else:
                r = evaluate(H["fire"], fi, labels)
            r["indicators"] = fi
            out["hazards"]["fire"] = r

    # ---------- الغبار ----------
    dust = C.future_only(_safe(S.dust_forecast, gov, kind="dust", **kw), today)
    dust_hist = _safe(S.dust_archive, gov, today, kind="dust_hist", **kw) if is_operational(H.get("dust")) else None
    if dust and dust["time"]:
        di = I.dust_indicators(dust, I.dust_climatology(dust_hist))
        r = evaluate(H["dust"], di, labels)
        r["indicators"] = di
        r["series"] = I.dust_daily(dust)
        out["hazards"]["dust"] = r

    # ---------- الفيضان ----------
    river_fc_ok = river is not None and status.get("river", {}).get("status") != "expired"
    if river:
        fi = I.flood_indicators(river, base, today) if river_fc_ok else None
        if fi:
            r = evaluate(H["flood"], fi, labels)
            r["indicators"] = {k: v for k, v in fi.items() if not k.startswith("_")}
            r["discharge"] = fi["_q"]
            out["hazards"]["flood"] = r
        q30 = I.river_monthly_q30_pct(river, base, today)
        out["water"] = {"river": gov.get("river"), "series": I.river_series(river, today=today),
                        "thresholds": (fi or {}).get("_q"),
                        "status": I.hydro_status(q30.get(max(q30)) if q30 else None),
                        "status_month": max(q30) if q30 else None}

    # ---------- المخاطر اليدوية ----------
    for hz in ("salinity", "pests", "animal_disease"):
        r = evaluate(H[hz], manual_ind, labels)
        if no_data(r):
            r["level"], r["no_data"] = None, True
        r["indicators"] = {c["ind"]: c["value"] for e in r["evidence"] for c in e["conditions"]}
        reports = [out["manual"][i] for i in r["indicators"] if i in out["manual"]]
        st = {x.get("report_status") for x in reports} if hz != "salinity" else set()
        if st:
            r["report_status"] = next(iter(st)) if len(st) == 1 else None
            if st == {"suspected"} and (r["level"] or 0) > 1:  # اشتباه غير مؤكد: مراقبة كحد أقصى
                r["level"], r["capped_by_status"] = 1, True
        if any(x.get("pending") for x in reports):           # لم يعتمده شخص ثانٍ: مراقبة داخلية كحد أقصى
            r["pending_approval"] = True
            r["level"] = min(r["level"] or 0, 1)
        if reports:  # صلاحية الإنذار من تاريخ البلاغ نفسه، لا من تاريخ التشغيل
            days = cfg.get("manual_validity_days", {})
            r["report_until"] = min((date.fromisoformat(out["manual"][i]["date"]) + timedelta(days=days.get(i, 30))).isoformat()
                                    for i in r["indicators"] if i in out["manual"])
        out["hazards"][hz] = r

    # ---------- الصحة البشرية: خارج النطاق الزراعي ----------
    # تُقيَّم فقط إذا فُعّلت صراحة (operational=true)؛ الإعداد الحالي يبقيها مؤرشفة بلا إنذارات
    if is_operational(H.get("health")):
        out["hazards"]["health"] = HL.evaluate_gov(gov["id"], health_rows or {}, cfg, today=today)

    # غياب البيانات لا يعني انخفاض الخطر: كل خطر آلي لم يُحسب يُسجَّل صراحة "بلا بيانات"
    for hz, need, kinds in (("heat", "توقع 16 يوماً + ERA5", ("fc16", arch_kind)), ("dust", "CAMS", ("dust",)),
                            ("frost", "توقع 16 يوماً (الحرارة الصغرى)", ("fc16",)),
                            ("livestock_heat", "توقع 16 يوماً (الحرارة والرطوبة)", ("fc16",)),
                            ("flood", "GloFAS", ("river",))):
        if hz not in out["hazards"] and is_operational(H.get(hz)) and (hz != "flood" or gov.get("river_point")):
            out["hazards"][hz] = _missing(need, [status.get(k) for k in kinds if status.get(k, {}).get("status") != "fresh"])

    # خطر آلي حُسب لكن كل شروطه بلا قيمة (مثل صقيع الشتاء بلا مناخ مرجعي): "بلا بيانات"، لا "عادي"
    for hz, h in out["hazards"].items():
        if h.get("level") == 0 and not h.get("out_of_season") and h.get("evidence") and no_data(h):
            h["level"], h["no_data"] = None, True
    for hz in FULL_DAYS:
        flag_forecast_gaps(out["hazards"], hz, dust if hz == "dust" else fc16, today)
    # خطر سياقي (context_only في الإعداد): قيمه تُعرض، ولا مستوى له ولا مهام ولا CAP، وغيابه ليس "عادي"
    for hz, h in out["hazards"].items():
        if H[hz].get("context_only") and h.get("level") is not None:
            h.update(context_only=True, context_level=h["level"], level=None, context_reason=H[hz].get("context_reason", ""))
    for hz in ("heat", "frost", "livestock_heat", "dust", "flood"):  # آخر يوم يغطيه التوقع: حد صلاحية الإنذار
        kind = {"dust": "dust", "flood": "river"}.get(hz, "fc16")
        if hz in out["hazards"]:
            out["hazards"][hz]["forecast_until"] = (status.get(kind) or {}).get("last_data_time")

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
    context = [k for k in auto if hazards[k].get("context_only") or cfg["hazards"][k].get("context_only")]
    auto = [k for k in auto if k not in context]
    missing = [k for k in auto if hazards[k].get("level") is None]
    missing_manual = [k for k in ops if k not in auto and k not in context and hazards[k].get("level") is None]
    ok_auto = [k for k in auto if k not in missing]
    status = "none" if not ok_auto else ("partial" if missing else "complete")
    # بيانات قديمة: الخطر قُيِّم، لكن على سلسلة متأخرة أكثر من المقبول
    stale = [k for k in evaluated if hazards[k].get("stale_data")]
    return {"status": status, "evaluated": evaluated, "missing": missing, "missing_manual": missing_manual, "stale": stale, "context": context}


def run(cfg, govs, manual, offline=False, only_pilots=True, today=None, health_rows=None):
    asis_series = AS.monthly_series()
    wapor_series = WP.monthly_series()
    chirps_series = CH.monthly_series()
    imerg_series = IM.series()
    results = []
    for g in govs:
        if only_pilots and not g["pilot"]:
            results.append({"id": g["id"], "name": g["name"], "zone": g["zone"], "pilot": False,
                            "lat": g["lat"], "lon": g["lon"], "hazards": {}, "overall": None, "skipped": True, "errors": []})
            continue
        print(f"• {g['name']}")
        results.append(run_governorate(g, cfg, manual, offline=offline, today=today, health_rows=health_rows, asis_series=asis_series,
                                     wapor_series=wapor_series, chirps_series=chirps_series, imerg_series=imerg_series))
    return {"generated": datetime.now().isoformat(timespec="minutes"), "results": results}
