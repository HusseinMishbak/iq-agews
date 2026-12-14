"""هطول GPM IMERG من GES DISC عبر OPeNDAP: قراءة جزئية نصية لصندوق العراق فقط، بلا HDF5 ولا مكتبات خارجية.

الدور: دليل مستقل عن ERA5-Land يدخل ثقة إنذار الجفاف ولا يرفع المستوى.
- المناخ المرجعي: الشهري النهائي GPM_3IMERGM.07 (2001–2020). آخر شهر منه أيلول 2025 (فُحص في 2026-12-12).
- الأشهر الحديثة: اليومي GPM_3IMERGDL.07 (Late)، بعد ضربه في نسبة النهائي إلى Late في آخر 12 شهراً مشتركة.
- لا خلط بين الإصدارين 07 و08.
- الرمز من ~/.earthdata_token (صلاحية 600) أو EARTHDATA_TOKEN، ويُرسل في Authorization: Bearer. لا يظهر في أي رسالة.

تحقّق من الخادم (2026-12-12): الأبعاد [time][lon][lat]، والوحدة mm/hr شهرياً وmm/day يومياً، والإحداثيات مطابقة.
"""
import base64
import calendar
import json
import os
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

from . import cropmask, net

BASE = "https://gpm1.gesdisc.eosdis.nasa.gov/opendap/GPM_L3"
MONTHLY, DAILY_LATE = "GPM_3IMERGM.07", "GPM_3IMERGDL.07"
UA = "IQ-AgEWS-imerg/0.1"
RES, LON0, LAT0 = 0.1, -179.95, -89.95            # شبكة IMERG: مراكز الخلايا
IRAQ_BBOX = (38.7, 28.9, 48.7, 37.4)              # west,south,east,north
ROW = re.compile(r"^\s*\w+(?:\.\w+)?\[(\d+)\]\[(\d+)\]\s*,\s*(.+)$")
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
CLIM = (2001, 2020)
OVERLAP = 12                                      # أشهر يُجلب لها النهائي وLate معاً لقياس الفرق بينهما
MIN_DAYS = 0.9                                    # أقل نسبة أيام صالحة لاعتماد مجموع شهر من اليومي
ROW_COORD = re.compile(r"^\s*[\w.]+\[[\w.]*time=[^\]]+\]\[[\w.]*lon=(-?[\d.]+)\]\s*,\s*(.+)$")      # اليومي nc4 يكتب الإحداثيات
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


def token_expiry(tok=None):
    """تاريخ انتهاء رمز Earthdata من حقل exp في JWT، أو None إن تعذّرت قراءته. لا يُطبع الرمز."""
    tok = tok or token()
    try:
        part = tok.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return datetime.fromtimestamp(int(claims["exp"]), timezone.utc).astimezone().date()
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


def index(lon, lat):
    return round((lon - LON0) / RES), round((lat - LAT0) / RES)


def bbox_slices(bbox=IRAQ_BBOX):
    (x0, y0), (x1, y1) = index(bbox[0], bbox[1]), index(bbox[2], bbox[3])
    return (x0, x1), (y0, y1)


def catalog(product, folder, opener=None, sleep=time.sleep):
    """{مفتاح: اسم الملف} من فهرس المجلد العام (بلا رمز). الاسم يتغير مع الإصدار (V07B ثم V07C في 2026)، فلا يُفترض.
    المفتاح YYYY-MM للشهري وYYYY-MM-DD لليومي. مجلد لم يُنشأ بعد: فارغ."""
    try:
        r = net.with_retry(lambda: net.request(f"{BASE}/{product}/{folder}/contents.html", ua=UA, opener=opener), sleep=sleep)
    except net.HttpError as e:
        if e.code == 404:
            return {}
        raise ImergError(f"فهرس IMERG: {e}") from None
    out = {}
    for f, y, m, d in re.findall(r"(3B-(?:MO|DAY-L)\.MS\.MRG\.3IMERG\.(\d{4})(\d{2})(\d{2})-[\w.-]+?V07[A-Z]\.(?:HDF5|nc4))(?![\w.])", r.text()):
        out[f"{y}-{m}" if product == MONTHLY else f"{y}-{m}-{d}"] = f
    return out


def data_url(product, folder, name, bbox=IRAQ_BBOX):
    (x0, x1), (y0, y1) = bbox_slices(bbox)
    return f"{BASE}/{product}/{folder}/{name}.ascii?precipitation%5B0:0%5D%5B{x0}:{x1}%5D%5B{y0}:{y1}%5D"


