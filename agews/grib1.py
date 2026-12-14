"""قارئ GRIB الإصدار 1 بالتعبئة البسيطة فقط، بلا مكتبات خارجية: يكفي ملفات ECMWF SEAS5 الشهرية من CDS.

يقرأ لكل رسالة: المعامل، وتاريخ البداية، ورقم عضو المجموعة، وشهر التوقع (التعريف المحلي 16 لـ ECMWF)، والشبكة، والقيم.
يرفض ما لا يعرفه (شبكة غير منتظمة، أو تعبئة غير بسيطة، أو خريطة نقاط مفقودة) بدل أن يخمّن.
"""
import struct


class GribError(Exception):
    pass


def _u(b):
    return int.from_bytes(b, "big")


def _s(b):
    """عدد بإشارة ومقدار (البت الأعلى للإشارة)، كما في GRIB1."""
    v = _u(b)
    top = 1 << (8 * len(b) - 1)
    return -(v - top) if v & top else v


def _ibm(b):
    """عدد عشري بصيغة IBM ذات 32 بتاً."""
    v = _u(b)
    sign = -1 if v >> 31 else 1
    exp = (v >> 24) & 0x7F
    mant = v & 0xFFFFFF
    return sign * mant / 16777216.0 * 16.0 ** (exp - 64) if mant else 0.0


def _unpack(data, bits, n):
    if bits == 0:
        return [0] * n
    out, acc, nacc, i = [], 0, 0, 0
    mask = (1 << bits) - 1
    while len(out) < n:
        while nacc < bits:
            acc = (acc << 8) | data[i]
            i += 1
            nacc += 8
        nacc -= bits
        out.append((acc >> nacc) & mask)
        acc &= (1 << nacc) - 1
    return out


def message(b):
    """رسالة واحدة (بايتات تبدأ بـ GRIB) إلى قاموس."""
    if b[:4] != b"GRIB" or b[7] != 1:
        raise GribError("ليست رسالة GRIB1")
    p = 8
    pds_len = _u(b[p:p + 3])
    pds = b[p:p + pds_len]
    flag = pds[7]
    if not flag & 0x80:
        raise GribError("لا قسم شبكة (GDS)")
    if flag & 0x40:
        raise GribError("خريطة نقاط (BMS) غير مدعومة")
    century = pds[24]
    year = (century - 1) * 100 + pds[12]
    rec = {"param": pds[8], "date": f"{year:04d}-{pds[13]:02d}-{pds[14]:02d}", "D": _s(pds[26:28])}
    if pds_len >= 62 and pds[40] == 16:              # ECMWF التعريف المحلي 16: التوقعات الموسمية
        rec.update(member=_u(pds[49:51]), system=_u(pds[51:53]), forecast_month=_u(pds[60:62]))
    p += pds_len
    gds_len = _u(b[p:p + 3])
    gds = b[p:p + gds_len]
    if gds[5] != 0:
        raise GribError("شبكة غير منتظمة (lat/lon فقط)")
    ni, nj = _u(gds[6:8]), _u(gds[8:10])
    lat1, lon1, lat2, lon2 = (_s(gds[10:13]) / 1000, _s(gds[13:16]) / 1000, _s(gds[17:20]) / 1000, _s(gds[20:23]) / 1000)
    rec.update(ni=ni, nj=nj, lat1=lat1, lon1=lon1, lat2=lat2, lon2=lon2, scan=gds[27])
    p += gds_len
    bds_len = _u(b[p:p + 3])
    bds = b[p:p + bds_len]
    if bds[3] & 0xF0:
        raise GribError("تعبئة غير بسيطة")
    E, R, bits = _s(bds[4:6]), _ibm(bds[6:10]), bds[10]
    raw = _unpack(bds[11:], bits, ni * nj)
    scale, dec = 2.0 ** E, 10.0 ** -rec["D"]
    rec["values"] = [(R + x * scale) * dec for x in raw]
    return rec


def read(path):
    """كل الرسائل في ملف."""
    b = open(path, "rb").read()
    i, out = 0, []
    while True:
        j = b.find(b"GRIB", i)
        if j < 0:
            break
        n = _u(b[j + 4:j + 7])
        out.append(message(b[j:j + n]))
        i = j + n
    return out


def nearest(rec, lat, lon):
    """قيمة أقرب نقطة شبكة. المسح الافتراضي: من الشمال إلى الجنوب، ومن الغرب إلى الشرق."""
    if rec["scan"] & 0xE0:
        raise GribError("اتجاه مسح غير مدعوم")
    dlat = (rec["lat1"] - rec["lat2"]) / max(rec["nj"] - 1, 1)
    dlon = (rec["lon2"] - rec["lon1"]) / max(rec["ni"] - 1, 1)
    r = min(max(round((rec["lat1"] - lat) / dlat), 0), rec["nj"] - 1)
    c = min(max(round((lon - rec["lon1"]) / dlon), 0), rec["ni"] - 1)
    return rec["values"][r * rec["ni"] + c]
