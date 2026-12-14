#!/usr/bin/env python3
"""مواسم الجفاف مقابل غلة الحنطة والشعير لكل محافظة (تقارير هيأة الإحصاء). قياس فقط، لا يغيّر عتبة.

  python3 verify_yields.py     # يقرأ inputs/yields.csv ويكتب config/yield_verification.json

المدخل: inputs/yields.csv (مستثنى من git). الغلة = الإنتاج ÷ كل المساحة المزروعة، فتدخل فيها المساحة المتضررة.
  عمود اختياري harvested_ha يعطي نسبة المساحة غير المحصودة (المتضررة).
الإنذار: أعلى مستوى في الموسم من محرك الجفاف (validate_drought.seasons)، والموسم 2020-21 يُحصد في 2021.
الانحراف: عن الوسيط المتحرك 11 سنة لكل محافظة، بالمئة.
الارتباط مجمّع على كل المحافظات والسنوات (سبيرمان)، وفاصل الثقة من إعادة معاينة السنوات كاملة.
حدود: لا يدخلها إقليم كردستان، والغلة تتأثر بالري والأسعار والأمن والتسويق.
"""
import csv
import json
import random
import sys
from datetime import date
from pathlib import Path

import validate_drought as VD
from agews import impact as IM

ROOT = Path(__file__).resolve().parent
INP = ROOT / "inputs" / "yields.csv"
OUT = ROOT / "config" / "yield_verification.json"
BOOT = 2000


def median(v):
    s = sorted(v)
    return (s[(len(s) - 1) // 2] + s[len(s) // 2]) / 2


def anomalies(series, min_years=5):
    """{سنة: انحراف % عن الوسيط المتحرك 11 سنة (agews.impact.anomalies)}، إن بلغت السنوات min_years.
    السلسلة 1980–2025 فيها اتجاهات طويلة (العقوبات، توسع الري، 2014–2017)، فالوسيط الثابت يخلطها بالجفاف."""
    if len(series) < min_years or not all(series.values()):
        return {}
    return IM.anomalies(series)


def damaged(path):
    """{(محافظة، محصول): {سنة: نسبة المساحة غير المحصودة}} من العمود الاختياري harvested_ha."""
    out = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                a, h = float(r["area_ha"]), float(r["harvested_ha"])
            except (KeyError, TypeError, ValueError):
                continue
            if a > 0:
                out.setdefault((r["governorate_id"], r["crop"]), {})[int(r["harvest_year"])] = round(1 - h / a, 3)
    return out


def pooled(pairs):
    """pairs: [(سنة، مستوى، قيمة)] → ارتباط الرتب وفاصله من إعادة معاينة السنوات، ومتوسط القيمة لكل مستوى."""
    if len(pairs) < 10:
        return None
    years = sorted({p[0] for p in pairs})
    by = {y: [p for p in pairs if p[0] == y] for y in years}
    rng, boot = random.Random(1), []
    for _ in range(BOOT):
        s = [p for y in rng.choices(years, k=len(years)) for p in by[y]]
        r = IM.spearman([p[1] for p in s], [p[2] for p in s])
        if r is not None:
            boot.append(r)
    boot.sort()
    lv = {}
    for _, L, v in pairs:
        lv.setdefault(str(L), []).append(v)
    return {"n": len(pairs), "years": [years[0], years[-1]], "rho": IM.spearman([p[1] for p in pairs], [p[2] for p in pairs]),
            "ci": [boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot))]] if boot else None,
            "mean_by_level": {k: {"n": len(v), "mean": round(sum(v) / len(v), 3)} for k, v in sorted(lv.items())}}


def main(argv=None):
    if not INP.exists():
        print("لا ملف", INP)
        return 1
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    zone = {g["id"]: g["zone"] for g in govs}
    levels = {g: {int(s[:4]) + 1: lv for s, lv in by.items()} for g, by in VD.seasons(cfg, govs).items()}
    yields, bad = IM.load_yields(INP, set(zone))
    dmg = damaged(INP)
    out = {"_note": "مواسم الجفاف مقابل غلة الحنطة والشعير لكل محافظة (هيأة الإحصاء). قياس فقط، لا يغيّر عتبة. يولّده verify_yields.py.",
           "generated": date.today().isoformat(), "source": "سلسلة الحنطة والشعير لكل محافظة 1980–2023 من ملفات زوّدها المالك (تطابق تقارير الهيأة في السنوات المشتركة)، وتقارير هيأة الإحصاء للسنوات 2023–2025؛ عدا إقليم كردستان",
           "rejected_lines": bad, "crops": {}}
    for crop in ("wheat", "barley"):
        res = {}
        for scope, keep in (("all", lambda g: True), ("north_rainfed", lambda g: zone[g] == "north_rainfed"),
                            ("central", lambda g: zone[g] == "central"), ("south", lambda g: zone[g] == "south")):
            ya, da = [], []
            for (g, c), s in yields.items():
                if c != crop or not keep(g) or g not in levels:
                    continue
                for y, a in anomalies(s).items():
                    if y in levels[g]:
                        ya.append((y, levels[g][y], a))
                for y, d in dmg.get((g, c), {}).items():
                    if y in levels[g]:
                        da.append((y, levels[g][y], d))
            res[scope] = {"yield_anomaly_pct": pooled(ya), "damaged_share": pooled(da)}
        out["crops"][crop] = res
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for crop, r in out["crops"].items():
        for sc, v in r.items():
            ya, da = v["yield_anomaly_pct"], v["damaged_share"]
            print(crop, sc, "غلة:", ya and (ya["n"], ya["rho"], ya["ci"]), "متضرر:", da and (da["rho"], da["ci"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
