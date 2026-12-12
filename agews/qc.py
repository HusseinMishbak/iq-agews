"""ضبط جودة آلي للسلاسل المسحوبة قبل تخزينها.

القيم خارج المدى الفيزيائي تُستبدل بـ None وتُعدّ في التقرير. لا تُصحَّح ولا تُستكمل:
القيمة المفقودة تبقى مفقودة، والمؤشرات تتعامل مع النقص صراحة.
"""

# مدى فيزيائي واسع: الغرض كشف الأخطاء الواضحة (وحدات، nodata، تلف)، لا الحكم على الظواهر المتطرفة
RANGES = {
    "precipitation_sum": (0, 500),            # mm/day
    "et0_fao_evapotranspiration": (0, 25),     # mm/day
    "temperature_2m_max": (-30, 60),           # °C
    "temperature_2m_min": (-40, 50),           # °C
    "relative_humidity_2m_min": (0, 100),      # %
    "soil_moisture_0_to_7cm_mean": (0, 0.8),   # m³/m³
    "river_discharge": (0, 50000),             # m³/s
    "dust": (0, 50000),                        # μg/m³
    "precipitation_mean": (0, 2000),           # mm/month
}
NODATA = (-999, -999.0, -9999, -9999.0)


def check_time(times):
    """الزمن يجب أن يكون تصاعدياً بلا تكرار."""
    issues = []
    dup = len(times) - len(set(times))
    if dup:
        issues.append(f"{dup} طابع زمني مكرر")
    if any(b <= a for a, b in zip(times, times[1:])):
        issues.append("الزمن غير مرتب تصاعدياً")
    return issues


def clean(block):
    """يعيد (نسخة منظفة، تقرير). block بصيغة Open-Meteo: {time: [...], var: [...]}."""
    out = {"time": list(block.get("time", []))}
    report = {"time_issues": check_time(out["time"]), "variables": {}}
    for var, vals in block.items():
        if var == "time" or not isinstance(vals, list):
            continue
        lo, hi = RANGES.get(var, (None, None))
        cleaned, bad, nod = [], [], 0
        for t, v in zip(out["time"], vals):
            if v in NODATA:
                nod += 1
                cleaned.append(None)
            elif v is not None and lo is not None and not (lo <= v <= hi):
                bad.append({"t": t, "v": v})
                cleaned.append(None)
            else:
                cleaned.append(v)
        out[var] = cleaned
        n = len(cleaned)
        report["variables"][var] = {
            "n": n,
            "missing": sum(1 for v in cleaned if v is None),
            "out_of_range": len(bad),
            "nodata": nod,
            "examples": bad[:3],
        }
    return out, report


def summary_ok(report, max_missing=0.2):
    """True إن لم توجد مشكلات زمنية ولا قيم خارج المدى ولا نقص كبير."""
    if report["time_issues"]:
        return False
    for v in report["variables"].values():
        if v["out_of_range"] or (v["n"] and v["missing"] / v["n"] > max_missing):
            return False
    return True
