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



# ------------------------------------------------------------------ التخزين والمؤشر
# data/cache/imerg.json: {"monthly": {gov: {YYYY-MM: mm}}, "daily": {gov: {YYYY-MM-DD: mm}}, "done_months": [...], "done_days": [...]}
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
CLIM = (2001, 2020)


def _load_store(cache):
    import json
    p = Path(cache) / "imerg.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {"monthly": {}, "daily": {}, "done_months": [], "done_days": []}


def _save_store(store, cache):
    import json
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / "imerg.tmp"
    tmp.write_text(json.dumps(store), "utf-8")
    tmp.replace(cache / "imerg.json")


def import_months(start, end, points, tok=None, opener=None, cache=None, log=print):
    """الشهري V07 لكل محافظة (متوسط الأراضي الزراعية)، يُستأنف ويُحفظ بعد كل شهر. points: {gov: [[x, y], ...]}."""
    from datetime import date as _d
    cache = cache or CACHE
    store, n = _load_store(cache), 0
    d = _d(start.year, start.month, 1)
    while d <= end:
        key = d.strftime("%Y-%m")
        if key not in store["done_months"]:
            grid = fetch(monthly_url(d), tok=tok, opener=opener)
            for g, pts in points.items():
                store["monthly"].setdefault(g, {})[key] = monthly_total_mm(cropland_mean(grid, pts), d)
            store["done_months"].append(key)
            _save_store(store, cache)
            n += 1
            log(f"  IMERG {key}")
        d = _d(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return n


def import_days(days, points, tok=None, opener=None, cache=None, log=print):
    """اليومي Late (ملم/يوم) للأيام المطلوبة، لكل محافظة. يتخطى ما جُلب سابقاً."""
    cache = cache or CACHE
    store, n = _load_store(cache), 0
    for d in days:
        key = d.isoformat()
        if key in store["done_days"]:
            continue
        grid = fetch(daily_late_url(d), tok=tok, opener=opener)
        for g, pts in points.items():
            store["daily"].setdefault(g, {})[key] = cropland_mean(grid, pts)
        store["done_days"].append(key)
        n += 1
    if n:
        store["done_days"] = sorted(store["done_days"])[-120:]       # الأيام الأقدم يغطيها الشهري
        _save_store(store, cache)
        log(f"  IMERG Late: {n} يوماً")
    return n


def pct_normal_90d(gov, today, cache=None):
    """هطول آخر ثلاثة أشهر كاملة إلى معدلها 2001–2020، مع الشهر الجاري من اليومي إن اكتمل. None عند النقص."""
    store = _load_store(cache or CACHE)
    m = store["monthly"].get(gov, {})
    months = []
    y, mo = today.year, today.month
    for _ in range(3):
        mo -= 1
        if mo == 0:
            y, mo = y - 1, 12
        months.append((y, mo))
    recent = [m.get(f"{y:04d}-{mo:02d}") for y, mo in months]
    if any(v is None for v in recent):
        return None
    clim = []
    for yy in range(CLIM[0], CLIM[1] + 1):                      # الأشهر الثلاثة نفسها في كل سنة مرجعية
        shift = yy - months[0][0]
        vals = [m.get(f"{y + shift:04d}-{mo:02d}") for y, mo in months]
        clim.append(sum(vals) if all(v is not None for v in vals) else None)
    return pct_normal(sum(recent), clim)
