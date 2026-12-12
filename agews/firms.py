"""الحرائق الزراعية من NASA FIRMS (كشوف VIIRS للنقاط الحرارية). رصد بالأقمار الصناعية، لا توقع.

الطلب: /api/area/csv/[MAP_KEY]/[SOURCE]/[west,south,east,north]/[DAY_RANGE]/[DATE]، وDAY_RANGE من 1 إلى 5.
المفتاح من ~/.firms_map_key أو FIRMS_MAP_KEY. لا يظهر في أي رسالة أو سجل أو رابط مخزن.

التصفية قبل أن يُعد الكشف حريقاً زراعياً:
1. الثقة: confidence = n (اسمية) أو h (عالية). المنخفضة تُستبعد.
2. داخل حدود المحافظة (config/boundaries/irq_adm1.geojson).
3. داخل خلية أرض زراعية (config/asis_cropland_points.json، الخطوة نفسها لكل محافظة).
4. ليس مصدراً ثابتاً: في البصرة وكركوك وميسان حقول نفط بشعلات غاز دائمة. خلية 0.01° تتكرر فيها الكشوف
   في أيام كثيرة من الأرشيف تُعد ثابتة وتُستبعد، وكذلك ما يصنّفه أرشيف SP بنوع غير "حريق نباتي" (type ≠ 0).
"""
import csv
import io
import json
import os
from datetime import date, timedelta
from pathlib import Path

from . import cropmask, net

API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
AVAILABILITY = "https://firms.modaps.eosdis.nasa.gov/api/data_availability/csv"
IRAQ_BBOX = (38.7, 28.9, 48.7, 37.4)              # west,south,east,north مع هامش صغير حول الحدود
NRT_SOURCES = ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")
SP_SOURCES = ("VIIRS_SNPP_SP", "VIIRS_NOAA20_SP", "VIIRS_NOAA21_SP")
MAX_DAYS = 5
UA = "IQ-AgEWS-firms/0.1"
KEEP_CONFIDENCE = {"n", "h", "nominal", "high"}
STATIC_CELL = 0.01                                   # درجة
STATIC_MIN_DAYS = 30                                 # أيام كشف في السنة تجعل الخلية مصدراً ثابتاً


class FirmsError(RuntimeError):
    pass


def map_key(path=None):
    """المفتاح من متغير البيئة أو الملف (صلاحية 600). None إن لم يُحفظ."""
    k = os.environ.get("FIRMS_MAP_KEY")
    if k:
        return k.strip()
    p = Path(path or Path.home() / ".firms_map_key")
    if not p.exists():
        return None
    if p.stat().st_mode & 0o077:
        raise FirmsError(f"ملف المفتاح يقرؤه غيرك. نفّذ: chmod 600 {p}")
    return p.read_text("utf-8").strip() or None


def _hide(text, key):
    return str(text).replace(key, "<MAP_KEY>") if key else str(text)


def fetch(source, day_range=1, day=None, key=None, opener=None, bbox=IRAQ_BBOX):
    """قائمة صفوف CSV كما أعادها FIRMS. أي خطأ يُرفع FirmsError بلا المفتاح."""
    key = key or map_key()
    if not key:
        raise FirmsError("لا مفتاح FIRMS. يحفظه صاحب المشروع في ~/.firms_map_key (انظر docs/HANDOFF.md).")
    if not 1 <= day_range <= MAX_DAYS:
        raise FirmsError(f"DAY_RANGE من 1 إلى {MAX_DAYS}")
    url = f"{API}/{key}/{source}/{','.join(str(v) for v in bbox)}/{day_range}" + (f"/{day.isoformat()}" if day else "")
    try:
        r = net.with_retry(lambda: net.request(url, ua=UA, timeout=120, opener=opener))
    except net.HttpError as e:
        raise FirmsError(_hide(e, key)) from None
    text = r.text().strip()
    if not text.lower().startswith("latitude"):     # FIRMS يعيد نص خطأ بحالة 200 أحياناً (مفتاح غير صالح، حد)
        raise FirmsError(f"استجابة FIRMS ليست بيانات: {_hide(text[:160], key)}")
    return list(csv.DictReader(io.StringIO(text)))


