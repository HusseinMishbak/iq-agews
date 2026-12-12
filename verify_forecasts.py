#!/usr/bin/env python3
"""التحقق من توقعات الحرارة الصادرة فعلاً منذ 2024 مقابل ERA5-Land (بالأفق 1–7 أيام).

  python3 verify_forecasts.py            # يجلب الناقص ثم يحسب ويكتب config/forecast_verification.json
  python3 verify_forecasts.py --offline  # من المخزن فقط
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from agews import verification as V

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "cache"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))
    govs = [g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]
            if (CACHE / f"archive_era5land_{g['id']}.json").exists()]
    govs.sort(key=lambda g: not g["pilot"])  # التجريبية أولاً: تُفيد النتيجة حتى إن توقف الجلب
    daily = {g["id"]: json.loads((CACHE / f"archive_era5land_{g['id']}.json").read_text("utf-8")) for g in govs}

    def one(g):
        p = CACHE / f"fcprev_{g['id']}.json"
        if p.exists() or a.offline:
            return
        try:
            end = min(date.fromisoformat(daily[g["id"]]["time"][-1]), date.today() - timedelta(days=1))
            p.write_text(json.dumps(V.fetch(g, end, store=CACHE / f"fcprev_{g['id']}.parts.json")), "utf-8")
            print("توقعات سابقة:", g["id"], flush=True)
        except Exception as e:  # noqa: BLE001 – المحافظة تُعاد في التشغيل التالي
            print(f"{g['id']}: {type(e).__name__}: {e}", flush=True)

    with ThreadPoolExecutor(3) as ex:  # الخادم بطيء؛ ثلاث محافظات معاً، وحد الدقيقة يُنتظر
        list(ex.map(one, govs))
    per, trials, bias, rows = {}, {}, {}, {}
    for g in govs:
        p = CACHE / f"fcprev_{g['id']}.json"
        if p.exists():
            fc = {int(k): v for k, v in json.loads(p.read_text("utf-8")).items()}
            per[g["id"]] = V.verify_governorate(fc, daily[g["id"]], cfg)
            obs = dict(zip(daily[g["id"]]["time"], daily[g["id"]]["temperature_2m_max"]))
            rows[g["id"]] = V.heat_windows(fc, obs, V.I.tmax_climatology(daily[g["id"]], cfg["base_period"]), cfg["hazards"]["heat"], cfg["indicators"])
            t = V.bias_trial(fc, daily[g["id"]], cfg, g["zone"], V.SPLIT)
            trials[g["id"]] = t
            raw, cor = t["raw"]["tmin"]["mae"], t["corrected"]["tmin"]["mae"]
            bias[g["id"]] = {"apply": cor <= (1 - V.MIN_GAIN) * raw, "test_mae_raw": raw, "test_mae_corrected": cor,
                             "tmin": V.fit_bias(fc, daily[g["id"]])["tmin"]}
    if not per:
        raise SystemExit("لا توقعات مخزنة للتحقق منها.")
    out = {"_note": "مهارة توقعات صادرة فعلاً، بأفق 1–7 أيام، مقابل ERA5-Land (إعادة تحليل لا محطات). تُولَّد بـ verify_forecasts.py.",
           "generated": date.today().isoformat(), "source": "Open-Meteo Previous Runs API (best_match)", "reference": "ERA5-Land (CDS)",
           "governorates_n": len(per), "pooled": {**V.summarize(per), "heat_spatial": {k: V.spatial_hits(rows, int(k)) for k in "123"}}, "governorates": per}
    out["bias_trial"] = {"split": V.SPLIT, "note": "مُقدَّر حتى split ومُختبَر بعده. تصحيح العظمى يخفض كشف الحر، فلا يُطبَّق.",
                         **{n: {h: {k: V.pool([t[n][h][k] for t in trials.values()]) for k in "123"} for h in ("heat", "winter_cold")}
                            for n in ("raw", "corrected")},
                         # كما يعمل فعلاً: مصحَّح حيث apply، وخام في البقية. الاختيار نفسه من فترة الاختبار، فالرقم متفائل قليلاً
                         "operational": {"winter_cold": {k: V.pool([t["corrected" if bias[g]["apply"] else "raw"]["winter_cold"][k]
                                                                    for g, t in trials.items()]) for k in "123"}}}
    V.BIAS.write_text(json.dumps({
        "_note": "انحياز الحرارة الصغرى المتوقعة (Open-Meteo) عن ERA5-Land بالدرجات، لكل شهر. يُطرح قبل حساب winter_cold_rp وحده. "
                 "apply: خفّض الخطأ المطلق 10% على الأقل خارج العينة. تُولَّد بـ verify_forecasts.py. المرجع إعادة تحليل لا محطات.",
        "generated": date.today().isoformat(), "split": V.SPLIT, "governorates": bias}, ensure_ascii=False, indent=1), "utf-8")
    V.OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({k: out[k] for k in ("governorates_n", "pooled", "bias_trial")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