def parse_ascii(text, bbox=IRAQ_BBOX):
    """{(lon_i, lat_i): قيمة} من إخراج OPeNDAP النصي. الصف: name[t][lon_i], v(lat0), v(lat0+1)، ..."""
    (x0, _), (y0, _) = bbox_slices(bbox)
    grid = {}
    for line in text.splitlines():
        if m := ROW.match(line):                                          # الشهري HDF5 يرقّم داخل المجتزأ من الصفر
            lon_i, vals = int(m[2]) + x0 if int(m[2]) < x0 else int(m[2]), m[3]
        elif m := ROW_COORD.match(line):
            lon_i, vals = round((float(m[1]) - LON0) / RES), m[2]
        else:
            continue
        for k, v in enumerate(vals.split(",")):
            try:
                val = float(v)
            except ValueError:
                continue
            grid[(lon_i, y0 + k)] = None if val < NODATA_BELOW else val
    if not grid:
        raise ImergError("إخراج OPeNDAP بلا قيم (هل الرمز مفوّض لتطبيق GES DISC؟)")
    return grid


def fetch(url, tok=None, opener=None, sleep=time.sleep):
    tok = tok or token()
    if not tok:
        raise ImergError("لا رمز Earthdata. يحفظه صاحب المشروع في ~/.earthdata_token (انظر docs/HANDOFF.md).")
    try:
        r = net.with_retry(lambda: net.request(url, headers={"Authorization": f"Bearer {tok}"}, ua=UA, timeout=180, opener=opener), sleep=sleep)
    except net.HttpError as e:
        msg = str(e).replace(tok, "<TOKEN>")
        if e.code in (401, 403):
            msg = f"HTTP {e.code}: رفض GES DISC الرمز. قد يكون منتهياً، أو لم يُفوَّض تطبيق NASA GESDISC DATA ARCHIVE في حساب Earthdata"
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
    return None if rate_mm_hr is None else round(rate_mm_hr * 24 * calendar.monthrange(day.year, day.month)[1], 1)


# ------------------------------------------------------------------ التخزين
# data/cache/imerg.json: {"monthly": {gov: {YYYY-MM: mm}}, "daily": {gov: {YYYY-MM-DD: mm}}, "done_months": [...], "done_days": [...]}

def _load_store(cache=None):
    p = Path(cache or CACHE) / "imerg.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {"monthly": {}, "daily": {}, "done_months": [], "done_days": []}


