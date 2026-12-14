#!/usr/bin/env python3
"""هل يزيد الغبار حين يشتد الجفاف؟ (الفجوة ف-37). تحليل للنقاش، لا يغيّر أي عتبة ولا يدخل في الحساب.

الغبار: سجل CAMS اليومي المخزن (data/cache/dust_hist_*.json، منذ آب 2022). الجفاف: سجل المستوى الشهري ورطوبة التربة وSPEI-3
في آخر بناء (site/data.json، آخر 36 شهراً). لإزالة أثر الموسم، يُقسم متوسط غبار الشهر على متوسط الشهر نفسه في كل السنوات المتاحة.
  python3 dust_drought.py      # يحتاج data/cache وsite/data.json
"""
import json
import statistics
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "config" / "dust_drought.json"


def monthly(d):
    by = {}
    for t, v in zip(d["time"], d["dust"]):
        if v is not None:
            by.setdefault(t[:7], []).append(v)
    return {m: statistics.mean(v) for m, v in by.items() if len(v) >= 20}


def main():
    res = json.loads((ROOT / "site/data.json").read_text("utf-8"))["data"]["results"]
    rows = []
    for r in res:
        p = ROOT / "data/cache" / f"dust_hist_{r['id']}.json"
        if r.get("skipped") or not p.exists():
            continue
        mon = monthly(json.loads(p.read_text("utf-8")))
        clim = {}
        for m, v in mon.items():
            clim.setdefault(m[5:], []).append(v)
        clim = {k: statistics.mean(v) for k, v in clim.items() if len(v) >= 3}
        for h in r["hazards"]["drought"].get("history") or []:
            m = h["m"]
            if m in mon and clim.get(m[5:]):
                rows.append({"gov": r["id"], "zone": r.get("zone"), "m": m, "level": h.get("level"), "sm_pct": h.get("sm_pct"),
                             "spei3": h.get("spei3"), "dust_ratio": round(mon[m] / clim[m[5:]], 3)})
    by_lv = {}
    for lv in (0, 1, 2, 3):
        s = [x["dust_ratio"] for x in rows if x["level"] == lv]
        if s:
            by_lv[str(lv)] = {"n": len(s), "mean_dust_ratio": round(statistics.mean(s), 3)}
    corr = lambda k: round(statistics.correlation([x[k] for x in rows if x[k] is not None], [x["dust_ratio"] for x in rows if x[k] is not None]), 2)  # noqa: E731
    out = {"_note": "نسبة غبار الشهر إلى معتاد الشهر نفسه (CAMS، منذ آب 2022) حسب مستوى الجفاف، والارتباط برطوبة التربة وSPEI-3. للنقاش، لا يدخل في الحساب. يولّده dust_drought.py.",
           "generated": date.today().isoformat(), "n": len(rows), "months": [min(x["m"] for x in rows), max(x["m"] for x in rows)],
           "by_drought_level": by_lv, "corr_sm_pct": corr("sm_pct"), "corr_spei3": corr("spei3")}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
