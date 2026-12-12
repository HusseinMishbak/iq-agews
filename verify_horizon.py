#!/usr/bin/env python3
"""مهارة توقع الحرارة لكل يوم أفق 1–14، على محطات NOAA وعلى ERA5-Land، بتوقعات ECMWF كما صدرت.

  python3 verify_horizon.py            # يجلب الناقص ثم يكتب config/horizon_verification.json
  python3 verify_horizon.py --offline
"""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from agews import horizon as H
from agews import indicators as I
from agews import stations as ST
from agews.triggers import evaluate

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "horizon_verification.json"
STATION_BASE = (2005, 2023)     # ينتهي قبل أول توقع، فلا تداخل مع فترة الاختبار
MIN_MONTH_DAYS = 150            # أقل من ذلك لا يكفي للمئين 99 لشهر
SPLIT = "2025-06-30"            # كما في verify_forecasts.py: التصحيح يُقدَّر حتى هذا اليوم ويُختبر بعده


def month_mean(days, var, years):
    by = {}
    for d, v in days.items():
        if years[0] <= int(d[:4]) <= years[1] and v[var] is not None:
            by.setdefault(d[5:7], []).append(v[var])
    return {m: sum(v) / len(v) for m, v in by.items() if len(v) >= MIN_MONTH_DAYS}


