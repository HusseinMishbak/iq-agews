#!/usr/bin/env python3
"""مهارة توقع ECMWF SEAS5 الموسمي للمطر فوق العراق (الفجوة ف-40)، وتقييم قاعدة المنظومة الاستشرافية نفسها.

القاعدة في config/hazards.json (forecast_rule): مطر الأشهر الثلاثة المتوقع 80% من المعتاد أو أقل يرفع إلى "مراقبة" كحد أقصى.
الملف: data/external/seas5/ (من Copernicus CDS، seasonal-monthly-single-levels، النظام 51)، بدايات آب–كانون الأول
1993–2026، والأشهر الثلاثة الأولى من كل توقع (شهر البداية وتالياه).
المرجع: ERA5-Land اليومي المخزن لكل محافظة.
المعتاد: متوسط 1993–2016 للنموذج وللمرجع كلٌّ على حدة، مع حذف السنة المقيَّمة من متوسطها (ترك سنة) لتجنب تضخيم المهارة.
لا يدخل شيء من هذا في الحساب.

  python3 seas5_skill.py
"""
import json
import statistics
from calendar import monthrange
from datetime import date
from pathlib import Path

from agews import grib1 as G
from agews import verification as V

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "data" / "external" / "seas5" / "seas5_tp_iraq_aug-dec_1993-2026.grib"
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "config" / "seas5_skill.json"
CLIM = (1993, 2016)
DRY = 80.0


def add_months(y, m, k):
    m2 = m - 1 + k
    return y + m2 // 12, m2 % 12 + 1


def forecasts(govs):
    """{(gov, init 'YYYY-MM'): ensemble-mean 3-month total mm} من الأشهر 1–3 لكل توقع."""
    per = {}
    for r in G.read(FILE):
        fm = r.get("forecast_month")
        if fm not in (1, 2, 3):
            continue
        y, m = int(r["date"][:4]), int(r["date"][5:7])
        vy, vm = add_months(y, m, fm - 1)
        secs = monthrange(vy, vm)[1] * 86400
        for g in govs:
            mm = G.nearest(r, g["lat"], g["lon"]) * secs * 1000
            per.setdefault((g["id"], r["date"][:7]), {}).setdefault(r["member"], 0.0)
            per[(g["id"], r["date"][:7])][r["member"]] += mm
    return {k: statistics.mean(v.values()) for k, v in per.items()}


def observed(d):
    """{(year, month): mm} من المطر اليومي، للأشهر المكتملة فقط."""
    tot, cnt = {}, {}
    for t, p in zip(d["time"], d["precipitation_sum"]):
        if p is None:
            continue
        k = (int(t[:4]), int(t[5:7]))
        tot[k] = tot.get(k, 0.0) + p
        cnt[k] = cnt.get(k, 0) + 1
    return {k: v for k, v in tot.items() if cnt[k] == monthrange(*k)[1]}


def pct_normal(series, key, init_month):
    """النسبة إلى متوسط 1993–2016 لنفس شهر البداية، بلا السنة نفسها."""
    y = key
    ref = [v for (yy, mm), v in series.items() if mm == init_month and CLIM[0] <= yy <= CLIM[1] and yy != y]
    if len(ref) < 10 or statistics.mean(ref) <= 0:
        return None
    return 100 * series[(y, init_month)] / statistics.mean(ref)


def corr(a, b):
    if len(a) < 5 or statistics.pstdev(a) == 0 or statistics.pstdev(b) == 0:
        return None
    return round(statistics.correlation(a, b), 2)


def main():
    govs = json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
    zone = {g["id"]: g["zone"] for g in govs}
    fc = forecasts(govs)
    rows = []
    for g in govs:
        obs_m = observed(json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8")))
        f_series = {(int(k[1][:4]), int(k[1][5:7])): v for k, v in fc.items() if k[0] == g["id"]}
        o_series = {}
        for (y, m) in f_series:
            months = [add_months(y, m, i) for i in range(3)]
            if all(x in obs_m for x in months):
                o_series[(y, m)] = sum(obs_m[x] for x in months)
        for (y, m) in sorted(f_series):
            if (y, m) not in o_series:
                continue
            pf, po = pct_normal(f_series, y, m), pct_normal(o_series, y, m)
            if pf is None or po is None:
                continue
            rows.append({"gov": g["id"], "zone": zone[g["id"]], "init": f"{y}-{m:02d}", "fc_pct": round(pf, 1), "obs_pct": round(po, 1)})

    def summary(sub):
        out = {}
        for m in ("08", "09", "10", "11", "12"):
            s = [r for r in sub if r["init"][5:] == m]
            if not s:
                continue
            pairs = [(r["fc_pct"] <= DRY, r["obs_pct"] <= DRY) for r in s]
            out[m] = {"n": len(s), "corr": corr([r["fc_pct"] for r in s], [r["obs_pct"] for r in s]),
                      "dry_rule": V.contingency(pairs), "obs_dry_rate": round(sum(o for _, o in pairs) / len(pairs), 2)}
        return out

    res = {"_note": "مهارة SEAS5 للمطر في الأشهر الثلاثة الأولى، والقاعدة الاستشرافية (80% من المعتاد أو أقل)، مقابل ERA5-Land. المعتاد 1993–2016 بترك السنة المقيَّمة. تحليل تحقق فقط. يولّده seas5_skill.py.",
           "generated": date.today().isoformat(), "source": "Copernicus CDS seasonal-monthly-single-levels, ECMWF system 51",
           "reference": "ERA5-Land (CDS)", "climatology": list(CLIM), "dry_threshold_pct": DRY, "inits": ["08", "09", "10", "11", "12"],
           "years": [min(r["init"][:4] for r in rows), max(r["init"][:4] for r in rows)] if rows else [],
           "national": summary(rows), "zones": {z: summary([r for r in rows if r["zone"] == z]) for z in sorted(set(zone.values()))}}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", "utf-8")
    for m, v in res["national"].items():
        d = v["dry_rule"]
        print(m, "n", v["n"], "r", v["corr"], "rule POD", d["pod"], "FAR", d["far"], "CSI", d["csi"], "obs dry", v["obs_dry_rate"])
    for z, s in res["zones"].items():
        print(z, {m: (v["corr"], v["dry_rule"]["pod"], v["dry_rule"]["far"]) for m, v in s.items()})


if __name__ == "__main__":
    main()
