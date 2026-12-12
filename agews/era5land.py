"""تحويل سلاسل ERA5-Land الساعية من CDS إلى سلسلة يومية بصيغة أرشيف المنظومة.

المدخل: ملفات CSV من reanalysis-era5-land-timeseries (عمود valid_time بتوقيت UTC، وعمود المتغير).
المخرج: {time, precipitation_sum, et0_fao_evapotranspiration, temperature_2m_max, temperature_2m_min,
         soil_moisture_0_to_7cm_mean, soil_moisture_7_to_28cm_mean, relative_humidity_2m_min}
بالأسماء نفسها التي يستخدمها أرشيف Open-Meteo، حتى لا تتغير المؤشرات.

قواعد:
- اليوم بتوقيت بغداد (UTC+3)، مثل السلسلة الحالية.
- اليوم الناقص (أقل من 24 ساعة) قيمته None: لا استكمال.
- الهطول "de-accumulated" قد يحمل قيماً سالبة صغيرة جداً من الترميز العددي؛ تُصفَّر.
- ET0 بمعادلة FAO-56 Penman-Monteith اليومية (Allen et al. 1998، المعادلة 6)، G = 0.
"""
import csv
import io
import math
from datetime import datetime, timedelta

LOCAL_OFFSET_H = 3  # Asia/Baghdad، بلا توقيت صيفي منذ 2008؛ قبلها فرق ساعة واحدة صيفاً لا يغير المجاميع الشهرية جوهرياً

COLUMNS = {"tp", "t2m", "d2m", "sp", "ssrd", "u10", "v10", "swvl1", "swvl2"}
VARIABLES = ["total_precipitation", "2m_temperature", "2m_dewpoint_temperature", "surface_pressure",
             "surface_solar_radiation_downwards", "10m_u_component_of_wind", "10m_v_component_of_wind",
             "volumetric_soil_water_level_1", "volumetric_soil_water_level_2"]


def parse_csvs(texts):
    """[(name, text)] → {local_date: {var: [24 قيمة أو أقل]}}"""
    days = {}
    for _, text in texts:
        rows = csv.DictReader(io.StringIO(text))
        # CDS يجمع أحياناً متغيرين في ملف واحد (u10,v10 / d2m,t2m / sp,tp / swvl1,swvl2)
        cols = [c for c in rows.fieldnames or [] if c in COLUMNS]
        if not cols:
            continue
        for r in rows:
            day = None
            for var in cols:
                v = r.get(var)
                if v in (None, "", "nan", "NaN"):
                    continue
                if day is None:
                    t = datetime.fromisoformat(r["valid_time"]) + timedelta(hours=LOCAL_OFFSET_H)
                    day = days.setdefault(t.date().isoformat(), {})
                day.setdefault(var, []).append(float(v))
    return days


def _es(t):
    """ضغط البخار المشبع (kPa) عند t (°C)."""
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


def ra_mj(lat_deg, doy):
    """الإشعاع خارج الغلاف الجوي اليومي (MJ/m²/day)، FAO-56 المعادلة 21."""
    phi = math.radians(lat_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi * doy / 365)
    delta = 0.409 * math.sin(2 * math.pi * doy / 365 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(delta))))
    return 24 * 60 / math.pi * 0.0820 * dr * (ws * math.sin(phi) * math.sin(delta)
                                               + math.cos(phi) * math.cos(delta) * math.sin(ws))


def et0_fao56(tmax, tmin, ea, u2, rs, p_kpa, lat_deg, doy):
    """ET0 اليومي (mm/day). rs بـMJ/m²/day، p بـkPa، u2 عند 2 م بـm/s."""
    tmean = (tmax + tmin) / 2
    es = (_es(tmax) + _es(tmin)) / 2
    delta = 4098 * _es(tmean) / (tmean + 237.3) ** 2
    gamma = 0.000665 * p_kpa
    ra = ra_mj(lat_deg, doy)
    z = (293 - 293 * (p_kpa / 101.3) ** (1 / 5.26)) / 0.0065  # الارتفاع من الضغط، المعادلة 7 معكوسة
    rso = (0.75 + 2e-5 * z) * ra
    rns = 0.77 * rs
    ratio = min(rs / rso, 1.0) if rso > 0 else 0.0
    rnl = 4.903e-9 * ((tmax + 273.16) ** 4 + (tmin + 273.16) ** 4) / 2 * (0.34 - 0.14 * math.sqrt(max(ea, 0))) \
        * (1.35 * ratio - 0.35)
    rn = rns - rnl
    num = 0.408 * delta * rn + gamma * 900 / (tmean + 273) * u2 * (es - ea)
    return max(num / (delta + gamma * (1 + 0.34 * u2)), 0.0)


def daily(days, lat):
    """{date: {var: hourly}} → سلسلة يومية بصيغة الأرشيف."""
    out = {k: [] for k in ("time", "precipitation_sum", "et0_fao_evapotranspiration", "temperature_2m_max",
                           "temperature_2m_min", "soil_moisture_0_to_7cm_mean", "soil_moisture_7_to_28cm_mean",
                           "relative_humidity_2m_min")}
    for d in sorted(days):
        h = days[d]
        full = {k: v for k, v in h.items() if len(v) == 24}
        out["time"].append(d)
        tp = full.get("tp")
        out["precipitation_sum"].append(round(sum(max(x, 0.0) for x in tp) * 1000, 2) if tp else None)
        t = full.get("t2m")
        tmax = max(t) - 273.15 if t else None
        tmin = min(t) - 273.15 if t else None
        out["temperature_2m_max"].append(round(tmax, 2) if t else None)
        out["temperature_2m_min"].append(round(tmin, 2) if t else None)
        # الرطوبة النسبية الساعية = es(نقطة الندى) ÷ es(الحرارة)؛ الصغرى اليومية للمؤشر THI (مثل التوقع)
        if t and full.get("d2m"):
            rh = [min(100.0, 100 * _es(d - 273.15) / _es(x - 273.15)) for x, d in zip(t, full["d2m"])]
            out["relative_humidity_2m_min"].append(round(min(rh), 1))
        else:
            out["relative_humidity_2m_min"].append(None)
        for col, key in (("swvl1", "soil_moisture_0_to_7cm_mean"), ("swvl2", "soil_moisture_7_to_28cm_mean")):
            s = full.get(col)
            out[key].append(round(sum(s) / 24, 4) if s else None)
        need = ("t2m", "d2m", "sp", "ssrd", "u10", "v10")
        if all(k in full for k in need):
            ea = sum(_es(x - 273.15) for x in full["d2m"]) / 24
            u10 = sum(math.hypot(a, b) for a, b in zip(full["u10"], full["v10"])) / 24
            u2 = u10 * 4.87 / math.log(67.8 * 10 - 5.42)  # FAO-56 المعادلة 47
            rs = sum(max(x, 0.0) for x in full["ssrd"]) / 1e6  # J/m² → MJ/m²
            p = sum(full["sp"]) / 24 / 1000  # Pa → kPa
            doy = datetime.fromisoformat(d).timetuple().tm_yday
            out["et0_fao_evapotranspiration"].append(round(et0_fao56(tmax, tmin, ea, u2, rs, p, lat, doy), 2))
        else:
            out["et0_fao_evapotranspiration"].append(None)
    return out