def _save_store(store, cache=None):
    cache = Path(cache or CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / "imerg.tmp"
    tmp.write_text(json.dumps(store), "utf-8")
    tmp.replace(cache / "imerg.json")


def _shift(key, k):
    n = int(key[:4]) * 12 + int(key[5:7]) - 1 + k
    return f"{n // 12:04d}-{n % 12 + 1:02d}"


def _days(key):
    return calendar.monthrange(int(key[:4]), int(key[5:7]))[1]


def import_all(today, points, tok=None, opener=None, cache=None, log=print, sleep=time.sleep, pause=0.2):
    """الشهري النهائي منذ 2001، ثم اليومي Late لسنة التداخل ولآخر ثلاثة أشهر كاملة والشهر الجاري. يُستأنف.

    يتوقف عند أول فشل بعد حفظ ما جُلب: فشل التوثيق يتكرر لكل ملف، فلا معنى لمئات الطلبات."""
    store = _load_store(cache)
    if store["done_months"] and cropmask.outdated("imerg", Path(cache or CACHE)):
        log("  IMERG: تغيّرت النقاط الزراعية، يُعاد السجل كاملاً")
        store = {"monthly": {}, "daily": {}, "done_months": [], "done_days": []}
    counts = {"months": 0, "days": 0}

    def take(product, folder, name, key, part, done, value):
        grid = fetch(data_url(product, folder, name), tok=tok, opener=opener, sleep=sleep)
        for g, pts in points.items():
            store[part].setdefault(g, {})[key] = value(cropland_mean(grid, pts))
        store[done].append(key)
        if not store["done_months"][1:] and not store["done_days"]:
            _save_store(store, cache)          # قبل الوسم: انقطاع بينهما لا يترك بيانات قديمة موسومة بالنقاط الجديدة
            cropmask.stamp("imerg", points, Path(cache or CACHE))
        n = counts["months" if part == "monthly" else "days"] = counts["months" if part == "monthly" else "days"] + 1
        if n % 12 == 0:
            _save_store(store, cache)
            log(f"  IMERG {key}")
        sleep(pause)
    try:
        for y in range(CLIM[0], today.year + 1):
            have = [m for m in store["done_months"] if m[:4] == str(y)]
            if len(have) < 12:
                for key, name in sorted(catalog(MONTHLY, y, opener, sleep).items()):
                    if key not in have:
                        take(MONTHLY, y, name, key, "monthly", "done_months", lambda v, k=key: monthly_total_mm(v, date(int(k[:4]), int(k[5:7]), 1)))
        if not store["done_months"]:
            raise ImergError("لا ملفات شهرية في فهرس GES DISC")
        cur, last = today.strftime("%Y-%m"), max(store["done_months"])
        want = sorted({_shift(last, -k) for k in range(OVERLAP)} | {_shift(cur, -k) for k in range(4)})
        for m in want:
            have = {d for d in store["done_days"] if d[:7] == m}
            if len(have) < _days(m):
                for key, name in sorted(catalog(DAILY_LATE, f"{m[:4]}/{m[5:]}", opener, sleep).items()):
                    if key not in have:
                        take(DAILY_LATE, f"{m[:4]}/{m[5:]}", name, key, "daily", "done_days", lambda v: v)
        store["done_days"] = sorted(d for d in store["done_days"] if d[:7] in want)
        store["daily"] = {g: {d: v for d, v in s.items() if d[:7] in want} for g, s in store["daily"].items()}
    finally:
        _save_store(store, cache)
    return {**counts, "last_final": max(store["done_months"]), "last_day": max(store["done_days"], default=None)}


# ------------------------------------------------------------------ المؤشر

def series(cache=None):
    """{gov: {"final": {شهر: ملم}, "late": {شهر: ملم}, "factor": f}}.

    factor: النهائي ÷ Late في الأشهر المشتركة. Late بلا معايرة شهرية بالمحطات، فمقارنته بمناخ النهائي بلا تصحيح
    تعطي عجزاً أو فائضاً وهمياً. بلا تداخل كافٍ أو بفرق يتجاوز الضعف: None ولا يُستخدم المصدر."""
    store, out = _load_store(cache), {}
    old = cropmask.outdated("imerg", Path(cache or CACHE)) if store["done_months"] else set()
    for g, final in store["monthly"].items():
        if g in old:
            continue
        by = {}
        for d, v in store["daily"].get(g, {}).items():
            if v is not None:
                by.setdefault(d[:7], []).append(v)
        late = {m: round(sum(v) / len(v) * _days(m), 1) for m, v in by.items() if len(v) >= MIN_DAYS * _days(m)}
        both = [m for m in late if final.get(m) is not None]
        a, b = sum(final[m] for m in both), sum(late[m] for m in both)
        f = a / b if len(both) >= 8 and b >= 30 else None
        out[g] = {"final": final, "late": late, "factor": round(f, 2) if f and 0.5 <= f <= 2 else None}
    return out


def context(s, month, min_clim_mm=10):
    """هطول ثلاثة أشهر تنتهي بشهر إشارة الجفاف، نسبةً إلى معدلها 2001–2020. None عند نقص أي شهر أو في الموسم الجاف."""
    if not s:
        return None
    win, total, raw = [_shift(month, -k) for k in (2, 1, 0)], 0, 0
    used_late = False
    for m in win:
        v = s["final"].get(m)
        if v is None:
            if s["late"].get(m) is None or s["factor"] is None:
                return None
            raw += s["late"][m]
            v, used_late = s["late"][m] * s["factor"], True
        else:
            raw += v
        total += v
    clim = []
    for y in range(CLIM[0], CLIM[1] + 1):
        v = [s["final"].get(_shift(m, 12 * (y - int(month[:4])))) for m in win]
        if None not in v:
            clim.append(sum(v))
    if len(clim) < 15 or sum(clim) / len(clim) < min_clim_mm:
        return None
    normal = sum(clim) / len(clim)
    return {"month": month, "pct_normal": round(100 * total / normal), "pct_uncorrected": round(100 * raw / normal), "total_mm": round(total, 1), "normal_mm": round(normal, 1),
            "late": used_late, "factor": s["factor"]}
