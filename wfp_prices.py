#!/usr/bin/env python3
"""أسعار الغذاء من WFP (HDX) مؤشراً سياقياً للأمن الغذائي (الفجوة ف-90). لا يدخل في حساب المستويات.

الملف: data/external/wfp/wfp_food_prices_irq.csv (مستثنى من Git)، بترخيص CC BY-IGO، ويُذكر المصدر: WFP عبر HDX.
لكل سلعة رئيسية: الوسيط الوطني الشهري (دينار)، وتغيّره عن الشهر نفسه قبل سنة، والوسيط السنوي لكل سنة.
  python3 wfp_prices.py
"""
import csv
import json
import statistics
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "data/external/wfp/wfp_food_prices_irq.csv"
OUT = ROOT / "config/impact_context/wfp_prices.json"
COMMODITIES = ("Wheat flour", "Rice", "Bread (khoboz)", "Sugar", "Oil (vegetable)", "Lentils", "Wage (non-qualified labour)")


def main():
    by = {}
    for r in csv.DictReader(open(SRC, encoding="utf-8")):
        if r["date"].startswith("#") or r["commodity"] not in COMMODITIES or r["currency"] != "IQD":
            continue
        try:
            by.setdefault(r["commodity"], {}).setdefault(r["date"][:7], []).append(float(r["price"]))
        except ValueError:
            continue
    out = {"_note": "أسعار التجزئة من WFP عبر HDX (CC BY-IGO)، الوسيط الوطني عبر الأسواق. سياق للأمن الغذائي، لا يدخل في الحساب. يولّده wfp_prices.py.",
           "source": {"title": "Iraq - Food Prices", "publisher": "WFP via HDX", "licence": "CC BY-IGO",
                      "url": "https://data.humdata.org/dataset/wfp-food-prices-for-iraq"},
           "generated": date.today().isoformat(), "commodities": {}}
    for c, months in by.items():
        med = {m: statistics.median(v) for m, v in sorted(months.items())}
        last = max(med)
        prev = f"{int(last[:4]) - 1}{last[4:]}"
        yearly = {}
        for m, v in med.items():
            yearly.setdefault(m[:4], []).append(v)
        out["commodities"][c] = {"unit": "IQD", "latest_month": last, "latest_median": med[last],
                                 "yoy_pct": round(100 * (med[last] / med[prev] - 1), 1) if prev in med else None,
                                 "markets_latest": len(months[last]),
                                 "annual_median": {y: statistics.median(v) for y, v in sorted(yearly.items())}}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for c, v in out["commodities"].items():
        print(c, v["latest_month"], v["latest_median"], "yoy", v["yoy_pct"], "markets", v["markets_latest"])


if __name__ == "__main__":
    main()
