#!/usr/bin/env python3
"""مقارنة نموذج الذكاء الاصطناعي AIFS بنموذج IFS الفيزيائي من ECMWF فوق العراق (الفجوتان ف-48 وف-49).

المصدر: Open-Meteo Previous Runs API، النموذجان ecmwf_aifs025_single وecmwf_ifs025، توقعات صدرت فعلاً بمهلة 1–7 أيام.
المرجع: ERA5-Land اليومي المخزن، وهو إعادة تحليل لا محطات، فالنتيجة "اتفاق مع ERA5-Land".
المقارنة عادلة زمنياً: يبدأ أرشيف AIFS في Open-Meteo أواخر شباط 2025، فتُقارن الفترة نفسها للنموذجين. والحرارة العظمى
تؤخذ من الساعات الست-ساعية نفسها للنموذجين (03 و09 و15 و21 بتوقيت بغداد)، لأن AIFS يصدر كل 6 ساعات.
لا يدخل شيء من هذا في حساب المستويات.

  python3 verify_aifs.py             # يجلب الناقص ثم يكتب config/aifs_verification.json
  python3 verify_aifs.py --offline
"""
import argparse
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from agews import verification as V

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "aifs_verification.json"
MODELS = {"aifs": "ecmwf_aifs025_single", "ifs": "ecmwf_ifs025"}
START = "2025-03-01"
HOURS = ("03", "09", "15", "21")
WET = 1.0        # يوم ماطر: 1 مم فأكثر


def fetch(gov, model, end, get=None, sleep=None, log=print):
    from agews import sources as S
    get = get or S._get
    store = CACHE / f"fcprev_{model}_{gov['id']}.parts.json"
    done = json.loads(store.read_text("utf-8")) if store.exists() else {}
    a = date.fromisoformat(START)
    while a <= end:
        b = min(a + timedelta(days=89), end)
        key = f"{a}/{b}"
        if key not in done:
            params = {"latitude": gov["lat"], "longitude": gov["lon"], "start_date": a.isoformat(), "end_date": b.isoformat(),
                      "hourly": ",".join([f"temperature_2m_previous_day{k}" for k in V.LEADS] + [f"precipitation_previous_day{k}" for k in V.LEADS]),
                      "models": MODELS[model], "timezone": "Asia/Baghdad"}
            done[key] = V._patient(get, params, sleep or __import__("time").sleep, log)["hourly"]
            store.write_text(json.dumps(done), "utf-8")
        a = b + timedelta(days=1)
    return done


def daily(parts):
    """{lead: {day: (tmax على الساعات الست-ساعية، مطر اليوم)}} للأيام المكتملة."""
    out = {k: {} for k in V.LEADS}
    for h in parts.values():
        for k in V.LEADS:
            t, p = h.get(f"temperature_2m_previous_day{k}") or [], h.get(f"precipitation_previous_day{k}") or []
            days = {}
            for i, ts in enumerate(h["time"]):
                d = days.setdefault(ts[:10], {"t": [], "p": [], "n": 0})
                d["n"] += 1
                if ts[11:13] in HOURS and i < len(t) and t[i] is not None:
                    d["t"].append(t[i])
                if i < len(p) and p[i] is not None:
                    d["p"].append(p[i])
            for day, d in days.items():
                if d["n"] == 24 and len(d["t"]) == 4 and len(d["p"]) == 24:
                    out[k][day] = (max(d["t"]), round(sum(d["p"]), 2))
    return out


def score(fc, obs_t, obs_p, p90):
    """لكل مهلة: خطأ العظمى (كل الأيام، والأيام الحارة فوق المئين 90 المحلي)، وخطأ المطر، وكشف الأيام الماطرة."""
    res = {}
    for k, days in fc.items():
        common = [d for d in days if obs_t.get(d) is not None and obs_p.get(d) is not None]
        if not common:
            continue
        et = [days[d][0] - obs_t[d] for d in common]
        hot = [days[d][0] - obs_t[d] for d in common if obs_t[d] >= p90.get(d[5:7], 99)]
        ep = [days[d][1] - obs_p[d] for d in common]
        pairs = [(days[d][1] >= WET, obs_p[d] >= WET) for d in common]
        res[str(k)] = {"n": len(common), "tmax_bias": round(statistics.mean(et), 2), "tmax_mae": round(statistics.mean(map(abs, et)), 2),
                       "hot_n": len(hot), "hot_bias": round(statistics.mean(hot), 2) if hot else None,
                       "precip_mae": round(statistics.mean(map(abs, ep)), 2), "wet": V.contingency(pairs)}
    return res


