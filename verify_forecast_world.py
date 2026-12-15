#!/usr/bin/env python3
"""في أي «عالم» تعيش توقعات الحرارة التي تشغّل المنظومة: عالم المحطة أم عالم ERA5-Land؟ (قياس فقط، تكملة IS-008)

المنظومة تقارن توقع الحر الخام بمئينات ERA5-Land (1991–2020)، وتطرح انحياز التوقع عن ERA5-Land قبل قياس ندرة البرد.
فإن كان التوقع أقرب إلى المحطة منه إلى ERA5-Land في محافظة ما، صار حكم الحر هناك مزيجاً من عالمين.

الطريقة: توقعات Open-Meteo كما صدرت (previous-runs، best_match، الأفق 1 و3 و5 و7 أيام، 2024–2026، data/cache/fcprev_*.json)
تُقارن على الأيام المشتركة مع محطات NOAA ومع ERA5-Land:
- انحياز العظمى والصغرى ومتوسط الخطأ المطلق مقابل كل مرجع.
- نسبة الأيام فوق المئين 95 الشهري لـERA5-Land (مناخ المحرك 1991–2020) في التوقع، وفي المحطة، وفي ERA5-Land نفسه.
- نسبة أيام الصغرى ≤ 0 °م في الثلاثة.
المحطات للتحقق فقط، وليست السجل الرسمي لهيئة الأنواء. لا يغيّر عتبة ولا خوارزمية.
  python3 verify_forecast_world.py [--cache DIR]
"""
import argparse
import json
import statistics
from datetime import date
from pathlib import Path

from agews import indicators as IND
from agews import stations as ST

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "forecast_world_verification.json"
LEADS = ("1", "3", "5", "7")
BASE = (1991, 2020)
MIN_DAYS = 120


def _stats(diff):
    return {"bias": round(statistics.mean(diff), 2), "mae": round(statistics.mean(map(abs, diff)), 2)} if diff else None


def one(gid, cache):
    pa = cache / f"archive_era5land_{gid}.json"
    pf = cache / f"fcprev_{gid}.json"
    if not (pa.exists() and pf.exists()):
        return None
    era = json.loads(pa.read_text("utf-8"))
    clim = IND.tmax_climatology(era, BASE)
    ex, en = dict(zip(era["time"], era["temperature_2m_max"])), dict(zip(era["time"], era["temperature_2m_min"]))
    obs = ST.load("gsod", gid, range(2024, 2027), cache, offline=True)
    for d, v in ST.load("ghcnh", gid, range(2024, 2027), cache, offline=True).items():
        obs.setdefault(d, v)
    fc = json.loads(pf.read_text("utf-8"))
    out = {}
    for lead in LEADS:
        days = [d for d, v in (fc.get(lead) or {}).items() if v and v[0] is not None and v[1] is not None
                and d in obs and ex.get(d) is not None and en.get(d) is not None]
        if len(days) < MIN_DAYS:
            continue
        F = {d: fc[lead][d] for d in days}
        p95 = lambda d: clim[d[5:7]]["p95"]
        n = len(days)
        r = {"days": n,
             "tmax_vs_station": _stats([F[d][0] - obs[d][0] for d in days]),
             "tmax_vs_era5": _stats([F[d][0] - ex[d] for d in days]),
             "tmin_vs_station": _stats([F[d][1] - obs[d][1] for d in days]),
             "tmin_vs_era5": _stats([F[d][1] - en[d] for d in days]),
             "share_above_era5_p95": {"forecast": round(sum(F[d][0] >= p95(d) for d in days) / n, 3),
                                      "station": round(sum(obs[d][0] >= p95(d) for d in days) / n, 3),
                                      "era5": round(sum(ex[d] >= p95(d) for d in days) / n, 3)},
             "share_frost_days": {"forecast": round(sum(F[d][1] <= 0 for d in days) / n, 3),
                                  "station": round(sum(obs[d][1] <= 0 for d in days) / n, 3),
                                  "era5": round(sum(en[d] <= 0 for d in days) / n, 3)}}
        r["tmax_closer_to"] = "station" if r["tmax_vs_station"]["mae"] < r["tmax_vs_era5"]["mae"] else "era5"
        r["tmin_closer_to"] = "station" if r["tmin_vs_station"]["mae"] < r["tmin_vs_era5"]["mae"] else "era5"
        out[lead] = r
    return out or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(ROOT / "data" / "cache"))
    cache = Path(ap.parse_args().cache)
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    rows = {g["id"]: r for g in govs if (r := one(g["id"], cache))}
    l1 = {k: v["1"] for k, v in rows.items() if "1" in v}
    summary = {"governorates": len(rows),
               "lead1_tmax_closer_to_station": sum(v["tmax_closer_to"] == "station" for v in l1.values()),
               "lead1_tmin_closer_to_station": sum(v["tmin_closer_to"] == "station" for v in l1.values()),
               "lead1_governorates": len(l1)}
    out = {"_note": "قياس فقط (IS-008). توقعات Open-Meteo كما صدرت (best_match، previous-runs) مقابل محطات NOAA وERA5-Land على الأيام "
                    "المشتركة 2024–2026. المئين 95 من مناخ المحرك (ERA5-Land 1991–2020). لا يغيّر عتبة ولا خوارزمية. "
                    "يولّده verify_forecast_world.py.",
           "generated": date.today().isoformat(), "leads": list(LEADS), "summary": summary, "governorates": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(summary)
    for gid, r in rows.items():
        x = r.get("1")
        if x:
            print(gid, x["days"], "tmax st/era", x["tmax_vs_station"], x["tmax_vs_era5"], "tmin st/era", x["tmin_vs_station"], x["tmin_vs_era5"],
                  "p95", x["share_above_era5_p95"], "frost", x["share_frost_days"])


if __name__ == "__main__":
    main()
