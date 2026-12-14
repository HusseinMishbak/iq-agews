#!/usr/bin/env python3
"""مراجعة خط الأساس (ف-35): تكرار الجفاف بمستوى إنذار فأعلى ومتوسط الحرارة العظمى لكل عقد. يحتاج data/cache. لا يغيّر أي عتبة."""
import json, sys, statistics
sys.path.insert(0, ".")
import validate_drought as V
cfg = json.loads(open("config/hazards.json").read())
G = json.loads(open("config/governorates.json").read())["governorates"]
by = V.seasons(cfg, G)
dec = {"1991-2000": (1991, 2000), "2001-2010": (2001, 2010), "2011-2020": (2011, 2020), "2021-2026": (2021, 2026)}
out = {}
for k, (a, b) in dec.items():
    lv = [l for s in by.values() for y, l in s.items() if a <= int(y[:4]) + 1 <= b]
    t = []
    for g in G:
        d = json.load(open(f"data/cache/archive_era5land_{g['id']}.json"))
        t += [v for ti, v in zip(d["time"], d["temperature_2m_max"]) if v is not None and a <= int(ti[:4]) <= b]
    out[k] = {"seasons": len(lv), "warning_or_higher_pct": round(100 * sum(x >= 2 for x in lv) / len(lv), 1), "mean_tmax": round(statistics.mean(t), 2)}
from datetime import date
Path = __import__("pathlib").Path
Path("config/baseline_review.json").write_text(json.dumps({"_note": "تكرار الجفاف (إنذار فأعلى) ومتوسط العظمى لكل عقد، للمحافظات الثماني عشرة. مراجعة لخط الأساس 1991-2020 (ف-35)، لا تغيّر عتبة. يولّده baseline_review.py.",
    "generated": date.today().isoformat(), "decades": out}, ensure_ascii=False, indent=1) + "\n", "utf-8")
print(json.dumps(out, ensure_ascii=False))
