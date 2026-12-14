"""قارئ GeoTIFF صغير بمكتبة Python القياسية: نطاق واحد، بلاطات أو شرائط، بلا ضغط أو LZW أو deflate.

يكفي لملفات مرصد الجفاف العالمي (GDO): شبكة عرض/طول منتظمة (ModelPixelScale + ModelTiepoint).
"""
import array
import struct
import sys
import zlib

TYPES = {1: "B", 2: "s", 3: "H", 4: "I", 5: "II", 11: "f", 12: "d", 16: "Q"}
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 11: 4, 12: 8, 16: 8}
SAMPLE = {(1, 8): "B", (2, 8): "b", (1, 16): "H", (2, 16): "h", (1, 32): "I", (2, 32): "i", (3, 32): "f", (3, 64): "d"}


class GeoTiffError(RuntimeError):
    pass


def lzw_decode(data):
    """فك ضغط LZW كما في TIFF (MSB أولاً، 9–12 بت، 256 مسح، 257 نهاية، تبكير الطول بخطوة)."""
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    width, pos, prev = 9, 0, None
    nbits = len(data) * 8
    while pos + width <= nbits:
        byte = pos >> 3
        chunk = int.from_bytes(data[byte:byte + 3].ljust(3, b"\0"), "big")
        code = (chunk >> (24 - width - (pos & 7))) & ((1 << width) - 1)
        pos += width
        if code == 257:
            break
        if code == 256:
            table = table[:258]
            width, prev = 9, None
            continue
        if prev is None:
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            table.append(prev + entry[:1])
        else:
            entry = prev + prev[:1]
            table.append(entry)
        out += entry
        prev = entry
        if len(table) + 1 >= (1 << width) and width < 12:
            width += 1
    return bytes(out)


def _tags(b, bo, off):
    n = struct.unpack(bo + "H", b[off:off + 2])[0]
    tags = {}
    for i in range(n):
        tag, typ, cnt, val = struct.unpack(bo + "HHI4s", b[off + 2 + 12 * i:off + 14 + 12 * i])
        size = SIZES.get(typ, 1) * cnt
        raw = val if size <= 4 else b[struct.unpack(bo + "I", val)[0]:][:size]
        if typ == 2:
            tags[tag] = raw[:cnt].rstrip(b"\0").decode("latin-1")
        elif typ in TYPES:
            fmt = TYPES[typ]
            k = cnt * (2 if typ == 5 else 1)
            tags[tag] = list(struct.unpack(bo + fmt[0] * k, raw[:SIZES[typ] * cnt]))
    return tags


def read(data):
    """bytes → (الشبكة array صفاً بعد صف، العرض، الارتفاع، (lon0, lat0, dlon, dlat)، nodata)."""
    bo = "<" if data[:2] == b"II" else ">" if data[:2] == b"MM" else None
    if bo is None or struct.unpack(bo + "H", data[2:4])[0] != 42:
        raise GeoTiffError("ليس ملف TIFF")
    t = _tags(data, bo, struct.unpack(bo + "I", data[4:8])[0])
    w, h = t[256][0], t[257][0]
    bits, comp = t.get(258, [8])[0], t.get(259, [1])[0]
    fmt = SAMPLE.get((t.get(339, [1])[0], bits))
    if fmt is None or t.get(277, [1])[0] != 1 or t.get(317, [1])[0] != 1:
        raise GeoTiffError("نوع بيانات أو predictor غير مدعوم")
    if comp not in (1, 5, 8, 32946):
        raise GeoTiffError(f"ضغط غير مدعوم: {comp}")

    def unpack(raw, n):
        if comp == 5:
            raw = lzw_decode(raw)
        elif comp in (8, 32946):
            raw = zlib.decompress(raw)
        a = array.array(fmt, raw[:n * array.array(fmt).itemsize])
        if (bo == "<") != (sys.byteorder == "little"):
            a.byteswap()
        return a

    grid = array.array(fmt, bytes(array.array(fmt).itemsize * w * h))
    if 322 in t:
        tw, th = t[322][0], t[323][0]
        across = (w + tw - 1) // tw
        for k, (o, n) in enumerate(zip(t[324], t[325])):
            tile = unpack(data[o:o + n], tw * th)
            ty, tx = divmod(k, across)
            for r in range(th):
                y = ty * th + r
                if y >= h:
                    break
                x0 = tx * tw
                cols = min(tw, w - x0)
                grid[y * w + x0:y * w + x0 + cols] = tile[r * tw:r * tw + cols]
    else:
        rps = t.get(278, [h])[0]
        for k, (o, n) in enumerate(zip(t[273], t[279])):
            rows = min(rps, h - k * rps)
            grid[k * rps * w:(k * rps + rows) * w] = unpack(data[o:o + n], rows * w)
    sx, sy = t[33550][:2]
    _, _, _, x0, y0, _ = t[33922][:6]
    nodata = float(t[42113]) if 42113 in t and t[42113].strip() not in ("", "nan") else None
    return grid, w, h, (x0, y0, sx, sy), nodata


def value_at(grid, w, h, geo, lon, lat, nodata=None):
    x0, y0, sx, sy = geo
    c, r = int((lon - x0) // sx), int((y0 - lat) // sy)
    if not (0 <= c < w and 0 <= r < h):
        return None
    v = grid[r * w + c]
    if v != v or (nodata is not None and abs(v - nodata) < 1e-6):
        return None
    return float(v)
