"""هطول GPM IMERG من GES DISC عبر OPeNDAP: قراءة جزئية نصية لصندوق العراق فقط، بلا HDF5 ولا مكتبات خارجية.

الدور: دليل مستقل للهطول بتأخر نحو 14 ساعة (Late)، مقابل نحو شهرين ونصف لـ CHIRPS. يدخل ثقة إنذار الجفاف ولا يرفع المستوى.
- المناخ المرجعي: الشهري GPM_3IMERGM.07 (2001–2020). الشهر الجاري: اليومي GPM_3IMERGDL.07. لا خلط بين الإصدارين 07 و08.
- الرمز من ~/.earthdata_token (صلاحية 600) أو EARTHDATA_TOKEN، ويُرسل في Authorization: Bearer. لا يظهر في أي رسالة.

يحتاج تحققاً بأول طلب حقيقي (مكتوب في docs/CONTINUE.md): ترتيب الأبعاد [time][lon][lat]، وصيغة الإخراج النصي،
ووحدة المتغير (الشهري mm/hr متوسطاً، واليومي mm/day).
"""
import os
import re
from pathlib import Path

from . import net

BASE = "https://gpm1.gesdisc.eosdis.nasa.gov/opendap/GPM_L3"
MONTHLY, DAILY_LATE = "GPM_3IMERGM.07", "GPM_3IMERGDL.07"
UA = "IQ-AgEWS-imerg/0.1"
RES, LON0, LAT0 = 0.1, -179.95, -89.95            # شبكة IMERG: مراكز الخلايا
IRAQ_BBOX = (38.7, 28.9, 48.7, 37.4)              # west,south,east,north
ROW = re.compile(r"^\s*\w+(?:\.\w+)?\[(\d+)\]\[(\d+)\]\s*,\s*(.+)$")
NODATA_BELOW = -9000                              # IMERG يستخدم -9999.9 لغياب القيمة


class ImergError(RuntimeError):
    pass


def token(path=None):
    t = os.environ.get("EARTHDATA_TOKEN")
    if t:
        return t.strip()
    p = Path(path or Path.home() / ".earthdata_token")
    if not p.exists():
        return None
    if p.stat().st_mode & 0o077:
        raise ImergError(f"ملف الرمز يقرؤه غيرك. نفّذ: chmod 600 {p}")
    return p.read_text("utf-8").strip() or None


def index(lon, lat):
    return round((lon - LON0) / RES), round((lat - LAT0) / RES)


def bbox_slices(bbox=IRAQ_BBOX):
    (x0, y0), (x1, y1) = index(bbox[0], bbox[1]), index(bbox[2], bbox[3])
    return (x0, x1), (y0, y1)


def monthly_url(day, bbox=IRAQ_BBOX):
    (x0, x1), (y0, y1) = bbox_slices(bbox)
    f = f"3B-MO.MS.MRG.3IMERG.{day:%Y%m}01-S000000-E235959.{day:%m}.V07B.HDF5"
    return f"{BASE}/{MONTHLY}/{day:%Y}/{f}.ascii?precipitation[0:0][{x0}:{x1}][{y0}:{y1}]"


def daily_late_url(day, bbox=IRAQ_BBOX):
    (x0, x1), (y0, y1) = bbox_slices(bbox)
    f = f"3B-DAY-L.MS.MRG.3IMERG.{day:%Y%m%d}-S000000-E235959.V07B.nc4"
    return f"{BASE}/{DAILY_LATE}/{day:%Y}/{day:%m}/{f}.ascii?precipitation[0:0][{x0}:{x1}][{y0}:{y1}]"


def parse_ascii(text, bbox=IRAQ_BBOX):
    """{(lon_i, lat_i): قيمة} من إخراج OPeNDAP النصي. الصف: name[t][lon_i], v(lat0), v(lat0+1)، ..."""
    (x0, _), (y0, _) = bbox_slices(bbox)
    grid = {}
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        lon_i = int(m[2]) + x0 if int(m[2]) < x0 else int(m[2])          # بعض الخوادم ترقّم داخل المجتزأ من الصفر
        for k, v in enumerate(m[3].split(",")):
            try:
                val = float(v)
            except ValueError:
                continue
            grid[(lon_i, y0 + k)] = None if val < NODATA_BELOW else val
    if not grid:
        raise ImergError("إخراج OPeNDAP بلا قيم (هل الرمز مفوّض لتطبيق GES DISC؟)")
    return grid


def fetch(url, tok=None, opener=None):
    tok = tok or token()
    if not tok:
        raise ImergError("لا رمز Earthdata. يحفظه صاحب المشروع في ~/.earthdata_token (انظر docs/HANDOFF.md).")
    try:
        r = net.request(url, headers={"Authorization": f"Bearer {tok}"}, ua=UA, timeout=180, opener=opener)
    except net.HttpError as e:
        msg = str(e).replace(tok, "<TOKEN>")
        if e.code in (401, 403):
            msg += " — فوّض تطبيق NASA GESDISC DATA ARCHIVE في حساب Earthdata"
        raise ImergError(msg) from None
    if "<html" in r.text()[:500].lower():                               # تحويل إلى صفحة الدخول بدل البيانات
        raise ImergError("أعاد الخادم صفحة دخول لا بيانات: الرمز غير صالح أو غير مفوّض")
    return parse_ascii(r.text())


def cropland_mean(grid, points, min_valid=0.5):
    """متوسط قيم خلايا IMERG التي تقع فيها نقاط الأراضي الزراعية للمحافظة، أو None إن قلّت القيم الصالحة."""
    vals = [grid.get(index(x, y)) for x, y in points]
    ok = [v for v in vals if v is not None]
    return round(sum(ok) / len(ok), 3) if vals and len(ok) / len(vals) >= min_valid else None


def monthly_total_mm(rate_mm_hr, day):
    """الشهري V07 متوسط معدل بالملم/ساعة: المجموع = المعدل × ساعات الشهر."""
    import calendar
    return None if rate_mm_hr is None else round(rate_mm_hr * 24 * calendar.monthrange(day.year, day.month)[1], 1)


def pct_normal(recent_total, clim_totals):
    """نسبة مجموع الفترة إلى متوسط الفترة نفسها في المناخ المرجعي."""
    clim = [c for c in clim_totals if c is not None]
    if recent_total is None or len(clim) < 15:
        return None
    m = sum(clim) / len(clim)
    return round(100 * recent_total / m) if m > 1 else None

