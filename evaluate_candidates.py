#!/usr/bin/env python3
"""تقييم القواعد والعتبات المرشحة (المرحلة C) خارج العينة. لا يكتب في config/hazards.json.

  python3 evaluate_candidates.py      # من البيانات المخزنة، دقائق. يكتب config/candidate_evaluation.json

- الجفاف: القواعد العاملة والمرشحة على مواسم حتى 2009-10، ثم على ما بعدها، وحساسية كل عتبة.
- المتوسط الزراعي: القواعد العاملة نفسها بسلاسل من الأرض الزراعية بدل مركز المحافظة.
- المحاصيل والحيوانات: كم يوماً تُتجاوز عتبات الأدبيات، وهل ترتبط بالغلة.
"""
import contextlib
import io
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import calibrate as K
import validate_drought as VD
from agews import candidates as C
from agews import impact as IM
from agews import indicators as I
from agews import performance as PF
from agews import pipeline
from verify_impact import national

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "candidate_evaluation.json"
SPLIT = VD.SPLIT
IRRIGATED = ("central", "south")
NPP_MONTHS = ("11", "12", "01", "02", "03", "04")


def crop_archive(gov, cfg, today, offline, kw):
    """الهطول ورطوبة التربة من نقطة زراعية واحدة (medoid)، وET0 والحرارة من المركز لأنها لم تُجلب للنقطة."""
    a = json.loads((CACHE / f"archive_era5land_{gov['id']}.json").read_text("utf-8"))
    b = json.loads((CACHE / f"era5land_crop_{gov['id']}.json").read_text("utf-8"))
    at = {t: i for i, t in enumerate(b["time"])}
    for k in ("precipitation_sum", "soil_moisture_0_to_7cm_mean"):
        a[k] = [b[k][at[t]] if t in at else None for t in a["time"]]
    return a, "archive_era5land"


def run(args):
    name, cfg, govs, crop = args
    if crop:
        keep, pipeline.archive_series = pipeline.archive_series, crop_archive
    try:
        return name, VD.seasons(cfg, govs)
    finally:
        if crop:
            pipeline.archive_series = keep


def variants(cfg):
    doc = C.load()
    cur = [("current", cfg, False)] + [(n, C.apply(cfg, n, doc), False) for n in doc["drought"]]
    cur.append(("current_soil_cropland", {**cfg, "soil_moisture_source": "cropland"}, False))
    cur.append(("current_all_cropland_point", cfg, True))
    for n in doc["drought"]:
        for ind, values in {"spi3": (-0.8, -1.2), "sm_pct": (15, 25), "q30_pct": (3, 8), "asi": (15, 35), "vhi": (0.3, 0.4)}.items():
            for v in values:
                c = C.apply(cfg, n, doc)
                for b in c["hazards"]["drought"]["levels"]:
                    for x in b["any"]:
                        if x["ind"] == ind and not (ind == "q30_pct" and b["level"] == 1):
                            x["value"] = v
                cur.append((f"{n}|{ind}={v}", c, False))
    return cur


def part(by, keep):
    return {g: {s: lv for s, lv in v.items() if keep(int(s[:4]))} for g, v in by.items()}


def irrigated_npp(new, old, govs):
    """مواسم يضيفها مسار الري وحده في الوسط والجنوب، مقابل إنتاجية WaPOR الأولية للمحافظة نفسها."""
    npp = json.loads((CACHE / "wapor_npp.json").read_text("utf-8"))
    added, rest = [], []
    for g in (x["id"] for x in govs if x["zone"] in IRRIGATED):
        s = {}
        for m, v in npp.items():
            if m[5:] in NPP_MONTHS and v.get(g, {}).get("mean") is not None:
                s.setdefault(pipeline.hydro_year(m + "-01"), []).append(v[g]["mean"])
        s = {k: sum(v) for k, v in s.items() if len(v) == len(NPP_MONTHS)}
        if len(s) < 5:
            continue
        m = sum(s.values()) / len(s)
        for k, v in s.items():
            if k in new.get(g, {}) and k in old.get(g, {}):
                (added if new[g][k] > old[g][k] else rest).append(100 * (v / m - 1))
    mean = lambda v: round(sum(v) / len(v), 1) if v else None  # noqa: E731
    return {"added_seasons": len(added), "added_mean_npp_anomaly_pct": mean(added), "other_seasons": len(rest), "other_mean_npp_anomaly_pct": mean(rest)}


