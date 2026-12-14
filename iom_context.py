#!/usr/bin/env python3
"""يضع أرقام النزوح المناخي السنوية من تقرير IOM (2023) بجانب مستويات الجفاف في المنظومة لوسط العراق وجنوبه (ف-28).

دليل أثر سياقي فقط: سبع سنوات لا تكفي لمعايرة، ولا يدخل شيء منه في الحساب. النتيجة في config/impact_context/iom_vs_drought.json.
  python3 iom_context.py      # يحتاج data/cache كما في validate_drought.py
"""
import json
from datetime import date
from pathlib import Path

import validate_drought as V

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "config/impact_context/iom_climate_displacement_2023.json"
OUT = ROOT / "config/impact_context/iom_vs_drought.json"


def main():
    iom = json.loads(SRC.read_text("utf-8"))
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = [g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"] if g["zone"] in ("central", "south")]
    by = V.seasons(cfg, govs)
    rows = []
    for y, fam in sorted((k, v) for k, v in iom["families_by_year"].items() if not k.startswith("_")):
        s = f"{int(y) - 1}-{y[2:]}"
        lv = [v[s] for v in by.values() if v.get(s) is not None]
        rows.append({"year": y, "season": s, "families": fam, "govs_warning_or_higher": sum(x >= 2 for x in lv), "govs": len(lv)})
    out = {"_note": "النزوح المناخي السنوي (IOM 2023) مقابل عدد محافظات الوسط والجنوب التي بلغ فيها الجفاف \"إنذار\" فأعلى في الموسم المنتهي بتلك السنة. سياق فقط. يولّده iom_context.py.",
           "generated": date.today().isoformat(), "rows": rows}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
