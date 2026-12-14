#!/usr/bin/env python3
"""مقارنة ERA5-Land بمحطات NOAA العامة (GSOD) في المحافظات الثماني عشرة: الاكتمال، وخطأ العظمى، وأيام 45 °م فأكثر.

يبيّن كم تقلّل إعادة التحليل الحر الشديد، فتُقرأ تحققات المنظومة المبنية على ERA5-Land بحدودها. المحطات للتحقق فقط،
لا مدخل تشغيلي، وليست السجل الرسمي لهيئة الأنواء. المحطة نقطة، وERA5-Land خلية قرب مركز المحافظة، فلا يتطابقان مكانياً.
  python3 station_check.py      # من المخزن (data/cache)، 2005–2025
"""
import json
import statistics
from datetime import date
from pathlib import Path

from agews import stations as ST

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "station_era5_comparison.json"
YEARS = range(2005, 2026)


def main():
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    names = json.loads((ROOT / "config/stations_noaa.json").read_text("utf-8"))["stations"]
    rows, allp = {}, []
    for g in govs:
        obs = ST.load("gsod", g["id"], YEARS, CACHE, offline=True)
        era = json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8"))
        e = {t: v for t, v in zip(era["time"], era["temperature_2m_max"]) if v is not None}
        pairs = [(o[0], e[d]) for d, o in obs.items() if o[0] is not None and d in e]
        if not pairs:
            continue
        diff = [x - s for s, x in pairs]
        yrs = len({d[:4] for d in obs})
        rows[g["id"]] = {"station": names[g["id"]]["name"], "days": len(pairs), "years": yrs,
                         "completeness_pct": round(100 * len(obs) / (365.25 * len(YEARS)), 1),
                         "tmax_bias": round(statistics.mean(diff), 2), "tmax_mae": round(statistics.mean(map(abs, diff)), 2),
                         "days45_station_per_year": round(sum(s >= 45 for s, _ in pairs) / yrs, 1),
                         "days45_era5_per_year": round(sum(x >= 45 for _, x in pairs) / yrs, 1)}
        allp += pairs
    d = [x - s for s, x in allp]
    out = {"_note": "ERA5-Land مقابل محطات NOAA GSOD (2005–2025)، على الأيام المشتركة. ERA5-Land ناقص المحطة: سالب يعني أن إعادة التحليل أبرد. للتحقق فقط. يولّده station_check.py.",
           "generated": date.today().isoformat(), "years": [YEARS[0], YEARS[-1]], "source": "NOAA NCEI GSOD",
           "pooled": {"days": len(allp), "tmax_bias": round(statistics.mean(d), 2), "tmax_mae": round(statistics.mean(map(abs, d)), 2),
                      "days45_station": sum(s >= 45 for s, _ in allp), "days45_era5": sum(x >= 45 for _, x in allp)},
           "stations": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(out["pooled"])
    for k, v in rows.items():
        print(k, v["completeness_pct"], v["tmax_bias"], v["days45_station_per_year"], v["days45_era5_per_year"])


if __name__ == "__main__":
    main()
