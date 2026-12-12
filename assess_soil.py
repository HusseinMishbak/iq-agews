#!/usr/bin/env python3
"""هل تحسّن رطوبة التربة على الأراضي الزراعية كشف الجفاف؟ مقارنة نقطة المركز بـ5 نقاط زراعية.

العتبات ثابتة كما هي في config/hazards.json، ولا يتغير إلا مصدر sm_pct. يكتب config/soil_assessment.json.
  python3 import_soil.py && python3 assess_soil.py
"""
import contextlib
import io
import json
from datetime import date
from pathlib import Path

from agews import asis, performance as PF, pipeline, soilcrop

ROOT = Path(__file__).resolve().parent


def main():
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = [g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
            if soilcrop.percentiles(soilcrop.load(g["id"]), cfg["base_period"])[0]]
    if not govs:
        raise SystemExit("لا رطوبة زراعية مخزنة: شغّل import_soil.py")
    series, out = asis.monthly_series(), {}
    for name in ("centre", "cropland"):
        with contextlib.redirect_stdout(io.StringIO()):
            res = [pipeline.run_governorate(g, {**cfg, "soil_moisture_source": name}, {}, offline=True, asis_series=series) for g in govs]
        sk = PF.drought_skill(res)
        out[name] = {"reference": sk["contingency"], "stations": PF.independent_check(res, cfg["hazards"]["drought"]["reference_droughts"]["station_study"]),
                     "return_period": {k: round(sum(r["return_period"][k] or 40 for r in sk["rows"]) / len(sk["rows"]), 1) for k in "123"}}
    doc = {"_note": "أثر مصدر رطوبة التربة في كشف الجفاف، بعتبات ثابتة. تُولَّد بـ assess_soil.py.", "generated": date.today().isoformat(),
           "governorates_n": len(govs), **out}
    (ROOT / "config/soil_assessment.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    for n in out:
        s = lambda c: {k: c[k] for k in ("tp", "fn", "fp", "pod", "far", "csi")}  # noqa: E731
        print(n, "reference", s(out[n]["reference"]["all"]), "| stations gov", s(out[n]["stations"]["by_gov"]), "| national", s(out[n]["stations"]["national"]),
              "| RP", out[n]["return_period"])


if __name__ == "__main__":
    main()
