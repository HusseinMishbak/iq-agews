#!/usr/bin/env python3
"""دراسة: كيف تتغير الإنذارات التاريخية لو تغيّرت فترة المناخ المرجعي؟ لا تغيّر أي إعداد في المنظومة.

تُعاد الإنذارات بالعتبات الحالية نفسها وبثلاث فترات مرجعية، ثم تُقارن حسب العقد:
الجفاف والحر والصقيع والإجهاد الحراري للماشية. النتيجة في config/baseline_assessment.json.

  python3 assess_baseline.py
"""
import contextlib
import copy
import io
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import calibrate as K
from agews import indicators as I, performance as PF, pipeline

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "baseline_assessment.json"
BASES = [[1991, 2020], [1996, 2025], [2006, 2025]]
PERIODS = [(1991, 2000), (2001, 2010), (2011, 2020), (2021, 2025)]
HINDCASTS = {"heat": PF.heat_hindcast, "frost": PF.frost_hindcast, "livestock_heat": PF.thi_hindcast}


def job(args):
    base, g, cfg = args
    cfg = {**copy.deepcopy(cfg), "base_period": base}
    H, labels = cfg["hazards"], cfg["indicators"]
    daily = json.loads(PF.era5_path(ROOT / "data" / "cache", g["id"]).read_text("utf-8"))
    out = {}
    for hz, fn in HINDCASTS.items():
        if hz == "frost" and not I.tmin_climatology(daily, base):
            out[hz] = {}      # أقل من 20 شتاءً: تسقط قاعدة الشتاء، فيبدو الصقيع أقل بلا سبب مناخي
            continue
        kw = {"zone": g["zone"]} if hz == "frost" else {}
        lv, st = fn(daily, H[hz], labels, base=base, **kw)
        years = {}
        for t, v in zip(st, lv):
            years.setdefault(t[:4], [0, 0, 0, 0])[v] += 1
        out[hz] = years
    with contextlib.redirect_stdout(io.StringIO()):
        bt = pipeline.run_governorate(g, cfg, {}, offline=True, asis_series=K.ASIS)["hazards"]["drought"]["backtest"]
    last = max(bt["by_year"])
    out["drought"] = {y: v for y, v in bt["by_year"].items() if int(y[:4]) >= 1991 and y != last}
    return tuple(base), g["id"], out


def share(years, level, a, b):
    """نسبة الأيام (كل المحافظات) التي بلغت المستوى بين سنتين."""
    rows = [c for gov in years for y, c in gov.items() if a <= int(y) <= b]
    n = sum(map(sum, rows))
    return round(100 * sum(sum(c[level:]) for c in rows) / n, 2) if n else None


def summarize(govs, ref):
    out = {}
    for hz in HINDCASTS:
        out[hz] = {str(k): {f"{a}-{b}": share([g[hz] for g in govs], k, a, b) for a, b in PERIODS} for k in (1, 2, 3)}
    dr = [(y, v) for g in govs for y, v in g["drought"].items()]
    out["drought"] = {str(k): {f"{a}-{b}": round(100 * sum(v >= k for y, v in dr if a <= int(y[:4]) <= b) / max(1, sum(a <= int(y[:4]) <= b for y, _ in dr)), 1)
                               for a, b in PERIODS} for k in (1, 2, 3)}
    c = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for y, v in dr:
        c[("tp" if y in ref else "fp") if v >= 2 else ("fn" if y in ref else "tn")] += 1
    out["drought_skill"] = {**c, **PF.skill_scores(c)}
    return out


def main():
    cfg = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]
    res = {tuple(b): [] for b in BASES}
    with ProcessPoolExecutor() as ex:
        for b, _, r in ex.map(job, [(b, g, cfg) for b in BASES for g in govs]):
            res[b].append(r)
    ref = set(cfg["hazards"]["drought"]["reference_droughts"]["seasons"])
    out = {"_note": "العتبات الحالية نفسها بفترات مرجعية مختلفة. الحر والصقيع والماشية: % من الأيام. الجفاف: % من المواسم. دراسة فقط، لا تستخدمها المنظومة.",
           "n_governorates": len(govs), "bases": {f"{b[0]}-{b[1]}": summarize(r, ref) for b, r in res.items()}}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for b, r in out["bases"].items():
        print(b, r["drought_skill"])
        for hz in ("drought", *HINDCASTS):
            for k in "123":
                print("  ", hz, k, r[hz][k])


if __name__ == "__main__":
    main()
