#!/usr/bin/env python3
"""تحقق مستقل زمنياً من معايرة الجفاف: تُختار العتبات من المواسم حتى 2009-10 فقط، وتُختبر على ما بعدها.

الشبكة والأهداف من calibrate.py نفسه. لا يكتب في config/hazards.json: النتيجة تقييم لمنهج المعايرة.
يبقى تداخل لا يمكن إزالته هنا: فترة المناخ المرجعي (1991–2020) تشمل جزءاً من فترة الاختبار.

  python3 validate_drought.py            # المحافظات الثماني عشرة (دقائق طويلة)
  python3 validate_drought.py --pilots
"""
import argparse
import contextlib
import io
import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import calibrate as K
from agews import performance as PF, pipeline

ROOT = Path(__file__).resolve().parent
SPLIT = 2010
OUT = ROOT / "config" / "drought_validation.json"


def seasons(cfg, govs):
    """{gov: {season: أعلى مستوى}} للمواسم المكتملة."""
    out = {}
    for g in govs:
        with contextlib.redirect_stdout(io.StringIO()):
            bt = pipeline.run_governorate(g, cfg, {}, offline=True, asis_series=K.ASIS)["hazards"]["drought"].get("backtest")
        if bt:
            last = max(bt["by_year"])
            out[g["id"]] = {y: lv for y, lv in bt["by_year"].items() if int(y[:4]) >= 1991 and y != last}
    return out


def measure(by_gov, ref, keep):
    c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    rp = {k: [] for k in ("1", "2", "3")}
    for s in by_gov.values():
        s = {y: lv for y, lv in s.items() if keep(int(y[:4]))}
        for y, lv in s.items():
            c[("tp" if y in ref else "fp") if lv >= 2 else ("fn" if y in ref else "tn")] += 1
        for k in rp:
            rp[k].append(len(s) / max(sum(lv >= int(k) for lv in s.values()), 0.5))
    return {**PF.skill_scores(c), "return_period": {k: round(sum(v) / len(v), 1) for k, v in rp.items()}}


def job(args):
    x, cfg, govs, ref = args
    by = seasons(K.apply_combo(cfg, x) if x else cfg, govs)
    return x, measure(by, ref, lambda y: y < SPLIT), measure(by, ref, lambda y: y >= SPLIT), measure(by, ref, lambda y: True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilots", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    ref = cfg["hazards"]["drought"]["reference_droughts"]["seasons"]
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    pilots = [g for g in govs if g["pilot"]]
    grid = [dict(zip(K.GRID, v)) for v in itertools.product(*K.GRID.values())]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(job, [(x, cfg, pilots, ref) for x in grid], chunksize=4))
    mid = {k: sum(t) / 2 for k, t in K.TARGETS.items()}

    def ok(m):
        return all(K.TARGETS[k][0] <= m["return_period"][k] <= K.TARGETS[k][1] for k in K.TARGETS)
    pool = [r for r in res if ok(r[1])] or res
    # الاختيار بالفترة الأولى وحدها: CSI (لا الالتقاط وحده، فهو يكافئ الإفراط في الإطلاق) ثم القرب من الأهداف
    best = max(pool, key=lambda r: ((r[1]["csi"] or 0), -sum(abs(r[1]["return_period"][k] - mid[k]) for k in mid)))
    test_govs = pilots if a.pilots else govs
    chosen, current = job((best[0], cfg, test_govs, ref)), job((None, cfg, test_govs, ref))
    asis_m = sorted(m for s in K.ASIS["asi"].values() for m in s)
    out = {"_note": "اختيار العتبات من المواسم قبل 2010-11 (المحافظات التجريبية)، واختبارها على ما بعدها. تُولَّد بـ validate_drought.py.",
           "generated": date.today().isoformat(), "split": f"{SPLIT}-{SPLIT - 1999:02d}", "governorates_n": len(test_govs),
           "asis_method": K.ASIS["method"], "asi_months": [asis_m[0], asis_m[-1]] if asis_m else None,
           "combos": len(res), "combos_within_targets": sum(ok(r[1]) for r in res),
           "selected_on_training": {"thresholds": best[0], "training": chosen[1], "independent_test": chosen[2], "all": chosen[3]},
           "current_configuration": {"to_split": current[1], "from_split": current[2], "all": current[3]}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
