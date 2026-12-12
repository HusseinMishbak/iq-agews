#!/usr/bin/env python3
"""مقارنة مواسم الجفاف بغلة القمح والشعير الوطنية، وبغلة المحافظات وسجل الأضرار إن سلّمتهما الوزارة.

  python3 verify_impact.py             # يجلب الغلة ويكتب config/impact_verification.json
  python3 verify_impact.py --offline
"""
import argparse
import contextlib
import csv
import io
import json
from datetime import date
from pathlib import Path

import validate_drought as VD
from agews import impact as IM
from agews import net
from agews import performance as PF

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
URL = "https://ourworldindata.org/grapher/{c}.csv"
OUT = ROOT / "config" / "impact_verification.json"
FIRST = 1992                # أول موسم كامل بعد بداية فترة الأساس


def national(crop, offline, what="yield"):
    slug = f"{crop}-{'yields' if what == 'yield' else 'production'}"
    p = CACHE / f"{slug}.csv"
    if not offline:
        p.write_text(net.with_retry(lambda: net.request(URL.format(c=slug), {"csvType": "full", "useColumnShortNames": "true"})).text(), "utf-8")
    with p.open(encoding="utf-8") as f:
        rows = csv.DictReader(f)
        col = [c for c in rows.fieldnames if c not in ("entity", "code", "year")][0]
        return {int(r["year"]): float(r[col]) for r in rows if r["code"] == "IRQ" and r[col]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    levels = VD.seasons(cfg, govs)
    north = {g["id"] for g in govs if g["zone"] == "north_rainfed"}
    out = {"_note": "ارتباط رتب بين نسبة المحافظات التي بلغ موسمها \"إنذار\" جفاف وانحراف الغلة الوطنية عن اتجاهها. دليل جزئي لا تحقق من الأثر. تُولَّد بـ verify_impact.py.",
           "generated": date.today().isoformat(), "yield_source": "FAO (2025) عبر Our World in Data، CC BY 4.0", "national": {}}
    for crop in ("wheat", "barley"):
        an = {y: v for y, v in IM.anomalies(national(crop, a.offline)).items() if y >= FIRST}
        out["national"][crop] = {"all": IM.compare(IM.drought_share(levels), an), "rainfed_north": IM.compare(IM.drought_share(levels, only=north), an)}
        # أُضيف الإنتاج بعد رؤية نتيجة الغلة: الغلة تُقسم على المساحة المحصودة، والحقل الذي هُجر لا يدخلها. استكشافي
        pr = {y: v for y, v in IM.anomalies(national(crop, a.offline, "production")).items() if y >= FIRST}
        out["national"][crop]["production_exploratory"] = {"all": IM.compare(IM.drought_share(levels), pr), "rainfed_north": IM.compare(IM.drought_share(levels, only=north), pr)}
        out["national"][crop]["series"] = {str(y): [s, an[y]] for y, s in IM.drought_share(levels).items() if y in an}
    ids = {g["id"] for g in govs}
    p = ROOT / "inputs" / "yields.csv"
    if p.exists():
        y, bad = IM.load_yields(p, ids)
        out["governorate_yields"] = {"rejected_lines": bad, "results": {
            f"{g}/{c}": IM.compare(IM.drought_share({g: levels.get(g, {})}), IM.anomalies(s)) for (g, c), s in sorted(y.items())}}
    p = ROOT / "inputs" / "impact_events.csv"
    if p.exists():
        ev, bad = IM.load_events(p, ids, set(cfg["hazards"]))
        daily = {}
        with contextlib.redirect_stdout(io.StringIO()):
            PF.hazard_hindcasts(cfg, govs, levels=daily)
        out["recorded_damage"] = {"rejected_lines": bad, "results": IM.events_warned(ev, daily)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