def availability(key=None, opener=None):
    """{المصدر: (أول يوم، آخر يوم)} كما يعلنه FIRMS. أرشيف SP يتأخر أشهراً، والطلب خارج مداه يعيد صفراً بلا خطأ."""
    key = key or map_key()
    if not key:
        raise FirmsError("لا مفتاح FIRMS. يحفظه صاحب المشروع في ~/.firms_map_key (انظر docs/HANDOFF.md).")
    try:
        text = net.with_retry(lambda: net.request(f"{AVAILABILITY}/{key}/ALL", ua=UA, timeout=60, opener=opener)).text().strip()
    except net.HttpError as e:
        raise FirmsError(_hide(e, key)) from None
    if not text.startswith("data_id"):
        raise FirmsError(f"استجابة FIRMS ليست بيانات: {_hide(text[:160], key)}")
    return {r["data_id"]: (date.fromisoformat(r["min_date"]), date.fromisoformat(r["max_date"])) for r in csv.DictReader(io.StringIO(text))}


def fetch_range(source, start, end, key=None, opener=None):
    """كل الصفوف بين تاريخين (شاملين)، على دفعات من 5 أيام."""
    out, d = [], start
    while d <= end:
        n = min(MAX_DAYS, (end - d).days + 1)
        out += fetch(source, n, d, key=key, opener=opener)
        d += timedelta(days=n)
    return out


# ------------------------------------------------------------------ التصفية

def _cell(x, y, step=STATIC_CELL):
    return (round(x / step), round(y / step))


def static_cells(rows, min_days=STATIC_MIN_DAYS):
    """خلايا 0.01° تتكرر فيها الكشوف في أيام كثيرة (شعلات غاز، مصانع)، أو يصنّفها أرشيف SP غير نباتية."""
    days, other = {}, set()
    for r in rows:
        try:
            c = _cell(float(r["longitude"]), float(r["latitude"]))
        except (KeyError, ValueError):
            continue
        days.setdefault(c, set()).add(r.get("acq_date"))
        if str(r.get("type", "0")).strip() not in ("", "0"):
            other.add(c)
    return {c for c, ds in days.items() if len(ds) >= min_days} | other


class Area:
    """حدود المحافظات وخلايا أراضيها الزراعية."""

    def __init__(self, boundaries=None, cropland=None, steps=None):
        """cropland: {gov: [[x, y], ...]}، steps: {gov: خطوة الشبكة}. الافتراضي من ملفات config."""
        self.bounds = boundaries if boundaries is not None else cropmask.load_boundaries()
        if cropland is None:
            raw = json.loads(cropmask.POINTS.read_text("utf-8"))["governorates"]
            cropland = {g: v["points"] for g, v in raw.items()}
            steps = steps or {g: v.get("step", 0.1) for g, v in raw.items()}
        self.steps = steps or {}
        self.crop = {g: {_cell(x, y, self.steps.get(g, 0.1)) for x, y in ps} for g, ps in cropland.items()}

    def governorate(self, x, y):
        for g, mp in self.bounds.items():
            if cropmask.contains(mp, x, y):
                return g
        return None

    def is_cropland(self, g, x, y):
        return _cell(x, y, self.steps.get(g, 0.1)) in self.crop.get(g, set())