def p90_by_month(d):
    by = {}
    for t, v in zip(d["time"], d["temperature_2m_max"]):
        if v is not None and "1991" <= t[:4] <= "2020":
            by.setdefault(t[5:7], []).append(v)
    return {m: sorted(v)[int(0.9 * (len(v) - 1))] for m, v in by.items()}


def pool(per, model):
    out = {}
    for k in map(str, V.LEADS):
        rows = [g[model][k] for g in per.values() if k in g.get(model, {})]
        if not rows:
            continue
        w = lambda f: round(sum(r[f] * r["n"] for r in rows) / sum(r["n"] for r in rows), 2)   # noqa: E731
        hot = [r for r in rows if r["hot_bias"] is not None]
        out[k] = {"n": sum(r["n"] for r in rows), "tmax_bias": w("tmax_bias"), "tmax_mae": w("tmax_mae"), "precip_mae": w("precip_mae"),
                  "hot_n": sum(r["hot_n"] for r in hot),
                  "hot_bias": round(sum(r["hot_bias"] * r["hot_n"] for r in hot) / max(sum(r["hot_n"] for r in hot), 1), 2) if hot else None,
                  "wet": V.contingency([(True, True)] * sum(r["wet"]["hits"] for r in rows) + [(False, True)] * sum(r["wet"]["misses"] for r in rows)
                                       + [(True, False)] * sum(r["wet"]["false_alarms"] for r in rows)
                                       + [(False, False)] * sum(r["wet"]["correct_negatives"] for r in rows))}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    govs = [g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
            if (CACHE / f"archive_era5land_{g['id']}.json").exists()]
    era = {g["id"]: json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8")) for g in govs}
    end = min(min(date.fromisoformat(era[g["id"]]["time"][-1]) for g in govs), date.today() - timedelta(days=1))
    jobs = [(g, m) for g in govs for m in MODELS]

    def one(job):
        g, m = job
        if a.offline:
            return
        try:
            fetch(g, m, end)
            print("جُلب:", m, g["id"], flush=True)
        except Exception as e:      # noqa: BLE001 – يُستأنف من المخزن في التشغيل التالي
            print(f"{m} {g['id']}: {type(e).__name__}: {e}", flush=True)

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, jobs))
    per = {}
    for g in govs:
        d = era[g["id"]]
        obs_t, obs_p = dict(zip(d["time"], d["temperature_2m_max"])), dict(zip(d["time"], d["precipitation_sum"]))
        p90 = p90_by_month(d)
        row = {}
        for m in MODELS:
            st = CACHE / f"fcprev_{m}_{g['id']}.parts.json"
            if st.exists():
                fc = daily(json.loads(st.read_text("utf-8")))
                # الأيام المشتركة بين النموذجين فقط، لمقارنة عادلة
                row[m] = fc
        if len(row) == 2:
            for k in V.LEADS:
                both = set(row["aifs"][k]) & set(row["ifs"][k])
                for m in MODELS:
                    row[m][k] = {d: v for d, v in row[m][k].items() if d in both}
            per[g["id"]] = {m: score(row[m], obs_t, obs_p, p90) for m in MODELS}
    if not per:
        raise SystemExit("لا توقعات مخزنة للنموذجين.")
    out = {"_note": "مقارنة AIFS بـ IFS على الأيام المشتركة نفسها، مقابل ERA5-Land. تحليل تحقق فقط، لا يدخل في الحساب. يولّده verify_aifs.py.",
           "generated": date.today().isoformat(), "period": [START, end.isoformat()], "models": MODELS, "reference": "ERA5-Land (CDS)",
           "tmax_hours_local": HOURS, "wet_day_mm": WET, "governorates_n": len(per),
           "pooled": {m: pool(per, m) for m in MODELS}, "governorates": per}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for m in MODELS:
        print(m, {k: (v["tmax_mae"], v["hot_bias"], v["precip_mae"], v["wet"]["csi"]) for k, v in out["pooled"][m].items()})


if __name__ == "__main__":
    main()
