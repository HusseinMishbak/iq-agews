#!/usr/bin/env python3
"""مقارنة إنذار الحرائق بإحصاءات الدفاع المدني العراقي لحرائق المحاصيل. قياس فقط: لا يغيّر عتبة ولا قاعدة.

  python3 verify_fire_civil_defence.py      # يحتاج data/cache/firms_archive.json و data/cache/mcd64a1_iraq.json

لماذا: ACLED (verify_fire_acled.py) مرجع غير فضائي لكنه يغطي حرق النزاع وحده. إحصاءات الدفاع المدني
  تعدّ الحرائق من كل الأسباب، لكنها مجاميع موسمية لا أحداث يومية، وتصل عبر الصحافة.
المرجع والطريقة: config/fire_civil_defence_reference.json، مثبتان في commit قبل الحساب.
  (أ) التقاط موسم المحافظة مقابل الصدفة في السنوات الأخرى، (ب) Spearman على الأعداد المسمّاة،
  (ج) مقارنة وطنية وصفية. أعداد الحرائق وحدها، لا المساحات. لا FAR.
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
REF = ROOT / "config" / "fire_civil_defence_reference.json"
OUT = ROOT / "config" / "fire_civil_defence_verification.json"
COVER = 0.8
LEVELS = (1, 2, 3)


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return [round(max(0.0, c - h), 2), round(min(1.0, c + h), 2)]


def days(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def shift(start, end, year):
    return start.replace(year=year), end.replace(year=year)


def window(s, start, end):
    """قيم المستوى في النافذة، أو None إن غطّت السلسلة أقل من 80% من أيامها."""
    ds = days(start, end)
    v = [s[d] for d in ds if d in s]
    return v if len(v) >= COVER * len(ds) else None


def years(lv):
    ys = {d.year for s in lv.values() for d in s}
    return range(min(ys), max(ys) + 1) if ys else range(0)


def detection(lv, wins):
    """(أ): لكل مستوى، الالتقاط على (محافظة، نافذة) وفاصل Wilson، والصدفة من النافذة نفسها في السنوات الأخرى."""
    units, missing = [], []
    for name, w in wins.items():
        a, b = date.fromisoformat(w["start"]), date.fromisoformat(w["end"])
        for g in w["governorates_with_fires"]:
            v = window(lv.get(g, {}), a, b)
            if v is None:
                missing.append([name, g])
                continue
            other = [window(lv[g], *shift(a, b, y)) for y in years(lv) if y != a.year]
            units.append((name, g, v, [o for o in other if o is not None]))
    out = {"units": len(units), "not_covered": missing, "per_unit": []}
    for name, g, v, other in units:
        out["per_unit"].append({"window": name, "governorate": g, "alert_days": {str(L): sum(x >= L for x in v) for L in LEVELS},
                                "chance_years": len(other),
                                "chance": {str(L): round(sum(max(o) >= L for o in other) / len(other), 2) if other else None for L in LEVELS}})
    for L in LEVELS:
        hits = sum(max(v) >= L for _, _, v, _ in units)
        ch = [sum(max(o) >= L for o in other) / len(other) for _, _, _, other in units if other]
        out[str(L)] = {"hits": hits, "rate": round(hits / len(units), 2) if units else None, "wilson95": wilson(hits, len(units)),
                       "chance": round(sum(ch) / len(ch), 2) if ch else None}
    return out


def rank(lv, wins, spearman):
    """(ب): Spearman بين العدد الرسمي وأيام الإنذار (مستوى 1+) لكل نافذة فيها أعداد."""
    out = {}
    for name, w in wins.items():
        a, b = date.fromisoformat(w["start"]), date.fromisoformat(w["end"])
        pairs = [(c, sum(x >= 1 for x in window(lv.get(g, {}), a, b)))
                 for g, c in sorted(w["counts"].items()) if window(lv.get(g, {}), a, b) is not None]
        if not pairs:
            continue
        out[name] = {"n": len(pairs), "counts": [p[0] for p in pairs], "alert_days": [p[1] for p in pairs],
                     "governorates": [g for g in sorted(w["counts"]) if window(lv.get(g, {}), a, b) is not None],
                     "spearman": spearman([p[0] for p in pairs], [p[1] for p in pairs]) if len(pairs) > 2 else None}
    return out


def gov_days(lv, govs, a, b):
    """مجموع أيام-المحافظة بإنذار 1+، أو None إن لم تُغطَّ كل المحافظات."""
    vs = [window(lv.get(g, {}), a, b) for g in govs]
    return None if any(v is None for v in vs) else sum(x >= 1 for v in vs for x in v)


def national(lv, wins, kurdistan):
    """(ج) وصفي: أيام-المحافظة بإنذار 1+ في محافظات خارج الإقليم، مقابل العدد الرسمي والسنوات الأخرى."""
    govs = sorted(g for g in lv if g not in kurdistan)
    out = {"governorates": len(govs)}
    for name, w in wins.items():
        a, b = date.fromisoformat(w["start"]), date.fromisoformat(w["end"])
        here = gov_days(lv, govs, a, b)
        other = {y: gov_days(lv, govs, *shift(a, b, y)) for y in years(lv) if y != a.year}
        other = {y: v for y, v in other.items() if v is not None}
        out[name] = {"official_count": w["national_count"], "alert_gov_days": here,
                     "other_years_median": median(other.values()) if other else None,
                     "other_years": len(other),
                     "years_at_or_above": sum(v >= here for v in other.values()) if here is not None else None,
                     "by_year": {str(y): v for y, v in sorted(other.items())}}
    return out


def main():
    import verify_fire_mcd64 as VM
    import calibrate_fires as CF
    from agews import firms, mcd64
    ref = json.loads(REF.read_text("utf-8"))
    store = mcd64.load(VM.CACHE)
    avail = {k: (date.fromisoformat(v[0]), date.fromisoformat(v[1])) for k, v in store["availability"].items()}
    doc = json.loads((firms.CACHE / "firms_archive.json").read_text("utf-8"))
    live = CF.daily_values(doc, avail, firms.Area(), past_only=True)
    thr = json.loads((ROOT / "config" / "fire_climatology.json").read_text("utf-8"))["thresholds"]
    lv = VM.levels(thr, live)
    wins = ref["reference"]["windows"]
    ys = list(years(lv))
    out = {"_note": "إنذار الحرائق مقابل إحصاءات الدفاع المدني لحرائق المحاصيل. قياس فقط، لا يغيّر عتبة. لا FAR. يولّده verify_fire_civil_defence.py من config/fire_civil_defence_reference.json.",
           "generated": date.today().isoformat(), "archive_years": [ys[0], ys[-1]] if ys else None,
           "detection": detection(lv, wins), "rank": rank(lv, wins, VM.spearman),
           "national": national(lv, wins, set(ref["reference"]["kurdistan_region"]))}
    if "posthoc" in ref:                                # أُضيف بعد الحساب: وصفي فقط، منفصل عن الاختبارات المثبتة
        out["posthoc_national"] = national(lv, ref["posthoc"]["windows"], set(ref["reference"]["kurdistan_region"]))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", "utf-8")
    d = out["detection"]
    print(f"وحدات {d['units']}، غير مغطاة {d['not_covered']}")
    for L in ("1", "2", "3"):
        print(f"L{L}: {d[L]['hits']}/{d['units']} = {d[L]['rate']} {d[L]['wilson95']} مقابل الصدفة {d[L]['chance']}")
    for k, v in out["rank"].items():
        print(f"rank {k}: n={v['n']} rho={v['spearman']} counts={v['counts']} days={v['alert_days']}")
    for k, v in out["national"].items():
        if k != "governorates":
            print(f"{k}: رسمي {v['official_count']}، أيام-محافظة {v['alert_gov_days']}، وسيط السنوات الأخرى {v['other_years_median']}، سنوات ≥ {v['years_at_or_above']}/{v['other_years']}")
    for k, v in out.get("posthoc_national", {}).items():
        if k != "governorates":
            print(f"لاحق {k}: رسمي {v['official_count']}، أيام-محافظة {v['alert_gov_days']}، وسيط {v['other_years_median']}، سنوات ≥ {v['years_at_or_above']}/{v['other_years']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
