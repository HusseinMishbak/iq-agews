"""المساحات المحترقة MODIS MCD64A1 (الإصدار 061) للتحقق من إنذار الحرائق. قياس فقط، لا يدخل التشغيل اليومي.

المنتج شهري، بلاطات 2400×2400 بكسل (نحو 463 م) على الإسقاط الجيبي (sinusoidal). الطبقة Burn Date:
  يوم السنة الذي احترق فيه البكسل (1–366)، 0 غير محترق، -1 بلا رصد، -2 ماء.
العراق في البلاطات h21v05 وh22v05 وh21v06 وh22v06.

الملف HDF4. يقرؤه هذا الملف بمكتبة Python القياسية: البيانات مقطّعة (SPECIAL_CHUNKED) وكل مقطع مضغوط
بـ deflate (SPECIAL_COMP)، وجدول المقاطع vdata قد يُخزَّن كتلاً مرتبطة (SPECIAL_LINKED).
التنزيل برمز Earthdata نفسه الذي يستعمله IMERG (~/.earthdata_token)، ولا يظهر في أي رسالة.
"""
import array
import json
import math
import struct
import sys
import zlib
from datetime import date, timedelta

from . import imerg, net

CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"
TILES = ("h21v05", "h22v05", "h21v06", "h22v06")
BBOX = "38.7,28.9,48.7,37.4"
UA = "IQ-AgEWS/verify"

R = 6371007.181                      # نصف قطر كرة MODIS (م)
TILE = 1111950.5197665               # عرض البلاطة (م)
X0, Y0 = -20015109.354, 10007554.677
N = 2400

SPECIAL_LINKED, SPECIAL_COMP, SPECIAL_CHUNKED = 1, 3, 5
DFTAG_LINKED, DFTAG_COMPRESSED, DFTAG_SD, DFTAG_VH, DFTAG_VS, DFTAG_VG = 20, 40, 702, 1962, 1963, 1965
COMP_DEFLATE = 4


class Mcd64Error(RuntimeError):
    pass


# ------------------------------------------------------------------ الإسقاط
def pixel_lonlat(h, v, row, col, n=N):
    """مركز البكسل (row, col) في البلاطة hHHvVV → (خط الطول، خط العرض)."""
    x = X0 + (h * n + col + 0.5) * TILE / n
    y = Y0 - (v * n + row + 0.5) * TILE / n
    lat = y / R
    return math.degrees(x / (R * math.cos(lat))), math.degrees(lat)


def tile_hv(name):
    """'h21v05' → (21, 5)."""
    return int(name[1:3]), int(name[4:6])


# ------------------------------------------------------------------ HDF4
def _dds(f):
    if f[:4] != b"\x0e\x03\x13\x01":
        raise Mcd64Error("ليس ملف HDF4")
    off, out = 4, {}
    while off:
        n, nxt = struct.unpack(">hi", f[off:off + 6])
        p = off + 6
        for _ in range(n):
            tag, ref, o, ln = struct.unpack(">HHii", f[p:p + 12])
            p += 12
            if tag != 1:                                   # DFTAG_NULL
                out[(tag, ref)] = (o, ln)
        off = nxt
    return out


def _element(f, d, tag, ref):
    """عنصر عادي، أو مرتبط الكتل."""
    if (tag, ref) in d:
        o, ln = d[(tag, ref)]
        return f[o:o + ln]
    o, _ = d[(tag | 0x4000, ref)]
    sp, total, _blen, _nblk, link = struct.unpack(">HiiiH", f[o:o + 16])
    if sp != SPECIAL_LINKED:
        raise Mcd64Error(f"عنصر خاص غير مدعوم: {sp}")
    out = b""
    while link:
        to, tl = d[(DFTAG_LINKED, link)]
        refs = struct.unpack(f">{tl // 2}H", f[to:to + tl])
        link = refs[0]
        for r in refs[1:]:
            if r:
                bo, bl = d[(DFTAG_LINKED, r)]
                out += f[bo:bo + bl]
    return out[:total]


