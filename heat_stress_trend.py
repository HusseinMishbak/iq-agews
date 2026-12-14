#!/usr/bin/env python3
"""اتجاه الإجهاد الحراري على الماشية والمحاصيل لكل عقد (الفجوة ف-30). تحليل للنقاش، لا يغيّر أي عتبة.

بحدود ثابتة لا تعتمد على خط الأساس: أيام THI بـ 84 فأكثر (حد "الطوارئ" للماشية في دليل Missouri G2099، وهو THI_FLOORS[2]
في المنظومة)، وأيام العظمى بـ 45 °م فأكثر و50 °م فأكثر. المصدر ERA5-Land اليومي المخزن (العظمى والرطوبة الصغرى).
النتيجة متوسط الأيام في السنة للمحافظة الواحدة، لكل عقد ومنطقة.
  python3 heat_stress_trend.py      # يحتاج data/cache
"""
import json
import statistics
from datetime import date
from pathlib import Path

from agews import indicators as I

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "heat_stress_trend.json"
DECADES = {"1991-2000": (1991, 2000), "2001-2010": (2001, 2010), "2011-2020": (2011, 2020), "2021-2026": (2021, 2026)}


def main():
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    per = {}          # (zone, decade) -> list of per-gov-year counts
    for g in govs:
        d = json.loads((ROOT / f"data/cache/archive_era5land_{g['id']}.json").read_text("utf-8"))
        years = {}
        for t, tx, rh in zip(d["time"], d["temperature_2m_max"], d["relative_humidity_2m_min"]):
            if tx is None:
                continue
            y = years.setdefault(int(t[:4]), {"days": 0, "thi84": 0, "t45": 0, "t50": 0})
            y["days"] += 1
            y["t45"] += tx >= 45
            y["t50"] += tx >= 50
            if rh is not None and I.thi(tx, rh) >= I.THI_FLOORS[2]:
                y["thi84"] += 1
        for yr, c in years.items():
            if c["days"] < 360 and yr != 2026:
                continue
            for dec, (a, b) in DECADES.items():
                if a <= yr <= b:
                    for z in (g["zone"], "national"):
                        per.setdefault((z, dec), []).append(c)
    out = {"_note": "متوسط الأيام في السنة للمحافظة: THI >= 84، والعظمى >= 45 و>= 50 °م، لكل عقد. ERA5-Land، و2026 حتى آخر يوم مخزن. للنقاش، لا يغيّر عتبة. يولّده heat_stress_trend.py.",
           "generated": date.today().isoformat(), "thi_floor": I.THI_FLOORS[2], "zones": {}}
    for (z, dec), rows in sorted(per.items()):
        out["zones"].setdefault(z, {})[dec] = {k: round(statistics.mean(r[k] for r in rows), 1) for k in ("thi84", "t45", "t50")} | {"gov_years": len(rows)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for z, v in out["zones"].items():
        print(z, {d: (x["thi84"], x["t45"], x["t50"]) for d, x in v.items()})


if __name__ == "__main__":
    main()
