#!/usr/bin/env python3
"""معايرة عتبات الحر والفيضان على السجل المرصود (من البيانات المخزنة، بلا إنترنت).

المنهج: لكل تركيبة عتبات يُعاد "التوقع الكامل" على السجل (agews/performance.py): الحر على ERA5
لكل المحافظات، والفيضان على إعادة تحليل GloFAS حيث يتوفر تصريف. تُحسب فترة العودة لكل مستوى في
كل محافظة، وتُرتَّب التركيبات بنسبة (المحافظة × المستوى) الواقعة ضمن الأهداف، ثم بالقرب من وسطها.

  python3 calibrate_hazards.py heat            # عرض أفضل التركيبات
  python3 calibrate_hazards.py flood --apply   # كتابة الأفضل في config/hazards.json (مع نسخة احتياطية)

تحذير: الأهداف مقترحة وتحتاج موافقة الجهات القطاعية. المعايرة على تكرار الظاهرة، لا على أثرها.
"""
import argparse
import contextlib
import copy
import io
import itertools
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agews import performance as PF  # noqa: E402

# فترة العودة المستهدفة بالسنوات لكل مستوى
TARGETS = {
    "heat": {"1": (1.0, 2.0), "2": (2.0, 4.0), "3": (5.0, 10.0)},
    "flood": {"1": (2.0, 3.5), "2": (3.0, 6.0), "3": (5.0, 10.0)},
}
GRID = {
    "heat": {"run90": [3, 5], "t1": [35, 40], "run95": [3, 4, 5], "t2": [40, 42], "run99": [2, 3, 4], "t3": [44, 46]},
    "flood": {"r1": [1.0, 1.2, 1.4, 1.6], "r2": [1.0, 1.15, 1.3], "r3": [1.0, 1.1, 1.2, 1.4]},
}
CURRENT = {
    "heat": lambda h: {"levels": h["levels"]},
    "flood": lambda h: {"levels": h["levels"]},
}


def heat_levels(x, current=None):
    return [
        {"level": 1, "all": [{"ind": "heat_run_p90", "op": ">=", "value": x["run90"]},
                             {"ind": "tmax_fc_max", "op": ">=", "value": x["t1"]}]},
        {"level": 2, "all": [{"ind": "heat_run_p95", "op": ">=", "value": x["run95"]},
                             {"ind": "tmax_fc_max", "op": ">=", "value": x["t2"]}]},
        {"level": 3, "all": [{"ind": "heat_run_p99", "op": ">=", "value": x["run99"]},
                             {"ind": "tmax_fc_max", "op": ">=", "value": x["t3"]}]},
    ]


def flood_levels(x, current):
    """flood_ratio_rp5 = ذروة التصريف ÷ فيضان 5 سنوات بملاءمة GEV؛ تُنسخ ملاحظة الشرط الحالية."""
    note = next((c.get("note") for b in current if b["level"] == 3 for c in b.get("any", []) if c["ind"] == "flood_ratio_rp5"), None)
    l3 = {"ind": "flood_ratio_rp5", "op": ">=", "value": x["r3"]}
    if note:
        l3["note"] = note
    return [
        {"level": 1, "any": [{"ind": "flood_ratio_p95", "op": ">=", "value": x["r1"]}]},
        {"level": 2, "any": [{"ind": "flood_ratio_p99", "op": ">=", "value": x["r2"]}]},
        {"level": 3, "any": [l3]},
    ]


BUILD = {"heat": heat_levels, "flood": flood_levels}


def score(cfg, hz, govs):
    res = PF.hazard_hindcasts(cfg, govs, only=hz)[hz]
    tg = TARGETS[hz]
    inside = total = 0
    dist = 0.0
    for r in res["rows"]:
        for k, (lo, hi) in tg.items():
            rp = r["return_period"][k] or (r["years"] + 1)   # لم يقع قط: أطول من السجل
            total += 1
            inside += lo <= rp <= hi
            dist += abs(min(rp, 30) - (lo + hi) / 2) / (hi - lo)
    return {"fit": inside / total if total else 0, "dist": dist / (total or 1), "avg": res["avg_return_period"],
            "rows": res["rows"], "inside": f"{inside}/{total}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hazard", choices=sorted(TARGETS))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    hz = a.hazard
    cfg_path = ROOT / "config" / "hazards.json"
    cfg = json.loads(cfg_path.read_text("utf-8"))
    govs = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]

    base = score(cfg, hz, govs)
    keys = list(GRID[hz])
    results = []
    for vals in itertools.product(*GRID[hz].values()):
        x = dict(zip(keys, vals))
        c = copy.deepcopy(cfg)
        c["hazards"][hz]["levels"] = BUILD[hz](x, cfg["hazards"][hz]["levels"])
        with contextlib.redirect_stdout(io.StringIO()):
            results.append((x, score(c, hz, govs)))
    results.sort(key=lambda r: (-r[1]["fit"], r[1]["dist"]))

    fmt = lambda s: "/".join(str(s["avg"][k]) for k in ("1", "2", "3"))  # noqa: E731
    print(f"{hz}: جُرّبت {len(results)} تركيبة؛ الأهداف (سنوات) {TARGETS[hz]}")
    print(f"الأساس الحالي: متوسط فترات العودة {fmt(base)} | ضمن الأهداف {base['inside']}\n")
    print(" | ".join(keys) + " | متوسط فترات العودة م/إ/ت | ضمن الأهداف")
    for x, s in results[: a.top]:
        print(" | ".join(str(x[k]) for k in keys) + f" | {fmt(s)} | {s['inside']}")
    best_x, best = results[0]
    print("\nالأفضل حسب المحافظة (فترة العودة م/إ/ت، '—' لم يقع في السجل):")
    for r in best["rows"]:
        print(f"  {r['gov']}: " + "/".join(str(r['return_period'][k] or '—') for k in ("1", "2", "3")))

    if a.apply:
        if best["fit"] <= base["fit"]:
            print("\nلا تحسن على العتبات الحالية؛ لم يُكتب شيء.")
            return
        backup = cfg_path.with_name(f"hazards.backup-{datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copy(cfg_path, backup)
        new = copy.deepcopy(cfg)
        new["hazards"][hz]["levels"] = BUILD[hz](best_x, cfg["hazards"][hz]["levels"])
        new["hazards"][hz]["calibration"] = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "method": "calibrate_hazards.py: توقع كامل على السجل المرصود وشبكة عتبات، ترتيب بنسبة (المحافظة × المستوى) ضمن الأهداف",
            "targets_return_period_years": TARGETS[hz],
            "result_return_period_avg": best["avg"],
            "inside_targets": best["inside"],
            "previous_inside_targets": base["inside"],
            "caveat": "أهداف مقترحة؛ المعايرة على تكرار الظاهرة لا على أثرها",
        }
        cfg_path.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(f"\nكُتبت العتبات في {cfg_path.name}. النسخة السابقة: {backup.name}")


if __name__ == "__main__":
    main()
