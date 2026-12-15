#!/usr/bin/env python3
"""مدخل الفيضان (تصريف GloFAS) مقابل التصريف المقيس عند سد حديثة. قياس فقط: لا يغيّر عتبة ولا قاعدة.

  python3 verify_flood_haditha.py      # يحتاج data/external/haditha/Eup_Hydrological_Observations_Original.csv

المرجع والطريقة: config/flood_haditha_reference.json، مثبتان في commit قبل الحساب.
حديثة مخرج سد منظَّم: هذا يختبر مدخل GloFAS، لا ضرر الفيضان ولا الأراضي الزراعية.
الملف من Mendeley Data (CC BY 4.0) ومستثنى من Git. يُستعمل عمود التصريف الأصلي وحده، بلا قيم معوّضة.
"""
import csv
import json
import statistics as st
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REF = ROOT / "config" / "flood_haditha_reference.json"
OUT = ROOT / "config" / "flood_haditha_verification.json"
OBS = ROOT / "data" / "external" / "haditha" / "Eup_Hydrological_Observations_Original.csv"
CELL = ROOT / "data" / "cache" / "river_haditha.json"
BASE = (1991, 2020)
START, END = "1991-01-01", "2024-09-30"
TOL = 3
API = "https://flood-api.open-meteo.com/v1/flood"


def _date(s):
    s = s.strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            from datetime import datetime
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return None


def load_obs(path=OBS):
    """{يوم: تصريف} من عمود التصريف الأصلي. يرفض أي عمود يدل اسمه على تعويض."""
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    cols = list(rows[0]) if rows else []
    dcol = next(c for c in cols if "date" in c.lower())
    qcol = [c for c in cols if "discharge" in c.lower() and not any(w in c.lower() for w in ("imput", "flag", "method"))]
    if len(qcol) != 1:
        raise ValueError(f"عمود التصريف غير واضح: {qcol}")
    out = {}
    for r in rows:
        d, v = _date(r[dcol] or ""), (r[qcol[0]] or "").strip()
        try:
            q = float(v)
        except ValueError:
            continue
        if d and q >= 0 and q == q:
            out[d] = q
    return out


def pair(a, b):
    ks = sorted(k for k in a if k in b and START <= k <= END)
    return ks, [a[k] for k in ks], [b[k] for k in ks]


def rankdata(v):
    o = sorted(range(len(v)), key=v.__getitem__)
    r = [0.0] * len(v)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for t in range(i, j + 1):
            r[o[t]] = (i + j) / 2
        i = j + 1
    return r


def corr(x, y):
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None, None
    return round(st.correlation(x, y), 3), round(st.correlation(rankdata(x), rankdata(y)), 3)


def monthly(s, min_days=20):
    m = {}
    for k, v in s.items():
        m.setdefault(k[:7], []).append(v)
    return {k: st.mean(v) for k, v in m.items() if len(v) >= min_days}


def thresholds(s, base=BASE):
    """قاعدة المكوّن: p95 وp99 من فترة الأساس، وrp5 من القمم السنوية (350 يوماً على الأقل)."""
    from agews.indicators import quantile, return_level
    hist = [v for k, v in s.items() if base[0] <= int(k[:4]) <= base[1]]
    ann = {}
    for k, v in s.items():
        if base[0] <= int(k[:4]) <= base[1]:
            ann.setdefault(k[:4], []).append(v)
    ann = [max(v) for v in ann.values() if len(v) >= 350]
    rl = return_level(ann, 5) if len(ann) >= 10 else None
    return {"p95": quantile(hist, 0.95) if hist else None, "p99": quantile(hist, 0.99) if hist else None,
            "rp5": rl["value"] if rl and rl["stable"] else None, "years_350": len(ann), "base_days": len(hist)}


def exceed(s, th, L):
    lim = {1: th["p95"] and 1.4 * th["p95"], 2: th["p99"], 3: th["rp5"] and 1.2 * th["rp5"]}[L]
    return None if not lim else {k for k, v in s.items() if v >= lim}


def scores(days, obs_ex, mod_ex, tol=TOL):
    """POD وFAR وCSI على الأيام المشتركة، في اليوم نفسه و±tol، مع POD الصدفة."""
    D = set(days)
    o, m = obs_ex & D, mod_ex & D

    def near(k, S):
        d = date.fromisoformat(k)
        return any((d + timedelta(days=i)).isoformat() in S for i in range(-tol, tol + 1))
    hit0, hitT = len(o & m), sum(near(k, m) for k in o)
    fa = len(m - o)
    out = {"obs_days": len(o), "glofas_days": len(m), "hits_same_day": hit0, "hits_tol": hitT,
           "pod_same_day": round(hit0 / len(o), 3) if o else None, "pod_tol": round(hitT / len(o), 3) if o else None,
           "far_same_day": round(fa / len(m), 3) if m else None,
           "csi_same_day": round(hit0 / (hit0 + fa + len(o) - hit0), 3) if (o or m) else None,
           "chance_same_day": round(len(m) / len(D), 3) if D else None,
           "chance_tol": round(sum(near(k, m) for k in D) / len(D), 3) if D else None}
    return out


