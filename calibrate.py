#!/usr/bin/env python3
"""معايرة عتبات الجفاف على السجل التاريخي (من البيانات المخزنة، بلا إنترنت).

المنهج:
- تُجرَّب شبكة من عتبات SPI-3 (مراقبة)، ورطوبة التربة وتصريف النهر (إنذار)، وSPEI-6 (تنبيه)،
  وعدد أشهر الاستمرار المطلوبة لكل مستوى.
- لكل تركيبة: فترة العودة لكل مستوى (متوسط المحافظات التجريبية)، ونسبة التقاط مواسم الجفاف
  المرجعية من تقرير الجرد بمستوى "إنذار" فأعلى.
- تُقبل التركيبة إذا وقعت فترات العودة ضمن الأهداف، ثم تُرتَّب بنسبة الالتقاط ثم بالقرب من وسط الأهداف.

  python3 calibrate.py            # عرض أفضل التركيبات
  python3 calibrate.py --apply    # كتابة الأفضل في config/hazards.json (مع نسخة احتياطية)

تحذير: المواسم المرجعية قليلة ومأخوذة من الأدبيات، والمعايرة هنا على المناخ وليس على الأثر.
المعايرة النهائية تحتاج بيانات الإنتاج والخسائر من وزارة الزراعة.
"""
import argparse
import copy
import itertools
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agews import asis, pipeline  # noqa: E402

ASIS = asis.monthly_series()

TARGETS = {"1": (2.0, 3.5), "2": (3.0, 5.0), "3": (5.0, 10.0)}  # فترة العودة المستهدفة بالسنوات
GRID = {
    "spi3": [-1.0, -1.2],
    "sm_pct": [20, 15, 10],
    "q30_warn": [5, 3],
    "vhi": [0.30, 0.35],
    "asi": [20, 25, 35],
    "p1": [1, 2], "p2": [1, 2], "p3": [1, 2],
}


def set_cond(c, level, ind, value):
    for b in c["hazards"]["drought"]["levels"]:
        if b["level"] == level:
            for cond in b.get("any", []) + b.get("all", []):
                if cond["ind"] == ind:
                    cond["value"] = value


def apply_combo(cfg, x):
    c = copy.deepcopy(cfg)
    set_cond(c, 1, "spi3", x["spi3"])
    set_cond(c, 2, "sm_pct", x["sm_pct"])
    set_cond(c, 2, "q30_pct", x["q30_warn"])
    set_cond(c, 3, "vhi", x["vhi"])
    set_cond(c, 3, "asi", x["asi"])
    c["hazards"]["drought"]["persistence_months"] = {"1": x["p1"], "2": x["p2"], "3": x["p3"]}
    return c


def score(cfg, govs):
    rps = {"1": [], "2": [], "3": []}
    hits = tot = 0
    per_gov = {}
    for g in govs:
        bt = pipeline.run_governorate(g, cfg, {}, offline=True, asis_series=ASIS)["hazards"]["drought"].get("backtest")
        if not bt:
            continue
        for k in rps:
            rps[k].append(bt["return_period"][k] or 99)
        hits += bt["ref_hits"]
        tot += bt["ref_total"]
        per_gov[g["name"]] = bt["return_period"]
    avg = {k: sum(v) / len(v) for k, v in rps.items()}
    in_target = all(TARGETS[k][0] <= avg[k] <= TARGETS[k][1] for k in TARGETS)
    dist = sum(abs(avg[k] - sum(TARGETS[k]) / 2) / (TARGETS[k][1] - TARGETS[k][0]) for k in TARGETS)
    return {"avg": avg, "hit": hits / tot if tot else 0, "hits": f"{hits}/{tot}", "ok": in_target, "dist": dist, "per_gov": per_gov}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    cfg_path = ROOT / "config" / "hazards.json"
    cfg = json.loads(cfg_path.read_text("utf-8"))
    govs = [g for g in json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"] if g["pilot"]]

    import contextlib
    import io
    keys = list(GRID)
    results = []
    for vals in itertools.product(*GRID.values()):
        x = dict(zip(keys, vals))
        with contextlib.redirect_stdout(io.StringIO()):
            s = score(apply_combo(cfg, x), govs)
        results.append((x, s))

    base_x = {"spi3": -1.0, "sm_pct": 20, "q30_warn": 5, "vhi": 0.35, "asi": 25, "p1": 2, "p2": 1, "p3": 1}
    with contextlib.redirect_stdout(io.StringIO()):
        base = score(apply_combo(cfg, base_x), govs)

    ok = [r for r in results if r[1]["ok"]]
    pool = ok or results
    pool.sort(key=lambda r: (-r[1]["hit"], r[1]["dist"]))
    print(f"جُرّبت {len(results)} تركيبة؛ {len(ok)} ضمن الأهداف {TARGETS}\n")
    fmt = lambda s: "/".join(f"{s['avg'][k]:.1f}" for k in ("1", "2", "3"))  # noqa: E731
    print(f"الأساس الحالي: فترات العودة {fmt(base)} | الالتقاط {base['hits']}\n")
    print(f"{'SPI3':>5} {'SM%':>4} {'Q%':>3} {'VHI':>5} {'ASI':>4} {'استمرار':>8} | فترات العودة م/إ/ت | الالتقاط")
    for x, s in pool[: a.top]:
        print(f"{x['spi3']:>5} {x['sm_pct']:>4} {x['q30_warn']:>3} {x['vhi']:>5} {x['asi']:>4} {x['p1']}-{x['p2']}-{x['p3']:>4} | {fmt(s):^18} | {s['hits']}")

    best_x, best = pool[0]
    print("\nالأفضل حسب المحافظة (فترة العودة م/إ/ت):")
    for g, rp in best["per_gov"].items():
        print(f"  {g}: " + "/".join(str(rp[k]) for k in ("1", "2", "3")))

    if a.apply:
        backup = cfg_path.with_name(f"hazards.backup-{datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copy(cfg_path, backup)
        new = apply_combo(cfg, best_x)
        new["hazards"]["drought"]["calibration"] = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "method": "calibrate.py: شبكة عتبات على السجل 1991–الآن للمحافظات التجريبية، أهداف فترات العودة ثم التقاط المواسم المرجعية",
            "targets_return_period_years": TARGETS,
            "result_return_period_avg": {k: round(v, 1) for k, v in best["avg"].items()},
            "reference_hits": best["hits"],
            "caveat": "معايرة مناخية مؤقتة؛ تُعاد على بيانات الإنتاج والخسائر عند توفرها",
        }
        cfg_path.write_text(json.dumps(new, ensure_ascii=False, indent=2), "utf-8")
        print(f"\nكُتبت العتبات في {cfg_path.name}. النسخة السابقة: {backup.name}")


if __name__ == "__main__":
    main()
