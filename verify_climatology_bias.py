#!/usr/bin/env python3
"""أثر المناخ المرجعي من ERA5-Land على حكم الصقيع والحر، مقابل مناخ مرجعي من المحطات (قياس فقط، IS-008).

السؤال: المنظومة تقرأ ندرة البرد في الشتاء (فترة عودة GEV) ونِسب الحر (المئينات الشهرية) من ERA5-Land.
هل الأيام النادرة في عالم ERA5-Land هي نفسها الأيام النادرة في عالم المحطة؟

الطريقة، لكل محافظة لها محطة NOAA، على الأيام المشتركة (2005–2025):
- **الصقيع (الشتاء، تشرين الثاني–شباط):** تُلاءَم GEV على أدنى صغرى في كل شتاء مرتين، مرة من المحطة ومرة من ERA5-Land
  للشتاءات نفسها، بالدالة نفسها التي يستعملها المحرك (agews.indicators). لكل يوم تُحسب فترة العودة في كل عالم،
  ويُعطى المستوى بعتبات المحرك (2 و5 و10 سنوات، بشرط الصقيع ≤ 0 °م). ثم يُقارن: المحطة مرجع، وERA5-Land متنبئ.
- **الحر:** يوم «حر بالمستوى 2» إن كان ضمن 5 أيام متتالية فأكثر فوق المئين 95 الشهري لعالمه، وبلغت عظمى المدة 40 °م.
  المئينات من الأيام المشتركة نفسها لكل عالم. ويُحسب أيضاً حكم هجين: بيانات المحطة على مئينات ERA5-Land.

حدود: المحطة نقطة وERA5-Land خلية. الشتاءات المتاحة أقل من 30، فملاءمة GEV أضعف من فترة أساس المحرك (1991–2020).
المحطات للتحقق فقط، وليست السجل الرسمي لهيئة الأنواء. لا يغيّر عتبة ولا خوارزمية.
  python3 verify_climatology_bias.py [--cache DIR]
"""
import argparse
import json
from datetime import date
from pathlib import Path

from agews import indicators as IND
from agews import stations as ST

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "climatology_bias_verification.json"
YEARS = range(2005, 2026)
RP = (2, 5, 10)
MIN_SEASONS = 12


def pairs_for(gid, cache):
    obs = ST.load("gsod", gid, YEARS, cache, offline=True)
    for d, v in ST.load("ghcnh", gid, YEARS, cache, offline=True).items():
        obs.setdefault(d, v)
    p = cache / f"archive_era5land_{gid}.json"
    if not p.exists():
        return {}
    e = json.loads(p.read_text("utf-8"))
    ex = dict(zip(e["time"], e["temperature_2m_max"]))
    en = dict(zip(e["time"], e["temperature_2m_min"]))
    return {d: (o[0], o[1], ex.get(d), en.get(d)) for d, o in obs.items()
            if d in ex and ex[d] is not None and en[d] is not None and int(d[:4]) in YEARS}


def season(d):
    y, m = int(d[:4]), int(d[5:7])
    return (y if m >= 11 else y - 1) if m in IND.WINTER_MONTHS else None


def level_rp(rp):
    return sum(rp >= t for t in RP)


def cont(ref, fc):
    a = sum(r and f for r, f in zip(ref, fc))
    b = sum((not r) and f for r, f in zip(ref, fc))
    c = sum(r and not f for r, f in zip(ref, fc))
    return {"hits": a, "false": b, "misses": c, "pod": round(a / (a + c), 3) if a + c else None,
            "far": round(b / (a + b), 3) if a + b else None}