def main():
    doc = C.load()
    WHEAT = {r["stage"]: {"limit": r["tmax_c"], "source": r["source"]} for r in doc["wheat_heat"]["rows"]}
    ANIMALS = [(r["species"], r["thi"], r["source"]) for r in doc["animals"]["rows"]]
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    D = cfg["hazards"]["drought"]
    ref, study = D["reference_droughts"]["seasons"], D["reference_droughts"]["station_study"]
    st = [f"{y - 1}-{str(y)[2:]}" for y in study["driest_years"]]
    with ProcessPoolExecutor() as ex:
        by = dict(ex.map(run, [(n, c, govs, crop) for n, c, crop in variants(cfg)]))
    old = by["current"]
    wheat = {c: {w: {y: v for y, v in IM.anomalies(national(c, True, w)).items() if y >= 1992} for w in ("yield", "production")} for c in ("wheat", "barley")}

    def summary(s):
        r = {"to_split": VD.measure(s, ref, lambda y: y < SPLIT), "from_split": VD.measure(s, ref, lambda y: y >= SPLIT),
             "stations_from_split": VD.measure(s, st, lambda y: SPLIT <= y < study["window"][1])}
        if s is not old:
            for k, rr, keep in (("vs_current_from_split", ref, lambda y: y >= SPLIT), ("vs_current_stations", st, lambda y: SPLIT <= y < study["window"][1])):
                r[k] = C.csi_difference(part(old, keep), part(s, keep), rr)
                r[k]["decision"] = C.decision(r[k])
        return r
    main_names = [n for n in by if "|" not in n]
    out = {"_note": "القواعد المرشحة مقابل العاملة. القائمة المرجعية جفاف مطري وطني غير شاملة، فـFAR حد أعلى، ومسار الري لا تقيسه هذه القائمة. فترة ما بعد 2010 اطُّلع عليها في تقييمات سابقة، فليست عمياء تماماً. تُولَّد بـ evaluate_candidates.py.",
           "generated": date.today().isoformat(), "split": f"{SPLIT}-{SPLIT - 1999:02d}", "governorates_n": len(govs), "applied": False,
           "drought": {n: summary(by[n]) for n in main_names},
           "sensitivity": {n: {k: by_m[k] for k in ("pod", "far", "csi")} for n in by if "|" in n for by_m in [VD.measure(by[n], ref, lambda y: y >= SPLIT)]},
           "production": {n: {c: IM.compare(IM.drought_share(by[n]), wheat[c]["production"]) for c in wheat} for n in main_names},
           "irrigated_path_vs_npp": irrigated_npp(by["two_sources_irrigated"], by["two_sources"], govs)}

    crops, stage_by_year, animals = {}, {k: {} for k in WHEAT}, {}
    last = date.today().year - 1
    for g in govs:
        x = json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8"))
        sens = cfg["hazards"]["frost"]["sensitive_months_by_zone"][g["zone"]]
        months = {"anthesis": sens, "grain_fill": [max(sens) + 1]}
        for k, w in WHEAT.items():
            d = C.stage_days(x, months[k], w["limit"])
            crops.setdefault(k, {}).setdefault(g["zone"], []).append(d)
            for y, v in d.items():
                stage_by_year[k].setdefault(y, []).append(v)
        thi = {"time": x["time"], "thi": [None if t is None or h is None else I.thi(t, h) for t, h in zip(x["temperature_2m_max"], x["relative_humidity_2m_min"])]}
        for sp, lim, _ in ANIMALS:
            d = C.stage_days(thi, range(1, 13), lim, "thi")
            animals.setdefault(f"{sp}_{lim}", []).append(sum(v for y, v in d.items() if 1991 <= y <= last) / (last - 1990))
    avg = lambda v: round(sum(v) / len(v), 1)  # noqa: E731
    rain_fed = wheat["wheat"]["yield"]
    out["wheat_heat"] = {k: {"limit": w["limit"], "source": w["source"],
                             "days_per_year_by_zone": {z: avg([avg([v for y, v in d.items() if 1991 <= y <= last]) for d in ds]) for z, ds in crops[k].items()},
                             "vs_national_yield": {p: IM.compare({y: avg(v) for y, v in stage_by_year[k].items() if keep(y)}, rain_fed)
                                                   for p, keep in (("all", lambda y: True),)}} for k, w in WHEAT.items()}
    for w in out["wheat_heat"].values():        # عتبة "نصف المحافظات" في compare لا معنى لها لعدد الأيام
        for r in w["vs_national_yield"].values():
            r.pop("widespread_drought"), r.pop("other")
    out["animals"] = [{"species": sp, "thi": lim, "source": s, "days_per_year": avg(animals[f"{sp}_{lim}"])} for sp, lim, s in ANIMALS]
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    for n, r in out["drought"].items():
        print(n, *[f"| {k} POD {r[k]['pod']} FAR {r[k]['far']} CSI {r[k]['csi']} RP {list(r[k]['return_period'].values())}" for k in ("to_split", "from_split", "stations_from_split")],
              "|", r.get("vs_current_from_split"), r.get("vs_current_stations"))
    for k in ("sensitivity", "production", "irrigated_path_vs_npp", "wheat_heat", "animals"):
        print(k, json.dumps(out[k], ensure_ascii=False))


if __name__ == "__main__":
    main()
