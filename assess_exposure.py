#!/usr/bin/env python3
"""هل ترتفع نسبة الأراضي الزراعية المجهدة (VHI < 0.35) في سنوات الجفاف المنشورة؟ يكتب config/exposure_assessment.json.

المقارنة وطنية: متوسط المحافظات الـ18 في كل سنة، مقابل قائمة 27 محطة (2000–2022). لا بيانات ضرر زراعي.
"""
import json
from datetime import date
from pathlib import Path

from agews import asis

ROOT = Path(__file__).resolve().parent
WINDOWS = {"mar_apr": (3, 4), "feb_may": (2, 3, 4, 5)}


def auc(pos, neg):
    """احتمال أن تكون قيمة سنة جافة أعلى من سنة غير جافة (0.5 = بلا تمييز)."""
    return round(sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg)), 2)


def main():
    ref = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]["drought"]["reference_droughts"]["station_study"]
    share, dry = asis.monthly_series()["vhi_stress"], set(ref["driest_years"])
    out = {"_note": "نسبة الإجهاد النباتي مقابل سنوات الجفاف المنشورة. تُولَّد بـ assess_exposure.py.", "generated": date.today().isoformat(),
           "citation": ref["citation"], "dry_years": sorted(dry), "windows": {}}
    for name, months in WINDOWS.items():
        yr = {}
        for y in range(ref["window"][0], ref["window"][1] + 1):
            v = [s[k] for s in share.values() for k in (f"{y}-{m:02d}" for m in months) if k in s]
            yr[y] = round(sum(v) / len(v), 1)
        top = sorted(yr, key=yr.get, reverse=True)[:len(dry)]
        out["windows"][name] = {"auc": auc([yr[y] for y in dry], [v for y, v in yr.items() if y not in dry]),
                                "top_years": top, "hits": len(dry & set(top)), "of": len(dry), "by_year": yr}
        print(name, {k: v for k, v in out["windows"][name].items() if k != "by_year"})
    (ROOT / "config/exposure_assessment.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