def compare(obs, mod):
    ks, o, m = pair(obs, mod)
    if not ks:
        return {"days": 0}
    po, sp = corr(o, m)
    mo, mm = monthly(dict(zip(ks, o))), monthly(dict(zip(ks, m)))
    mk = sorted(set(mo) & set(mm))
    mpo, msp = corr([mo[k] for k in mk], [mm[k] for k in mk])
    bias = st.mean(b - a for a, b in zip(o, m))
    to, tm = thresholds(obs), thresholds(mod)
    ex = {}
    for L in (1, 2, 3):
        eo, em = exceed(obs, to, L), exceed(mod, tm, L)
        ex[str(L)] = scores(ks, eo, em) if eo is not None and em is not None else "TBD"
    r = lambda v: round(v, 1) if v is not None else None
    return {"days": len(ks), "first": ks[0], "last": ks[-1], "years": len({k[:4] for k in ks}),
            "pearson_daily": po, "spearman_daily": sp, "months": len(mk), "pearson_monthly": mpo, "spearman_monthly": msp,
            "mean_obs": r(st.mean(o)), "mean_glofas": r(st.mean(m)), "bias": r(bias), "bias_pct": round(100 * bias / st.mean(o), 1),
            "thresholds_obs": {k: r(v) if isinstance(v, float) else v for k, v in to.items()},
            "thresholds_glofas": {k: r(v) if isinstance(v, float) else v for k, v in tm.items()},
            "exceedance": ex}


def glofas_cell(site, fetch=True):
    """سلسلة خلية GloFAS عند السد (تُجلب مرة وتُخزّن)."""
    if CELL.exists():
        return json.loads(CELL.read_text("utf-8"))
    if not fetch:
        return None
    from agews import sources as S
    lat0, lon0 = site["lat"], site["lon"]
    offs = [-0.1, -0.05, 0, 0.05, 0.1]
    pts = [(round(lat0 + a, 3), round(lon0 + b, 3)) for a in offs for b in offs]
    data = S._get(API, {"latitude": ",".join(str(p[0]) for p in pts), "longitude": ",".join(str(p[1]) for p in pts),
                        "daily": "river_discharge", "start_date": "2019-01-01", "end_date": "2020-12-31"})
    best, best_q = pts[12], -1
    for p, d in zip(pts, data):
        q = [v for v in d["daily"]["river_discharge"] if v is not None]
        mq = sum(q) / len(q) if q else 0
        if mq > best_q:
            best, best_q = p, mq
    h = S._get(API, {"latitude": best[0], "longitude": best[1], "daily": "river_discharge", "start_date": START, "end_date": END})
    doc = {"lat": best[0], "lon": best[1], "mean_q_2019_2020": round(best_q, 1), "url": API,
           "time": h["daily"]["time"], "river_discharge": h["daily"]["river_discharge"]}
    CELL.parent.mkdir(parents=True, exist_ok=True)
    CELL.write_text(json.dumps(doc), "utf-8")
    return doc


def series(doc):
    return {t: v for t, v in zip(doc["time"], doc["river_discharge"]) if v is not None and t <= END}


def main():
    ref = json.loads(REF.read_text("utf-8"))
    out = {"_note": "مدخل الفيضان (GloFAS) مقابل التصريف المقيس عند سد حديثة. قياس فقط، لا يغيّر عتبة. حديثة مخرج سد منظَّم: يختبر المدخل لا ضرر الفيضان. يولّده verify_flood_haditha.py.",
           "generated": date.today().isoformat(), "reference": ref["reference"]["url"]}
    if not OBS.exists():
        out["status"] = "TBD: ملف المقيس غير موجود في data/external/haditha/ (موقع Mendeley يحجب التنزيل الآلي)."
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
        print(out["status"])
        return 1
    obs = load_obs()
    out["obs_days_raw"] = len(obs)
    cell = glofas_cell(ref["reference"]["site"])
    out["haditha_cell"] = {"lat": cell["lat"], "lon": cell["lon"], **compare(obs, series(cell))}
    op = json.loads((ROOT / "data" / "cache" / "river_anbar.json").read_text("utf-8"))
    out["operating_point_anbar"] = compare(obs, series(op))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for k in ("haditha_cell", "operating_point_anbar"):
        c = out[k]
        print(f"{k}: أيام {c['days']}، Pearson {c['pearson_daily']}، Spearman {c['spearman_daily']}، شهري {c['pearson_monthly']}/{c['spearman_monthly']}، انحياز {c['bias']} ({c['bias_pct']}%)")
        for L, e in c["exceedance"].items():
            print(f"  L{L}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
