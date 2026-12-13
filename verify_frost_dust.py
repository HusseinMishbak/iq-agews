#!/usr/bin/env python3
"""مهارة الصقيع والغبار على مراجع مستقلة. لا يغيّر أي عتبة.

  python3 verify_frost_dust.py            # يجلب رؤية المحطات الناقصة ثم يكتب config/frost_dust_verification.json
  python3 verify_frost_dust.py --offline

الصقيع: توقعات ECMWF كما صدرت (data/cache/horizon_ecmwf.json) مقابل المطارات (GHCNh) ومحطات GSOD.
  تجربة تصحيح انحياز الصغرى إلى المحطة: يُقدَّر حتى SPLIT ويُختبر بعده على المطارات وحدها.
الغبار: أقصى الغبار اليومي في CAMS (أرشيف التحليل، لا توقع صادر) مقابل أيام الغبار في تقارير SYNOP بالمطارات.
  فهو يقيس هل يرى المؤشر الغبار الذي تراه المحطات، لا مهارة التوقع بأفق.
"""
import argparse
import json
from datetime import date
from pathlib import Path

from agews import horizon as H
from agews import indicators as I
from agews import skillref as S
from agews import stations as ST
from agews.triggers import evaluate

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "frost_dust_verification.json"
SPLIT = "2025-06-30"                 # كما في verify_horizon.py
DUST_YEARS = range(2022, date.today().year + 1)


def frost(cfg, govs, offline):
    Z, L = cfg["hazards"], cfg["indicators"]
    fc = {d: g for d, g in sorted(json.loads((CACHE / "horizon_ecmwf.json").read_text("utf-8")).items()) if g}
    gsod = {g["id"]: ST.load("gsod", g["id"], range(2024, 2026), CACHE, offline) for g in govs}
    air = {g["id"]: ST.load("ghcnh", g["id"], range(2024, date.today().year + 1), CACHE, offline) for g in govs}
    air = {g: s for g, s in air.items() if s}
    est = {g: {**gsod.get(g, {}), **air.get(g, {})} for g in set(gsod) | set(air)}
    bias = S.tmin_bias([p for k in H.LEADS for p in H.pairs(fc, est, k, 1)], SPLIT)
    test = {d: g for d, g in fc.items() if d > SPLIT}
    fixed = {d: {g: {k: [v[0], v[1] - bias.get((g, int(H._target(d, int(k))[5:7])), 0.0)] for k, v in leads.items()}
                 for g, leads in gg.items()} for d, gg in test.items()}
    zone = {g["id"]: g["zone"] for g in govs}
    fz = {**Z["frost"], "levels": [{**b, "any": [{k: v for k, v in c.items() if k != "validation"} for c in b["any"]]} for b in Z["frost"]["levels"]]}

    def spring(g, days, v):
        sm = I.frost_sensitive_months(fz, zone[g])
        if any(int(d[5:7]) not in sm for d in days):
            return None
        return evaluate(fz, I.frost_indicators({"time": days, "temperature_2m_min": v}, fz["active_months"], None, sm), L)["level"]

    out = {"split": SPLIT, "reference": "مطارات GHCNh بعد split", "stations": len(air),
           "bias_months": {g: {m: round(bias[g, m], 2) for m in range(1, 13) if (g, m) in bias} for g in sorted(air)}}
    for name, f in (("raw", test), ("corrected", fixed)):
        r = {}
        for w, (a, b) in H.WINDOWS.items():
            rows = [(d, fv <= 0, ov <= 0) for k in range(a, b + 1) for d, g, t, fv, ov in H.pairs(f, air, k, 1)]
            sp = H.window_rows(f, air, (a, b), spring, spring, 1)
            r[w] = {"frost_day": H.skill(rows),
                    "spring_frost": {str(k): H.skill([(d, fl >= k, ol >= k) for d, _, fl, ol in sp]) for k in (1, 2)}}
        out[name] = r
    return out


def dust(cfg, govs, offline):
    rule = S.dust_level_rule(cfg["hazards"]["dust"])
    res = {"rule": [{"level": lv, "percentile": p, "ratio": m} for lv, p, m in rule],
           "reference": {"codes": sorted(S.DUST_CODES), "severe_codes": sorted(S.SEVERE_CODES), "vis_km": S.VIS_KM, "severe_km": S.SEVERE_KM,
                         "min_hours": S.MIN_HOURS}, "by_governorate": {}}
    rows, pos, neg, near = [], [], [], [0, 0]
    for g in govs:
        hp = CACHE / f"dust_hist_{g['id']}.json"
        if not hp.exists():
            continue
        wx = S.load_weather(g["id"], DUST_YEARS, CACHE, offline)
        hist = json.loads(hp.read_text("utf-8"))
        clim = I.dust_climatology(hist)
        if not wx or not clim:
            continue
        lv = S.cams_levels(hist, clim, rule)
        mine = [(d, g["id"], lv[d], *wx[d]) for d in sorted(wx) if d in lv]
        val = {d: v / clim["p90"] for d, v in zip(hist["time"], hist["dust"]) if v is not None}
        for d, _, f, o, _ in mine:
            (pos if o else neg).append(val[d])
            if o:
                near[0] += any(lv.get(H._target(d, k), 0) >= 1 for k in (-1, 0, 1))
                near[1] += 1
        rows += mine
        res["by_governorate"][g["id"]] = {"days": len(mine), "dust_days": sum(r[3] for r in mine), "severe_days": sum(r[4] for r in mine),
                                          "L1_vs_dust": H.skill([(d, f >= 1, o) for d, _, f, o, _ in mine])}
    res["days"], res["dust_days"], res["severe_days"] = len(rows), sum(r[3] for r in rows), sum(r[4] for r in rows)
    res["vs_dust"] = {f"L{k}": H.skill([(d, f >= k, o) for d, _, f, o, _ in rows]) for k in (1, 2, 3)}
    res["auc_ratio_p90"] = S.auc(pos, neg)
    res["L1_within_1_day"] = {"hits": near[0], "events": near[1], "pod": round(near[0] / near[1], 2) if near[1] else None}
    res["matched_frequency"] = S.matched_frequency(pos, neg)
    res["vs_severe"] = {f"L{k}": H.skill([(d, f >= k, s) for d, _, f, _, s in rows]) for k in (1, 2, 3)}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    out = {"_note": "تحقق مستقل للصقيع والغبار. يُولَّد بـ verify_frost_dust.py. لا يغيّر عتبة ولا قاعدة. المحطات عامة من NOAA لا من هيئة الأنواء، ومرجع الغبار تقريبي (الرؤية).",
           "generated": date.today().isoformat(), "frost": frost(cfg, govs, a.offline), "dust": dust(cfg, govs, a.offline)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    fr, du = out["frost"], out["dust"]
    for n in ("raw", "corrected"):
        print("frost", n, {w: (x["frost_day"]["pod"], x["frost_day"]["far"], x["spring_frost"]["1"]["pod"]) for w, x in fr[n].items()})
    print("dust", du["days"], du["dust_days"], du["severe_days"], "AUC", du["auc_ratio_p90"], du["L1_within_1_day"], du["matched_frequency"])
    for ref in ("vs_dust", "vs_severe"):
        print(" ", ref, {k: (x["hits"], x["misses"], x["false_alarms"], x["pod"], x["far"]) for k, x in du[ref].items()})
    for g, x in du["by_governorate"].items():
        print(" ", g, x["days"], x["dust_days"], x["severe_days"], x["L1_vs_dust"]["pod"], x["L1_vs_dust"]["far"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