def station_clim(days):
    """مئينات المحطة نفسها، أو None إن قصر سجلها في أي شهر."""
    full = month_mean(days, 0, STATION_BASE)
    if len(full) < 12:
        return None
    t = sorted(days)
    return I.tmax_climatology({"time": t, "temperature_2m_max": [days[d][0] for d in t]}, STATION_BASE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    Z, L, base = cfg["hazards"], cfg["indicators"], cfg["base_period"]
    store = CACHE / "horizon_ecmwf.json"
    if not a.offline:
        H.fetch(govs, H.issue_dates(date.today() - timedelta(days=6)), store)
    fc = {d: g for d, g in sorted(json.loads(store.read_text("utf-8")).items()) if g}

    era, clim, obs = {}, {}, {"gsod": {}, "airports": {}, "era5land": {}}
    for g in govs:
        x = json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8"))
        era[g["id"]] = {d: (u, n) for d, u, n in zip(x["time"], x["temperature_2m_max"], x["temperature_2m_min"]) if u is not None and n is not None}
        clim[g["id"]] = I.tmax_climatology(x, base)
        obs["era5land"][g["id"]] = era[g["id"]]
        obs["gsod"][g["id"]] = ST.load("gsod", g["id"], range(2005, 2026), CACHE, a.offline)
        obs["airports"][g["id"]] = ST.load("ghcnh", g["id"], range(2024, date.today().year + 1), CACHE, a.offline)
    own = {g: c for g, s in obs["gsod"].items() if (c := station_clim(s))}
    zone = {g["id"]: g["zone"] for g in govs}

    def heat(c):
        def level(g, days, v):
            if g not in c:
                return None
            ind = I.heat_indicators({"time": days, "temperature_2m_max": v}, c[g])
            return evaluate(Z["heat"], {k: x for k, x in ind.items() if not k.startswith("_")}, L)["level"]
        return level

    # الصقيع في الإزهار معلّق كإنذار؛ يُقاس هنا كعتبة مرشحة، كما في performance.frost_hindcast
    frost = {**Z["frost"], "levels": [{**b, "any": [{k: v for k, v in c.items() if k != "validation"} for c in b["any"]]} for b in Z["frost"]["levels"]]}

    def spring(g, days, v):
        sm = I.frost_sensitive_months(frost, zone[g])
        if any(int(d[5:7]) not in sm for d in days):
            return None
        return evaluate(frost, I.frost_indicators({"time": days, "temperature_2m_min": v}, frost["active_months"], None, sm), L)["level"]

    def levels(rows, ks=(1, 2, 3)):
        return {str(k): H.skill([(d, f >= k, o >= k) for d, _, f, o in rows]) for k in ks}

    out = {"_note": "مهارة توقعات ECMWF IFS كما صدرت (00Z كل 3 أيام)، لكل يوم أفق. تُولَّد بـ verify_horizon.py. المنظومة تستخدم best_match بأفق 16 يوماً، فهذا تقريب لمهارتها. المحطات عامة من NOAA لا من هيئة الأنواء.",
           "generated": date.today().isoformat(), "issues": len(fc), "first_issue": min(fc), "last_issue": max(fc),
           "issues_to_day_14": sum("14" in next(iter(g.values())) for g in fc.values()), "references": {}}
    for ref, o in obs.items():
        o = {g: s for g, s in o.items() if s}
        src = era if ref == "era5land" else obs["gsod"]
        yrs = base if ref == "era5land" else STATION_BASE
        means = [{g: month_mean(src[g], v, yrs) for g in o} for v in (0, 1)]
        last = max(max(s) for s in o.values())
        R = {"stations": len(o), "last_day": last, "leads": {}}
        for k in H.LEADS:
            p95 = [(d, f >= clim[g][t[5:7]]["p95"], x >= clim[g][t[5:7]]["p95"]) for d, g, t, f, x in H.pairs(fc, o, k, 0)]
            fr = [(d, f <= 0, x <= 0) for d, g, t, f, x in H.pairs(fc, o, k, 1)]
            R["leads"][str(k)] = {"tmax": H.lead_errors(fc, o, k, 0, means[0]), "tmin": H.lead_errors(fc, o, k, 1, means[1]),
                                  "tmax_p95": H.skill(p95), "frost": H.skill(fr)}
        R["skill_to_day"] = H.skill_to_day(R["leads"])
        R["heat"] = {w: levels(H.window_rows(fc, o, span, heat(clim), heat(clim))) for w, span in H.WINDOWS.items()}
        R["spring_frost"] = {w: levels(H.window_rows(fc, o, span, spring, spring, 1)) for w, span in H.WINDOWS.items()}
        if ref != "era5land":
            # الحدث بمئينات المحطة نفسها: يفصل فرق المناخ بين النموذج والمحطة عن خطأ التوقع
            R["heat_station_percentiles"] = {"stations": len(set(own) & set(o)), **{w: levels(H.window_rows(fc, o, span, heat({g: clim[g] for g in own}), heat(own)))
                                                                                    for w, span in H.WINDOWS.items()}}
        out["references"][ref] = R

    # تصحيح الانحياز إلى المحطة: يُقدَّر حتى SPLIT ويُختبر بعده، على المطارات وحدها لأن سجلها يمتد بعده
    A = {g: s for g, s in obs["airports"].items() if s}
    adj = {}
    for k in H.LEADS:
        for d, g, t, f, x in H.pairs(fc, A, k, 0):
            if t <= SPLIT:
                adj.setdefault((g, int(t[5:7])), []).append(f - x)
    bias = {}
    for g in A:
        for m in range(1, 13):
            e = [x for j in ((m - 2) % 12 + 1, m, m % 12 + 1) for x in adj.get((g, j), [])]
            bias[g, m] = sum(e) / len(e) if len(e) >= 60 else 0.0
    test = {d: g for d, g in fc.items() if d >= SPLIT}
    fixed = {d: {g: {k: [v[0] - bias[g, int(H._target(d, int(k))[5:7])], v[1]] for k, v in leads.items()} for g, leads in gg.items() if g in A} for d, gg in test.items()}
    out["bias_trial"] = {"split": SPLIT, "stations": len(A), "applied": False,
                         **{n: {"tmax_mae_day3": H.lead_errors(f, A, 3, 0, {g: month_mean(obs["gsod"][g], 0, STATION_BASE) for g in A}),
                                "heat": {w: levels(H.window_rows(f, A, span, heat(clim), heat(clim))) for w, span in H.WINDOWS.items()}}
                            for n, f in (("raw", test), ("corrected", fixed))}}

    T = json.loads((ROOT / "config/verification_protocol.json").read_text("utf-8"))["targets"]
    out["targets"] = {h: H.verdict(t, out["references"]["gsod"][h][t["window"]][str(t["level"])], out["first_issue"]) for h, t in T.items()}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    for ref, R in out["references"].items():
        print(ref, R["stations"], R["last_day"])
        for k, x in R["leads"].items():
            print(" ", k, x["tmax"], x["tmin"] and x["tmin"]["mae"], "p95", x["tmax_p95"]["pod"], x["tmax_p95"]["far"])
        for h in ("heat", "heat_station_percentiles", "spring_frost"):
            print(" ", h, json.dumps(R.get(h)))
    print(json.dumps(out["bias_trial"]), out["targets"])


if __name__ == "__main__":
    main()
