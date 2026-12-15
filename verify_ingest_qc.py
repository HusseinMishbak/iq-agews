#!/usr/bin/env python3
"""تحقق علمي من مكوّن إدخال البيانات وضبط جودتها (قياس فقط، لا يغيّر شيئاً في المنظومة).

جزآن:
1. كشف الأخطاء: تُحقن أخطاء معروفة النوع (nodata، وحدات خاطئة، قفزات، إشارة معكوسة، زمن مكرر أو غير مرتب)
   في سلاسل ERA5-Land الحقيقية المخزنة للمحافظات الثماني عشرة، ويُقاس كم يكشف agews/qc.py منها،
   وكم يُعلِّم من القيم السليمة خطأً. البذرة ثابتة فالنتيجة قابلة للإعادة.
2. دقة المدخل مقابل مرجع مستقل: الصغرى اليومية لـERA5-Land مقابل محطات NOAA GSOD/GHCNh (2005–2025)،
   وأيام الصقيع (الصغرى ≤ 0 °م) عند الاثنين. العظمى قيست سابقاً في station_check.py (config/station_era5_comparison.json).

المحطات للتحقق فقط، لا مدخل تشغيلي، وليست السجل الرسمي لهيئة الأنواء. المحطة نقطة، وERA5-Land خلية قرب مركز المحافظة.
  python3 verify_ingest_qc.py [--cache DIR]     # يقرأ المخزن فقط، دون شبكة
"""
import argparse
import json
import random
import statistics
from datetime import date
from pathlib import Path

from agews import qc
from agews import stations as ST

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "ingest_qc_verification.json"
YEARS = range(2005, 2026)
SEED = 20261215
N_FAULTS = 200          # لكل نوع خطأ ولكل محافظة
VARS = ("precipitation_sum", "temperature_2m_max", "temperature_2m_min", "et0_fao_evapotranspiration",
        "relative_humidity_2m_min", "soil_moisture_0_to_7cm_mean")
TEMPS = ("temperature_2m_max", "temperature_2m_min")

# كل خطأ: (المتغيرات التي يصيبها، دالة التحويل، وصف)
FAULTS = {
    "nodata_sentinel": (VARS, lambda v, var: -9999.0, "قيمة nodata (-9999) بدل القيمة"),
    "kelvin": (TEMPS, lambda v, var: round(v + 273.15, 2), "حرارة بالكلفن بدل المئوية"),
    "fahrenheit": (TEMPS, lambda v, var: round(v * 1.8 + 32, 1), "حرارة بالفهرنهايت بدل المئوية"),
    "spike_plus15C": (TEMPS, lambda v, var: v + 15, "قفزة +15 °م في يوم واحد"),
    "precip_x10": (("precipitation_sum",), lambda v, var: v * 10, "هطول بأعشار المليمتر (×10)"),
    "precip_x100": (("precipitation_sum",), lambda v, var: v * 100, "هطول ×100 (خطأ وحدة جسيم)"),
    "negative_sign": (("precipitation_sum", "et0_fao_evapotranspiration"), lambda v, var: -abs(v) - 0.1,
                      "قيمة سالبة لمتغير لا يكون سالباً"),
    "fraction_humidity": (("relative_humidity_2m_min",), lambda v, var: v / 100, "رطوبة كسراً (0–1) بدل نسبة مئوية"),
    "percent_soil": (("soil_moisture_0_to_7cm_mean",), lambda v, var: v * 100, "رطوبة تربة نسبةً مئوية بدل m³/m³"),
}


def _flagged(var, value):
    """هل يعلّم qc.clean هذه القيمة؟ (nodata أو خارج المدى)"""
    out, rep = qc.clean({"time": ["t"], var: [value]})
    return out[var][0] is None


def fault_test(series_by_gov, rng):
    res = {}
    for name, (vars_, fn, desc) in FAULTS.items():
        hit = tot = 0
        per_var = {}
        for gid, s in series_by_gov.items():
            for var in vars_:
                vals = [(i, v) for i, v in enumerate(s[var]) if v is not None]
                if name in ("negative_sign", "precip_x10", "precip_x100"):   # خطأ لا يظهر على صفر
                    vals = [(i, v) for i, v in vals if v > 0]
                for i, v in rng.sample(vals, min(N_FAULTS, len(vals))):
                    h = _flagged(var, fn(v, var))
                    hit += h
                    tot += 1
                    pv = per_var.setdefault(var, [0, 0])
                    pv[0] += h
                    pv[1] += 1
        res[name] = {"description": desc, "injected": tot, "detected": hit, "detection_rate": round(hit / tot, 3) if tot else None,
                     "by_variable": {k: round(a / b, 3) for k, (a, b) in per_var.items()}}
    # أخطاء الزمن: سلسلة بطابع مكرر، وسلسلة بيومين متبادلين
    t_hit = t_tot = 0
    for gid, s in series_by_gov.items():
        times = list(s["time"])
        for _ in range(20):
            i = rng.randrange(1, len(times) - 1)
            dup = times[:i] + [times[i - 1]] + times[i + 1:]
            swp = times[:i] + [times[i + 1], times[i]] + times[i + 2:]
            t_hit += bool(qc.check_time(dup)) + bool(qc.check_time(swp))
            t_tot += 2
    res["time_duplicate_or_swap"] = {"description": "طابع زمني مكرر أو يومان متبادلان", "injected": t_tot, "detected": t_hit,
                                     "detection_rate": round(t_hit / t_tot, 3)}
    return res