def _sd_ref(f, d, name):
    for (tag, _), (o, ln) in d.items():
        if tag != DFTAG_VG:
            continue
        b = f[o:o + ln]
        n = struct.unpack(">H", b[:2])[0]
        tags = struct.unpack(f">{n}H", b[2:2 + 2 * n])
        refs = struct.unpack(f">{n}H", b[2 + 2 * n:2 + 4 * n])
        nl = struct.unpack(">H", b[2 + 4 * n:4 + 4 * n])[0]
        if b[4 + 4 * n:4 + 4 * n + nl] == name:
            return next(r for t, r in zip(tags, refs) if t == DFTAG_SD)
    raise Mcd64Error(f"لا طبقة {name.decode()}")


def burn_date(data):
    """bytes ملف MCD64A1 → array('h') بطول 2400×2400 صفاً بعد صف."""
    return sds(data, b"Burn Date")


def sds(data, name):
    """طبقة int16 أو uint8 مقطّعة ومضغوطة deflate من ملف MODIS HDF4 → array('h' أو 'B') صفاً بعد صف."""
    d = _dds(data)
    ref = _sd_ref(data, d, name)
    o, ln = d[(DFTAG_SD | 0x4000, ref)]
    if struct.unpack(">H", data[o:o + 2])[0] == SPECIAL_COMP:              # كتلة واحدة مضغوطة (منتج الفيضان MCDWD)
        return _whole(data, d, ref, o)
    sp, _hl, _ver, _flag, _tot, _csz, nts, _ttag, tref, _st, _sr, ndims = struct.unpack(">HiBiiiiHHHHi", data[o:o + 35])
    if sp != SPECIAL_CHUNKED or nts not in (1, 2) or ndims != 2:
        raise Mcd64Error(f"بنية غير متوقعة: special={sp} nt={nts} ndims={ndims}")
    code = "h" if nts == 2 else "B"
    (_, ny, cy), (_, nx, cx) = (struct.unpack(">iii", data[o + 35 + 12 * i:o + 47 + 12 * i]) for i in range(2))
    out = array.array(code, bytes(nts * ny * nx))
    tbl = _element(data, d, DFTAG_VS, tref)
    for i in range(len(tbl) // 12):
        oy, ox, ctag, cref = struct.unpack(">iiHH", tbl[12 * i:12 * i + 12])
        co, cl = d.get((ctag | 0x4000, cref)) or d[(ctag, cref)]
        csp, _cv, clen, zref, _model, ctype = struct.unpack(">HHiHHH", data[co:co + 14])
        if csp != SPECIAL_COMP or ctype != COMP_DEFLATE:
            raise Mcd64Error(f"ضغط غير مدعوم: special={csp} coder={ctype}")
        zo, zl = d[(DFTAG_COMPRESSED, zref)]
        raw = zlib.decompress(data[zo:zo + zl])
        if len(raw) != clen or clen != nts * cy * cx:
            raise Mcd64Error("طول مقطع غير متوقع")
        a = array.array(code, raw)
        if nts == 2 and sys.byteorder == "little":
            a.byteswap()
        for yy in range(cy):
            s = (oy * cy + yy) * nx + ox * cx
            out[s:s + cx] = a[yy * cx:(yy + 1) * cx]
    return out


def _whole(data, d, ref, o):
    """SD مضغوط deflate دون تقطيع؛ الأبعاد من SDD (الوسم 701) بالمرجع نفسه، ونوع البيانات من الطول."""
    csp, _cv, clen, zref, _model, ctype = struct.unpack(">HHiHHH", data[o:o + 14])
    if ctype != COMP_DEFLATE:
        raise Mcd64Error(f"ضغط غير مدعوم: coder={ctype}")
    sdd = None
    for (tag, _r), (go, gl) in d.items():                 # NDG (720): أزواج (وسم، مرجع) تربط SD بـ SDD
        if tag == 720:
            pairs = struct.unpack(f">{gl // 2}H", data[go:go + gl])
            pairs = list(zip(pairs[::2], pairs[1::2]))
            if (DFTAG_SD, ref) in pairs:
                sdd = next(r for t, r in pairs if t == 701)
                break
    so, _ = d[(701, sdd if sdd is not None else ref)]
    rank = struct.unpack(">H", data[so:so + 2])[0]
    dims = struct.unpack(f">{rank}i", data[so + 2:so + 2 + 4 * rank])
    raw = zlib.decompress(_element(data, d, DFTAG_COMPRESSED, zref))       # عادي أو كتل مرتبطة (MCDWD)
    n = 1
    for x in dims:
        n *= x
    if len(raw) != clen or clen % n:
        raise Mcd64Error("طول غير متوقع")
    width = clen // n
    a = array.array({1: "B", 2: "h"}[width], raw)
    if width == 2 and sys.byteorder == "little":
        a.byteswap()
    return a


def burned_pixels(grid, n=N):
    """[(row, col, يوم السنة)] للبكسلات المحترقة."""
    return [(i // n, i % n, v) for i, v in enumerate(grid) if v > 0]


# ------------------------------------------------------------------ الجلب
def catalog(start, end, get=None, product="MCD64A1"):
    """{(YYYY-MM, بلاطة): رابط} من فهرس CMR العام (بلا رمز)."""
    get = get or (lambda url, params: net.with_retry(lambda: net.request(url, params=params, ua=UA)).json())
    out, page = {}, 1
    while True:
        doc = get(CMR, {"short_name": product, "version": "061", "bounding_box": BBOX,
                        "temporal": f"{start}T00:00:00Z,{end}T23:59:59Z", "page_size": 2000, "page_num": page})
        entries = doc["feed"]["entry"]
        for e in entries:
            parts = e["title"].split(".")                     # MCD64A1.A2021152.h21v05.061.<إنتاج>
            if parts[2] not in TILES:
                continue
            first = date(int(parts[1][1:5]), 1, 1) + timedelta(days=int(parts[1][5:]) - 1)
            url = next((ln["href"] for ln in e.get("links", []) if ln["href"].startswith("https") and ln["href"].endswith(".hdf")), None)
            if url:
                out[(first.strftime("%Y-%m"), parts[2])] = url
        if len(entries) < 2000:
            return out
        page += 1


def download(url, tok=None, opener=None):
    tok = tok or imerg.token()
    if not tok:
        raise Mcd64Error("لا رمز Earthdata في ~/.earthdata_token")
    try:
        r = net.with_retry(lambda: net.request(url, headers={"Authorization": f"Bearer {tok}"}, ua=UA, timeout=300, opener=opener))
    except net.HttpError as e:
        raise Mcd64Error(str(e).replace(tok, "<TOKEN>")) from None
    if r.body[:4] != b"\x0e\x03\x13\x01":
        raise Mcd64Error("أعاد الخادم صفحة لا ملف HDF4 (رمز منتهٍ أو غير مفوّض لـ LP DAAC)")
    return r.body


def aggregate(grid, tile, year, area, cache=None):
    """{محافظة: {يوم ISO: [بكسلات محترقة، منها في خلايا زراعية]}}."""
    h, v = tile_hv(tile)
    cache = {} if cache is None else cache
    out = {}
    jan1 = date(year, 1, 1)
    for row, col, doy in burned_pixels(grid):
        x, y = pixel_lonlat(h, v, row, col)
        k = (round(x, 2), round(y, 2))
        if k not in cache:
            g = area.governorate(*k)
            cache[k] = (g, bool(g) and area.is_cropland(g, x, y))
        g, crop = cache[k]
        if not g:
            continue
        day = (jan1 + timedelta(days=doy - 1)).isoformat()
        c = out.setdefault(g, {}).setdefault(day, [0, 0])
        c[0] += 1
        c[1] += crop
    return out


def merge(total, part):
    for g, days in part.items():
        for d, (a, c) in days.items():
            t = total.setdefault(g, {}).setdefault(d, [0, 0])
            t[0] += a
            t[1] += c
    return total


def load(path):
    return json.loads(path.read_text("utf-8")) if path.exists() else {"done": [], "counts": {}}
