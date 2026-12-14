#!/usr/bin/env python3
"""تحقق THI الماشية على محطات NOAA GSOD. قياس فقط: لا يغيّر أي عتبة ولا قاعدة.

  python3 verify_thi.py             # يجلب الناقص (GSOD وتوقعات Previous Runs) ثم يكتب config/thi_verification.json
  python3 verify_thi.py --offline

المرصود: عظمى المحطة، والرطوبة عند العظمى مقدّرة من متوسط نقطة الندى اليومي (Magnus). GSOD لا يعطي الرطوبة الصغرى.
  الجدول reanalysis: THI من ERA5-Land (مدخل المناخ المرجعي) مقابل المحطة، 2005–2025.
  الجدول forecast: THI من التوقع كما صدر (Open-Meteo Previous Runs، أفق 1–7) مقابل المحطة.
مرجعا الرصد: era5_limits = حدود المنظومة نفسها (المئين الشهري من ERA5-Land والحد الفسيولوجي)،
  station_limits = المئين من المحطة نفسها (2005–2020) والحد الفسيولوجي.
المحطة نقطة، والتوقع خلية قرب مركز المحافظة.
"""
import argparse
import csv
import io
import json
import math
import time
from datetime import date, timedelta
from pathlib import Path

from agews import horizon as H
from agews import indicators as I
from agews import net
from agews import stations as ST
from agews import verification as V
from agews.triggers import evaluate

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "thi_verification.json"
YEARS = range(2005, 2026)
CLIM_YEARS = (2005, 2020)
MIN_CLIM_DAYS = 150
FC_END = date(2025, 8, 31)          # نهاية GSOD


def rh_from_dewpoint(t, td):
    def es(x):
        return math.exp(17.62 * x / (243.12 + x))
    return min(100.0, 100.0 * es(td) / es(t))


