"""هل يصف الإنذار ضرراً؟ مقارنة مواسم الجفاف بغلة القمح والشعير، والإنذارات بسجل أضرار.

الغلة الوطنية: FAO عبر Our World in Data. رقم واحد للعراق كله، ومنه مساحات مروية، ويتأثر بالحرب والأسعار
والأصناف، فالارتباط به دليل جزئي لا تحقق من الأثر. غلة المحافظات وسجل الأضرار من الوزارة حين يتوفران:
inputs/yields.csv وinputs/impact_events.csv (القالبان في inputs/).
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

HALF = 5                # نصف نافذة الاتجاه بالسنوات (وسيط متحرك)
BLOCK_YEARS = 3
BOOT = 2000
MAX_YIELD = 15          # طن/هكتار: ما فوقها خطأ وحدة في القمح والشعير


def anomalies(y):
    """انحراف الغلة عن وسيطها المتحرك (11 سنة، وأقصر عند الطرفين) بالمئة.

    إذا كان الوسيط صفراً فالانحراف بالمئة غير معرّف، فتُترك السنة دون قيمة ولا تدخل المقارنة.
    """
    out = {}
    for t, v in y.items():
        w = sorted(y[k] for k in range(t - HALF, t + HALF + 1) if k in y)
        m = (w[(len(w) - 1) // 2] + w[len(w) // 2]) / 2
        if m == 0:
            continue
        out[t] = round(100 * (v - m) / m, 1)
    return out


def _ranks(x):
    order = sorted(range(len(x)), key=x.__getitem__)
    r, i = [0.0] * len(x), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in order[i:j + 1]:
            r[k] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b):
    a, b = _ranks(a), _ranks(b)
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa, sb = sum((x - ma) ** 2 for x in a), sum((x - mb) ** 2 for x in b)
    return round(sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) ** 0.5, 2) if sa and sb else None


def drought_share(levels, at=2, only=None):
    """{سنة الحصاد: نسبة المحافظات التي بلغ موسمها المستوى}. الموسم 2007-08 يُحصد في 2008."""
    by = {}
    for g, s in levels.items():
        if only is None or g in only:
            for season, lv in s.items():
                by.setdefault(int(season[:4]) + 1, []).append(lv >= at)
    return {y: round(sum(v) / len(v), 2) for y, v in sorted(by.items())}


def compare(share, anomaly):
    """ارتباط الرتب بين اتساع الجفاف وانحراف الغلة، بفاصل 95% من كتل من 3 سنوات."""
    ys = sorted(set(share) & set(anomaly))
    a, b = [share[y] for y in ys], [anomaly[y] for y in ys]
    blocks = [list(range(i, i + BLOCK_YEARS)) for i in range(len(ys) - BLOCK_YEARS + 1)]
    rng, boot = random.Random(1), []
    for _ in range(BOOT if len(ys) >= 10 else 0):
        idx = [i for b_ in rng.choices(blocks, k=len(ys) // BLOCK_YEARS + 1) for i in b_][:len(ys)]
        r = spearman([a[i] for i in idx], [b[i] for i in idx])
        if r is not None:
            boot.append(r)
    boot.sort()
    dry = [anomaly[y] for y in ys if share[y] >= 0.5]
    wet = [anomaly[y] for y in ys if share[y] < 0.5]
    mean = lambda v: round(sum(v) / len(v), 1) if v else None  # noqa: E731
    return {"n": len(ys), "years": [ys[0], ys[-1]] if ys else None, "rho": spearman(a, b) if len(ys) >= 10 else None,
            "ci": [boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot))]] if boot else None,
            "widespread_drought": {"years": len(dry), "mean_anomaly_pct": mean(dry), "below_trend": sum(x < 0 for x in dry)},
            "other": {"years": len(wet), "mean_anomaly_pct": mean(wet), "below_trend": sum(x < 0 for x in wet)}}


def load_yields(path, gov_ids):
    """({(محافظة، محصول): {سنة الحصاد: طن/هكتار}}، الأسطر المرفوضة)."""
    out, bad = {}, []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            try:
                y, area, prod = int(r["harvest_year"]), float(r["area_ha"]), float(r["production_t"])
                v = prod / area if area > 0 else -1
                if r["governorate_id"] not in gov_ids or not r["crop"] or not r["source"] or not 0 <= v <= MAX_YIELD:
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                bad.append(n)
                continue
            out.setdefault((r["governorate_id"], r["crop"]), {})[y] = round(v, 3)
    return out, bad


def load_events(path, gov_ids, hazards):
    out, bad = [], []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            try:
                if r["governorate_id"] not in gov_ids or r["hazard"] not in hazards or not r["source"] \
                        or date.fromisoformat(r["start"]) > date.fromisoformat(r["end"]):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                bad.append(n)
                continue
            out.append(r)
    return out, bad


def events_warned(events, levels, lead_days=7, at=2):
    """كم ضرراً مسجلاً سبقه أو رافقه مستوى "إنذار"؟ لا يُحسب إنذار كاذب: غياب السجل ليس غياباً للضرر."""
    out = {}
    for e in events:
        c = out.setdefault(e["hazard"], {"events": 0, "warned": 0, "no_data": 0})
        a, b = date.fromisoformat(e["start"]) - timedelta(days=lead_days), e["end"]
        seen = [v for d, v in levels.get(e["hazard"], {}).get(e["governorate_id"], {}).items() if a.isoformat() <= d <= b]
        if not seen:
            c["no_data"] += 1
            continue
        c["events"] += 1
        c["warned"] += max(seen) >= at
    return out
