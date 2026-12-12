"""نسبة الأراضي الزراعية تحت إجهاد نباتي في كل محافظة (VHI < 0.35)، من عينة نقاط ASIS الزراعية.

القيمة سياق ولا ترفع مستوى الإنذار: مصدرها أرشيف VHI نفسه الداخل في قواعد الجفاف، فليست دليلاً مستقلاً.
الإجهاد النباتي ليس ضرراً ولا فقداً في الغلة. لا تُحوَّل النسبة إلى مساحة: حدود المحافظات المستخدمة غير دقيقة
(docs/reports/2026-12-12-affected-cropland.md).
مقارنة الشهر بمثله في 1991–2020 ضرورية: جزء من الأرض يبدو مجهداً في كل سنة.
"""
import math

from . import cropmask

VHI_STRESS = 0.35
MIN_COVERAGE = 0.7     # أقل نسبة نقاط صالحة لقبول الشهر
MIN_YEARS = 20         # أقل عدد سنوات مرجعية للمقارنة
MAX_LAG_MONTHS = 2


def cropland():
    """{gov_id: عدد النقاط الزراعية في الشبكة}."""
    return {gid: len(p) for gid, p in (cropmask.load() or {}).items()}


def wilson(pct, n, z=1.96):
    """فاصل 95% لنسبة عينة بحجم n. النقاط المتجاورة مترابطة، فعدم اليقين الحقيقي أوسع."""
    p, d = pct / 100, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0, mid - half)), round(100 * min(1, mid + half))]


def context(asis_series, gid, today, base, n_points=None):
    """آخر شهر بتغطية كافية لا يتجاوز تاريخ اليوم، أو None. يلزم أرشيف الأراضي الزراعية (v2)."""
    s = asis_series or {}
    total = (n_points if n_points is not None else cropland()).get(gid)
    if s.get("method") != "cropland_mask_adm1" or not total:
        return None
    share, n = s.get("vhi_stress", {}).get(gid, {}), s.get("vhi_n", {}).get(gid, {})
    ok = {m: v for m, v in share.items() if n.get(m, 0) >= MIN_COVERAGE * total and m <= today.isoformat()[:7]}
    if not ok:
        return None
    last = max(ok)
    y, mo = map(int, last.split("-"))
    ref = sorted(v for m, v in ok.items() if m[5:] == last[5:] and base[0] <= int(m[:4]) <= base[1] and m != last)
    enough = len(ref) >= MIN_YEARS
    k = len(ref)
    return {"month": last, "pct": ok[last], "ci95": wilson(ok[last], n[last]), "points": n[last], "points_total": total,
            "usual_pct": round((ref[(k - 1) // 2] + ref[k // 2]) / 2, 1) if enough else None,
            "years_below_pct": round(100 * sum(v < ok[last] for v in ref) / k) if enough else None, "ref_years": k,
            "stale": (today.year - y) * 12 + today.month - mo > MAX_LAG_MONTHS}