def parse(text):
    """{يوم: (عظمى °م، نقطة ندى °م)} للأيام المكتملة."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        x, td = float(r["MAX"]), float(r["DEWP"])
        if x > 900 or td > 900 or min(int(r["TEMP_ATTRIBUTES"]), int(r["DEWP_ATTRIBUTES"])) < ST.MIN_REPORTS:
            continue
        x, td = round((x - 32) / 1.8, 1), round((td - 32) / 1.8, 1)
        if ST.PHYSICAL[0] <= x <= ST.PHYSICAL[1] and -40 <= td <= x + 1:
            out[r["DATE"]] = (x, td)
    return out


def station(gov_id, sid, offline):
    out = {}
    for y in YEARS:
        p = CACHE / f"station_gsoddew_{sid}_{y}.json"
        if not p.exists():
            if offline:
                continue
            try:
                part = parse(net.with_retry(lambda: net.request(ST.GSOD.format(y=y, s=sid))).text())
            except net.HttpError as e:
                if e.code != 404:
                    raise
                part = {}
            p.write_text(json.dumps(part), "utf-8")
        out.update({d: tuple(v) for d, v in json.loads(p.read_text("utf-8")).items()})
    return out


def forecast(gov, offline, log=print):
    """{lead: {يوم: THI}} من أقصى الحرارة وأدنى الرطوبة المتوقعين لليوم المكتمل."""
    from agews import sources as S
    store = CACHE / f"fcprev_thi_{gov['id']}.parts.json"
    done = json.loads(store.read_text("utf-8")) if store.exists() else {}
    a = date.fromisoformat(V.START)
    while a <= FC_END:
        b = min(a + timedelta(days=89), FC_END)
        key = f"{a}/{b}"
        if key not in done and not offline:
            names = ",".join(f"{v}_previous_day{k}" for v in ("temperature_2m", "relative_humidity_2m") for k in V.LEADS)
            d = V._patient(S._get, {"latitude": gov["lat"], "longitude": gov["lon"], "start_date": a.isoformat(),
                                    "end_date": b.isoformat(), "hourly": names, "timezone": "Asia/Baghdad"}, time.sleep, log)["hourly"]
            part = {}
            for k in V.LEADS:
                days = {}
                for t, x, h in zip(d["time"], d[f"temperature_2m_previous_day{k}"], d[f"relative_humidity_2m_previous_day{k}"]):
                    days.setdefault(t[:10], []).append((x, h))
                part[k] = {day: round(I.thi(max(x for x, _ in v), min(h for _, h in v)), 1)
                           for day, v in days.items() if len(v) == 24 and all(None not in p for p in v)}
            done[key] = part
            store.write_text(json.dumps(done), "utf-8")
        a = b + timedelta(days=1)
    out = {k: {} for k in V.LEADS}
    for part in done.values():
        for k, days in part.items():
            out[int(k)].update(days)
    return out


def limits(clim, day, k):
    c = (clim or {}).get(day[5:7])
    return max(I.THI_FLOORS[k], c[k]) if c else None


def station_climatology(obs):
    by_m = {}
    for d, v in obs.items():
        if CLIM_YEARS[0] <= int(d[:4]) <= CLIM_YEARS[1]:
            by_m.setdefault(d[5:7], []).append(v)
    return {m: {k: I.quantile(v, q) for k, q in I.THI_PCTL.items()} for m, v in by_m.items() if len(v) >= MIN_CLIM_DAYS}


def load_rule():
    return json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]["livestock_heat"]


def window_level(rule, days, values, clim):
    """مستوى نافذة أيام متتالية بقاعدة المنظومة نفسها (تتابع 3 أيام للمستويين 1 و2، ويوم للمستوى 3)."""
    flags = {k: [v >= max(I.THI_FLOORS[k], clim.get(d[5:7], {}).get(k, 0)) for d, v in zip(days, values)] for k in (1, 2, 3)}
    ind = {"thi_run_l1": I._max_run(flags[1]), "thi_run_l2": I._max_run(flags[2]), "thi_days_l3": sum(flags[3])}
    labels = {k: {"label": k} for k in ind}
    return evaluate(rule, ind, labels)["level"]


def day_skill(rows, fclim, oclim):
    """rows: [(محافظة، يوم، متوقع، مرصود)]."""
    out = {}
    for k in (1, 2, 3):
        r = []
        for g, d, f, o in rows:
            fl, ol = limits(fclim[g], d, k), limits(oclim[g], d, k)
            if fl is not None and ol is not None:
                r.append((d, f >= fl, o >= ol))
        out[str(k)] = H.skill(r)
    return out


def errors(rows):
    if not rows:
        return None
    d = [f - o for *_, f, o in rows]
    return {"n": len(d), "bias": round(sum(d) / len(d), 2), "mae": round(sum(map(abs, d)) / len(d), 2)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    base, rule = cfg["base_period"], cfg["hazards"]["livestock_heat"]
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    sids = json.loads((ROOT / "config/stations_noaa.json").read_text("utf-8"))["stations"]
    era_clim, st_clim, obs, rean, per, fcs = {}, {}, {}, [], {}, {}
    for g in govs:
        gid, sid = g["id"], sids.get(g["id"], {}).get("gsod")
        p = CACHE / f"archive_era5land_{gid}.json"
        if not sid or not p.exists():
            continue
        raw = station(gid, sid, a.offline)
        if not raw:
            continue
        arch = json.loads(p.read_text("utf-8"))
        obs[gid] = {d: I.thi(x, rh_from_dewpoint(x, td)) for d, (x, td) in raw.items()}
        era_clim[gid], st_clim[gid] = I.thi_climatology(arch, base), station_climatology(obs[gid])
        mine = [(gid, d, I.thi(x, h), obs[gid][d]) for d, x, h in
                zip(arch["time"], arch["temperature_2m_max"], arch["relative_humidity_2m_min"])
                if d in obs[gid] and x is not None and h is not None]
        rean += mine
        per[gid] = {"station": sids[gid]["name"], "days": len(mine), **(errors(mine) or {}),
                    "station_clim_months": len(st_clim[gid]), "L1_era5_limits": day_skill(mine, era_clim, era_clim)["1"]}
        fcs[gid] = forecast(g, a.offline)
        print(gid, len(mine), per[gid].get("bias"), flush=True)

    out = {"_note": "تحقق THI على محطات NOAA GSOD. قياس فقط، لا يغيّر عتبة. الرطوبة المرصودة مقدّرة من متوسط نقطة الندى. يولّده verify_thi.py.",
           "generated": date.today().isoformat(), "years": [YEARS[0], YEARS[-1]], "stations": len(per),
           "reanalysis": {"errors": errors(rean), "era5_limits": day_skill(rean, era_clim, era_clim),
                          "station_limits": day_skill(rean, era_clim, st_clim)},
           "forecast": {"start": V.START, "end": FC_END.isoformat(), "leads": {}, "windows": {}},
           "by_governorate": per}
    for k in V.LEADS:
        rows = [(g, d, f, obs[g][d]) for g in fcs for d, f in sorted(fcs[g][k].items()) if d in obs[g]]
        out["forecast"]["leads"][str(k)] = {"errors": errors(rows), "era5_limits": day_skill(rows, era_clim, era_clim),
                                            "station_limits": day_skill(rows, era_clim, st_clim)}
    # نافذة 7 أيام كما تصدر: اليوم d+k من أفق k، ولا تُحسب إلا إذا اكتملت الأيام السبعة في الطرفين
    for name, oc in (("era5_limits", era_clim), ("station_limits", st_clim)):
        rows = []
        for g in fcs:
            issue = date.fromisoformat(V.START)
            while issue <= FC_END:
                days = [(issue + timedelta(days=k)).isoformat() for k in V.LEADS]
                f = [fcs[g][k].get(d) for k, d in zip(V.LEADS, days)]
                o = [obs[g].get(d) for d in days]
                if None not in f and None not in o and all(d[5:7] in era_clim[g] and d[5:7] in oc[g] for d in days):
                    rows.append((issue.isoformat(), window_level(rule, days, f, era_clim[g]), window_level(rule, days, o, oc[g])))
                issue += timedelta(days=7)
        out["forecast"]["windows"][name] = {str(k): H.skill([(d, f >= k, o >= k) for d, f, o in rows]) for k in (1, 2, 3)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    brief = lambda s: {k: (v["hits"], v["misses"], v["false_alarms"], v["pod"], v["far"]) for k, v in s.items()}
    for name in ("era5_limits", "station_limits"):
        print("reanalysis", name, brief(out["reanalysis"][name]))
        print("window", name, brief(out["forecast"]["windows"][name]))
        for k in ("1", "3", "7"):
            print("lead", k, name, brief(out["forecast"]["leads"][k][name]))
    print(out["reanalysis"]["errors"], {k: v["errors"] for k, v in out["forecast"]["leads"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
