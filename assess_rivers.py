#!/usr/bin/env python3
"""هل تقع نقاط GloFAS على المجرى الرئيس، وهل يتسق تصريفها مع النقاط المجاورة على النهر نفسه؟

من السلاسل المخزنة (run.py --all)، بلا شبكة. يكتب config/river_assessment.json.
نقطة على قناة جانبية يظهر متوسطها أصغر بكثير من جارتها، وارتباطها بها ضعيفاً.
يختبر اتساق النموذج مع نفسه، لا صحته مقابل محطات: لا بيانات تصريف مقيسة.
"""
import json
import statistics as st
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REACHES = {"دجلة": ["ninawa", "salahaddin", "baghdad", "wasit", "maysan", "basra"],
           "الفرات": ["anbar", "babil", "karbala", "najaf", "qadisiyah", "muthanna", "dhiqar", "basra"]}
LAGS = range(-3, 11)


def best_lag(up, down):
    """(أعلى ارتباط، تأخر المصب بالأيام)."""
    best = (-2.0, 0)
    for lag in LAGS:
        pairs = [(v, down[u]) for t, v in up.items() if (u := (date.fromisoformat(t) + timedelta(days=lag)).isoformat()) in down]
        r = st.correlation(*zip(*pairs))
        if r > best[0]:
            best = (r, lag)
    return round(best[0], 2), best[1]


def series(gid):
    p = ROOT / "data/cache" / f"river_{gid}.json"
    d = json.loads(p.read_text("utf-8"))
    today = date.today().isoformat()      # التاريخ فقط، لا التوقع
    return {t: v for t, v in zip(d["time"], d["river_discharge"]) if v is not None and t < today}


def main():
    govs = {g["id"]: g for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"] if g.get("river_point")}
    S = {g: series(g) for g in govs}
    points = {g: {"point": govs[g]["river_point"], "days": len(v), "mean_m3s": round(st.mean(v.values())), "median_m3s": round(st.median(v.values())),
                  "zero_days": sum(x <= 0 for x in v.values())} for g, v in S.items()}
    links = []
    for river, ids in REACHES.items():
        for a, b in zip(ids, ids[1:]):
            r, lag = best_lag(S[a], S[b])
            links.append({"river": river, "up": a, "down": b, "r": r, "lag_days": lag,
                          "mean_ratio": round(points[b]["mean_m3s"] / points[a]["mean_m3s"], 2)})
            print(links[-1])
    (ROOT / "config/river_assessment.json").write_text(json.dumps(
        {"_note": "اتساق نقاط GloFAS على كل نهر. نموذج مقابل نفسه، لا مقابل محطات. تُولَّد بـ assess_rivers.py.", "generated": date.today().isoformat(),
         "points": points, "links": links}, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main()