def frost(pr):
    days = sorted(d for d in pr if season(d) is not None)
    smin, emin, cnt = {}, {}, {}
    for d in days:
        s = season(d)
        cnt[s] = cnt.get(s, 0) + 1
        smin[s] = min(smin.get(s, 99), pr[d][1])
        emin[s] = min(emin.get(s, 99), pr[d][3])
    full = [s for s in smin if cnt[s] >= 90]            # شتاء مرصود بما يكفي (من نحو 120 يوماً)
    if len(full) < MIN_SEASONS:
        return None
    ps, pe = IND.gev_fit([-smin[s] for s in full]), IND.gev_fit([-emin[s] for s in full])
    if ps[1] <= 0 or pe[1] <= 0:
        return None
    cs, ce = {"gev_neg_min": ps}, {"gev_neg_min": pe}
    lv_s, lv_e, lv_h = [], [], []
    for d in days:
        if season(d) not in full:
            continue
        st, er = pr[d][1], pr[d][3]
        lv_s.append(level_rp(IND.cold_return_period(cs, st)) if st <= 0 else 0)
        lv_e.append(level_rp(IND.cold_return_period(ce, er)) if er <= 0 else 0)
        lv_h.append(level_rp(IND.cold_return_period(ce, st)) if st <= 0 else 0)     # يوم المحطة على مناخ ERA5-Land
    n = len(full)
    return {"seasons": n, "days": len(lv_s),
            "level1plus_days_per_winter": {"station_world": round(sum(x >= 1 for x in lv_s) / n, 1),
                                           "era5_world": round(sum(x >= 1 for x in lv_e) / n, 1),
                                           "station_on_era5_climate": round(sum(x >= 1 for x in lv_h) / n, 1)},
            "level1plus": cont([x >= 1 for x in lv_s], [x >= 1 for x in lv_e]),
            "level2plus": cont([x >= 2 for x in lv_s], [x >= 2 for x in lv_e]),
            "rp5_cold_C": {"station": round(-IND.gev_quantile(ps, 5), 1), "era5": round(-IND.gev_quantile(pe, 5), 1)}}


def heat(pr):
    days = sorted(pr)
    byms, byme = {}, {}
    for d in days:
        byms.setdefault(d[5:7], []).append(pr[d][0])
        byme.setdefault(d[5:7], []).append(pr[d][2])
    p95s = {m: IND.quantile(v, 0.95) for m, v in byms.items() if len(v) >= 100}
    p95e = {m: IND.quantile(v, 0.95) for m, v in byme.items() if len(v) >= 100}

    def flags(idx, clim):
        hot = [d[5:7] in clim and pr[d][idx] >= clim[d[5:7]] for d in days]
        out = [False] * len(days)
        i = 0
        while i < len(days):
            if not hot[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(days) and hot[j + 1] and (date.fromisoformat(days[j + 1]) - date.fromisoformat(days[j])).days == 1:
                j += 1
            if j - i + 1 >= 5 and max(pr[days[k]][idx] for k in range(i, j + 1)) >= 40:
                for k in range(i, j + 1):
                    out[k] = True
            i = j + 1
        return out

    fs, fe, fh = flags(0, p95s), flags(2, p95e), flags(0, p95e)
    yrs = len({d[:4] for d in days}) or 1
    return {"days": len(days), "years": yrs,
            "level2_days_per_year": {"station_world": round(sum(fs) / yrs, 1), "era5_world": round(sum(fe) / yrs, 1),
                                     "station_on_era5_percentiles": round(sum(fh) / yrs, 1)},
            "level2": cont(fs, fe), "p95_july_C": {"station": round(p95s["07"], 1) if "07" in p95s else None, "era5": round(p95e["07"], 1) if "07" in p95e else None}}


def pool(rows, key, sub):
    t = {"hits": 0, "false": 0, "misses": 0}
    for r in rows.values():
        if r.get(key):
            for k in t:
                t[k] += r[key][sub][k]
    a, b, c = t["hits"], t["false"], t["misses"]
    return {**t, "pod": round(a / (a + c), 3) if a + c else None, "far": round(b / (a + b), 3) if a + b else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
    cache = Path(ap.parse_args().cache)
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    rows = {}
    for g in govs:
        pr = pairs_for(g["id"], cache)
        if len(pr) < 365 * 5:
            continue
        rows[g["id"]] = {"name": g["name"], "frost": frost(pr), "heat": heat(pr)}
    out = {"_note": "قياس فقط (IS-008). ندرة البرد بـGEV والحر بالمئين 95 تُحسب مرة من المحطة ومرة من ERA5-Land على الأيام المشتركة، "
                    "بدوال المحرك نفسها وعتباته، ويُقارن الحكمان. المحطات NOAA للتحقق فقط. لا يغيّر عتبة ولا خوارزمية. "
                    "يولّده verify_climatology_bias.py.",
           "generated": date.today().isoformat(), "years": [YEARS[0], YEARS[-1]], "rp_thresholds": list(RP),
           "pooled": {"frost_level1plus": pool(rows, "frost", "level1plus"), "frost_level2plus": pool(rows, "frost", "level2plus"),
                      "heat_level2": pool(rows, "heat", "level2")},
           "governorates": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out["pooled"], ensure_ascii=False))
    for gid, r in rows.items():
        f, h = r["frost"], r["heat"]
        print(gid, (f["seasons"], f["level1plus_days_per_winter"], f["level1plus"]["pod"], f["level1plus"]["far"], f["rp5_cold_C"]) if f else None,
              (h["level2_days_per_year"], h["level2"]["pod"], h["level2"]["far"]))


if __name__ == "__main__":
    main()