def false_flags(series_by_gov):
    """قيم حقيقية علّمها ضبط الجودة خطأً (لا خطأ محقون)."""
    n = bad = 0
    examples = []
    for gid, s in series_by_gov.items():
        _, rep = qc.clean({"time": s["time"], **{v: s[v] for v in VARS}})
        for var, r in rep["variables"].items():
            n += r["n"] - (r["missing"] - r["out_of_range"] - r["nodata"])
            bad += r["out_of_range"]
            examples += [{"gov": gid, "var": var, **e} for e in r["examples"]]
        if rep["time_issues"]:
            examples.append({"gov": gid, "time_issues": rep["time_issues"]})
    return {"values_checked": n, "flagged": bad, "false_flag_rate": round(bad / n, 6) if n else None, "examples": examples[:5]}


def tmin_vs_stations(cache, govs, names):
    rows, allp = {}, []
    for g in govs:
        obs = ST.load("gsod", g["id"], YEARS, cache, offline=True)
        for d, v in ST.load("ghcnh", g["id"], YEARS, cache, offline=True).items():   # GHCNh يكمل ما بعد GSOD فقط
            obs.setdefault(d, v)
        p = cache / f"archive_era5land_{g['id']}.json"
        if not obs or not p.exists():
            continue
        era = json.loads(p.read_text("utf-8"))
        e = {t: v for t, v in zip(era["time"], era["temperature_2m_min"]) if v is not None}
        pairs = [(o[1], e[d]) for d, o in obs.items() if o[1] is not None and d in e and d[:4].isdigit() and int(d[:4]) in YEARS]
        if len(pairs) < 365:
            continue
        diff = [x - s for s, x in pairs]
        yrs = len({d[:4] for d in obs if d in e})
        rows[g["id"]] = {"station": names.get(g["id"], {}).get("name", ""), "days": len(pairs), "years": yrs,
                         "tmin_bias": round(statistics.mean(diff), 2), "tmin_mae": round(statistics.mean(map(abs, diff)), 2),
                         "frost_days_station_per_year": round(sum(s <= 0 for s, _ in pairs) / yrs, 1),
                         "frost_days_era5_per_year": round(sum(x <= 0 for _, x in pairs) / yrs, 1),
                         **_cont(pairs)}
        allp += pairs
    if not allp:          # لا ملفات محطات في المخزن: يُتخطى هذا الجزء، ويبقى قياس كشف الأخطاء
        return {"days": 0, "note": "لا ملفات محطات NOAA في المخزن؛ يجلبها verify_horizon.py دون --offline"}, rows
    d = [x - s for s, x in allp]
    pooled = {"days": len(allp), "tmin_bias": round(statistics.mean(d), 2), "tmin_mae": round(statistics.mean(map(abs, d)), 2),
              "rho": round(_pearson([s for s, _ in allp], [x for _, x in allp]), 3), **_cont(allp)}
    return pooled, rows


def _cont(pairs):
    """كشف يوم الصقيع (≤ 0 °م): المحطة مرجع، وERA5-Land متنبئ."""
    a = sum(s <= 0 and x <= 0 for s, x in pairs)
    b = sum(s > 0 and x <= 0 for s, x in pairs)
    c = sum(s <= 0 and x > 0 for s, x in pairs)
    return {"frost_hits": a, "frost_false": b, "frost_misses": c,
            "frost_pod": round(a / (a + c), 3) if a + c else None, "frost_far": round(b / (a + b), 3) if a + b else None}


def _pearson(x, y):
    mx, my = statistics.mean(x), statistics.mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return sxy / (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
    a = ap.parse_args()
    cache = Path(a.cache)
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    names = json.loads((ROOT / "config/stations_noaa.json").read_text("utf-8"))["stations"]
    series = {g["id"]: json.loads((cache / f"archive_era5land_{g['id']}.json").read_text("utf-8")) for g in govs
              if (cache / f"archive_era5land_{g['id']}.json").exists()}
    rng = random.Random(SEED)
    pooled, rows = tmin_vs_stations(cache, govs, names)
    out = {
        "_note": "قياس فقط. أخطاء محقونة في سلاسل ERA5-Land المخزنة لقياس كشف agews/qc.py، وصغرى ERA5-Land مقابل محطات NOAA "
                 "(مرجع مستقل للتحقق فقط). لا يغيّر عتبة ولا خوارزمية. يولّده verify_ingest_qc.py.",
        "generated": date.today().isoformat(), "seed": SEED, "governorates": len(series),
        "qc_ranges": {k: list(v) for k, v in qc.RANGES.items()},
        "fault_detection": fault_test(series, rng),
        "false_flags_on_real_data": false_flags(series),
        "tmin_vs_stations": {"years": [YEARS[0], YEARS[-1]], "source": "NOAA NCEI GSOD وGHCNh", "pooled": pooled, "stations": rows},
        "tmax_vs_stations": "config/station_era5_comparison.json (station_check.py)",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    fd = out["fault_detection"]
    for k, v in fd.items():
        print(f"{k:24s} {v['detected']:6d}/{v['injected']:<6d} {v['detection_rate']}")
    print("false flags", out["false_flags_on_real_data"]["flagged"], "/", out["false_flags_on_real_data"]["values_checked"])
    print("tmin pooled", pooled)


if __name__ == "__main__":
    main()