def agricultural(rows, area, static=frozenset()):
    """{gov_id: [كشوف زراعية]} بعد التصفية الرباعية، و{سبب: عدد} لما استُبعد."""
    out, dropped = {}, {"confidence": 0, "outside": 0, "not_cropland": 0, "static": 0, "invalid": 0}
    for r in rows:
        try:
            x, y = float(r["longitude"]), float(r["latitude"])
            frp = float(r.get("frp") or 0)
        except (KeyError, ValueError):
            dropped["invalid"] += 1
            continue
        if str(r.get("confidence", "")).strip().lower() not in KEEP_CONFIDENCE:
            dropped["confidence"] += 1
            continue
        if _cell(x, y) in static or str(r.get("type", "0")).strip() not in ("", "0"):
            dropped["static"] += 1
            continue
        g = area.governorate(x, y)
        if not g:
            dropped["outside"] += 1
            continue
        if not area.is_cropland(g, x, y):
            dropped["not_cropland"] += 1
            continue
        out.setdefault(g, []).append({"lat": y, "lon": x, "frp": frp, "date": r.get("acq_date"), "time": r.get("acq_time"),
                                      "satellite": r.get("satellite"), "confidence": r.get("confidence")})
    return out, dropped


def indicators(detections, today, hours=72):
    """عدد الكشوف ومجموع القدرة الإشعاعية في آخر 72 ساعة (بالأيام الكاملة حتى اليوم)."""
    since = (today - timedelta(days=max(1, hours // 24) - 1)).isoformat()
    recent = [d for d in detections if (d.get("date") or "") >= since]
    return {"fire_count_72h": len(recent), "fire_frp_72h": round(sum(d["frp"] for d in recent), 1)}


# ------------------------------------------------------------------ التخزين وخط المعالجة
# data/cache/firms_nrt.json: آخر كشوف NRT للعراق. data/cache/firms_static.json: قناع المصادر الثابتة من الأرشيف.
CACHE = Path(__file__).resolve().parent.parent / "data" / "cache"
NRT_MAX_AGE_H = 36


def update_cache(key=None, today=None, opener=None, cache=None, now=None):
    """يجلب آخر ثلاثة أيام (نافذة المؤشر 72 ساعة) من كل مصدر VIIRS NRT ويحفظها. يعيد عدد الصفوف. مصدر يفشل لا يوقف البقية."""
    from datetime import datetime
    cache, today = Path(cache or CACHE), today or date.today()
    rows, errors = [], []
    for src in NRT_SOURCES:
        try:
            rows += fetch(src, 3, today - timedelta(days=2), key=key, opener=opener)
        except FirmsError as e:
            errors.append(f"{src}: {e}")
    if not rows and errors:
        raise FirmsError("؛ ".join(errors))
    cache.mkdir(parents=True, exist_ok=True)
    doc = {"fetched_at": (now or datetime.now()).isoformat(timespec="minutes"), "sources": list(NRT_SOURCES),
           "errors": errors, "rows": rows}
    (cache / "firms_nrt.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return len(rows)


def save_static(cells, built_from, cache=None):
    cache = Path(cache or CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "firms_static.json").write_text(json.dumps({"built_from": built_from, "cell": STATIC_CELL,
                                                         "min_days": STATIC_MIN_DAYS, "cells": sorted(cells)}), "utf-8")


_MEMO = {}


def by_governorate(now=None, cache=None, area=None):
    """({gov: كشوف}، None) أو (None، سبب غياب الأدلة). يُحسب مرة لكل ملف كشوف."""
    from datetime import datetime
    cache, now = Path(cache or CACHE), now or datetime.now()
    sp, np_ = cache / "firms_static.json", cache / "firms_nrt.json"
    if not sp.exists():
        return None, "لم يُبنَ قناع المصادر الثابتة (الشعلات الغازية) من أرشيف FIRMS بعد، فلا يُحكم على الحرائق"
    if not np_.exists():
        return None, "لا كشوف FIRMS مخزنة (المفتاح غير محفوظ أو الجلب لم يعمل)"
    nrt = json.loads(np_.read_text("utf-8"))
    age = (now - datetime.fromisoformat(nrt["fetched_at"])).total_seconds() / 3600
    if age > NRT_MAX_AGE_H:
        return None, f"كشوف FIRMS قديمة ({age:.0f} ساعة)"
    memo_key = (str(np_), nrt["fetched_at"])
    if memo_key not in _MEMO:
        static = {tuple(c) for c in json.loads(sp.read_text("utf-8"))["cells"]}
        _MEMO.clear()
        _MEMO[memo_key] = agricultural(nrt["rows"], area or Area(), static)[0]
    return _MEMO[memo_key], None


# ------------------------------------------------------------------ الأرشيف (VIIRS SP)
# data/cache/firms_archive.json: {"months": {"YYYY-MM": [مصادر مكتملة]}, "rows": [[date, lat, lon, frp, conf, type, source]]}
# يُستأنف: الشهر المكتمل لا يُطلب ثانية. صيغة مضغوطة، فسنوات VIIRS كلها للعراق تبقى بحجم معقول.
MASK_KEEP_DAYS = 400      # الشعلات 78% من الكشوف: تُحفظ لسنة القناع فقط، وإلا بلغ الأرشيف ملايين الصفوف
ARCHIVE_FIELDS = ("acq_date", "latitude", "longitude", "frp", "confidence", "type", "source")


def _compact(r, src):
    try:
        return [r.get("acq_date"), round(float(r["latitude"]), 4), round(float(r["longitude"]), 4),
                round(float(r.get("frp") or 0), 1), (r.get("confidence") or "").strip().lower()[:1],
                str(r.get("type", "")).strip(), src]
    except (KeyError, ValueError):
        return None


def _expand(c):
    return dict(zip(ARCHIVE_FIELDS, c))


def import_archive(start, end, sources=SP_SOURCES, key=None, opener=None, cache=None, log=print):
    """يستورد أرشيف SP شهراً شهراً بين تاريخين، ويحفظ بعد كل شهر. يعيد عدد الأشهر المستوردة."""
    cache = Path(cache or CACHE)
    p = cache / "firms_archive.json"
    doc = json.loads(p.read_text("utf-8")) if p.exists() else {"months": {}, "rows": []}
    done, d, avail = 0, date(start.year, start.month, 1), availability(key=key, opener=opener)
    while d <= end:
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        month, last = d.strftime("%Y-%m"), min(nxt - timedelta(days=1), end)
        complete = last == nxt - timedelta(days=1)
        todo = [s for s in sources if s not in doc["months"].get(month, []) and s in avail and avail[s][0] <= last and avail[s][1] >= d]
        for src in todo:
            a, b = max(d, avail[src][0]), min(last, avail[src][1])      # شهر خارج مدى المصدر لا يُطلب ولا يُسجَّل مكتملاً
            rows = [c for c in (_compact(r, src) for r in fetch_range(src, a, b, key=key, opener=opener)) if c]
            if last < avail[src][1] - timedelta(days=MASK_KEEP_DAYS):      # أقدم من سنة القناع: للمناخ المرجعي فقط
                rows = [c for c in rows if c[5] in ("", "0") and c[4] in KEEP_CONFIDENCE]
            doc["rows"] = [c for c in doc["rows"] if not (c[0][:7] == month and c[6] == src)] + rows
            if complete and b == last:
                doc["months"].setdefault(month, []).append(src)
            log(f"  FIRMS {src} {month}: {len(rows)} كشفاً")
        if todo:
            done += 1
            cache.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
            tmp.replace(p)
        d = nxt
    return done


def build_static_from_archive(today, days=365, cache=None):
    """قناع المصادر الثابتة من آخر سنة في الأرشيف. يعيد عدد الخلايا الثابتة."""
    cache = Path(cache or CACHE)
    doc = json.loads((cache / "firms_archive.json").read_text("utf-8"))
    last = max((c[0] for c in doc["rows"]), default=today.isoformat())       # الأرشيف يتأخر أشهراً: السنة حتى آخر كشف فيه
    since = (date.fromisoformat(last) - timedelta(days=days)).isoformat()
    rows = [_expand(c) for c in doc["rows"] if c[0] >= since]
    cells = static_cells(rows)
    save_static(cells, f"أرشيف VIIRS SP من {since} إلى {last}، {len(rows)} كشفاً", cache=cache)
    return len(cells)
