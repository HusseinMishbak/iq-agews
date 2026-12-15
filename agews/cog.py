"""قراءة قيم نقاط من Cloud-Optimized GeoTIFF عبر HTTP Range، بلا GDAL ولا مكتبات خارجية.

يكفي لملفات WaPOR v3 وCHIRPS v3: GeoTIFF أو BigTIFF، مبلّط أو بشرائط، EPSG:4326، نطاق واحد، Int16/UInt16/Int32/Float32،
ضغط LZW (5) أو Deflate (8) أو بلا ضغط (1)، مع Predictor 1 أو 2.
ضغط ZSTD (50000، أرشيف GFM) اختياري: يحتاج حزمة zstandard، ولا يُستعمل في التشغيل اليومي.
يقرأ الترويسة والبلاطات اللازمة فقط، ويستطيع القراءة من مستوى Overview أخشن (متوسطات) لتقليل التنزيل.
"""
import struct
import zlib

from . import net

UA = "IQ-AgEWS-cog/0.1"
BLOCK, MAX_GROUP = 65536, 64_000_000
TAGS = {256: "width", 257: "height", 258: "bits", 259: "compression", 317: "predictor", 322: "tile_w",
        323: "tile_h", 324: "tile_offsets", 325: "tile_counts", 273: "strip_offsets", 278: "rows_per_strip", 279: "strip_counts", 339: "sample_format", 33550: "pixel_scale",
        33922: "tiepoint", 42113: "nodata"}
# نوع TIFF → (حجم العنصر، صيغة struct)
TYPES = {1: (1, "B"), 2: (1, "c"), 3: (2, "H"), 4: (4, "I"), 5: (8, "II"), 6: (1, "b"), 7: (1, "B"), 8: (2, "h"),
         9: (4, "i"), 11: (4, "f"), 12: (8, "d"), 16: (8, "Q"), 17: (8, "q"), 18: (8, "Q")}


class COGError(RuntimeError):
    pass


def http_range(url, start, length, opener=None):
    if not url.startswith("https://"):
        raise COGError("يُسمح بـ https فقط")
    try:
        r = net.request(url, headers={"Range": f"bytes={start}-{start + length - 1}"}, ua=UA, timeout=120, opener=opener)
    except net.HttpError as e:
        raise COGError(str(e)) from e
    if r.status not in (200, 206):
        raise COGError(f"HTTP {r.status}")
    data = r.body
    if len(data) > length:  # خادم تجاهل Range
        data = data[start:start + length]
    return data


def lzw_decode(data):
    """فك ضغط LZW بصيغة TIFF (MSB أولاً، مع early change)."""
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    width, bitpos, nbits, prev = 9, 0, len(data) * 8, None
    while bitpos + width <= nbits:
        byte = bitpos >> 3
        chunk = int.from_bytes(data[byte:byte + 4].ljust(4, b"\0"), "big")
        code = (chunk >> (32 - (bitpos & 7) - width)) & ((1 << width) - 1)
        bitpos += width
        if code == 256:  # Clear
            table = table[:258]
            width, prev = 9, None
            continue
        if code == 257:  # EOI
            break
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
        n = len(table)
        if n >= 511 and width == 9 or n >= 1023 and width == 10 or n >= 2047 and width == 11:
            width += 1
    return bytes(out)


def zstd_decode(data):
    """ZSTD (رمز TIFF 50000). اعتماد اختياري للتحقق فقط؛ المنظومة نفسها لا تحتاجه."""
    try:
        import zstandard
    except ImportError:
        raise COGError("ضغط ZSTD يحتاج حزمة zstandard (pip install zstandard)؛ للتحقق فقط") from None
    return zstandard.ZstdDecompressor().decompressobj().decompress(data)


def _undo_predictor(raw, w, h, bytes_per_sample, fmt):
    """Predictor 2: فرق أفقي لكل صف، على قيم صحيحة بحجم العينة."""
    vals = list(struct.unpack(f"<{w * h}{fmt}", raw))
    mask = (1 << (8 * bytes_per_sample)) - 1
    signed = fmt.islower()
    for row in range(h):
        base = row * w
        acc = vals[base] & mask
        for i in range(1, w):
            acc = (acc + vals[base + i]) & mask
            vals[base + i] = acc - (mask + 1) if signed and acc > mask >> 1 else acc
    return vals


class COG:
    def __init__(self, url, opener=None, header_bytes=65536):
        self.url, self._opener = url, opener
        self._head = http_range(url, 0, header_bytes, opener)
        self._blocks, self._grouping = [(0, self._head)], True
        self.ifds = self._parse()
        self._grouping = False
        if not self.ifds:
            raise COGError("لا IFD في الملف")
        full = self.ifds[0]
        if full.get("pixel_scale") and full.get("tiepoint"):
            sx, sy = full["pixel_scale"][0], full["pixel_scale"][1]
            self.origin = (full["tiepoint"][3], full["tiepoint"][4])
            self.res = (sx, sy)
        else:
            self.origin = self.res = None
        self._tiles = {}

    def _bytes(self, start, length):
        for at, buf in self._blocks:
            if at <= start and start + length <= at + len(buf):
                return buf[start - at:start - at + length]
        if length < BLOCK and self._grouping:      # ترويسة في آخر الملف: كتلة واحدة بدل طلب لكل حقل
            self._blocks.append((start, http_range(self.url, start, BLOCK, self._opener)))
            if len(self._blocks[-1][1]) >= length:
                return self._blocks[-1][1][:length]
            raise COGError("نهاية الملف قبل اكتمال القراءة")
        return http_range(self.url, start, length, self._opener)

    def _prefetch_strips(self, ifd, rows):
        """شرائط الصفوف المطلوبة متتالية في الملف: طلب واحد لها كلها (ملف CHIRPS الأولي: شريط لكل صف)."""
        off, cnt = self._array(ifd, "tile_offsets"), self._array(ifd, "tile_counts")
        a, b = min(rows), max(rows)
        start, end = min(off[a:b + 1]), max(o + c for o, c in zip(off[a:b + 1], cnt[a:b + 1]))
        if end - start <= MAX_GROUP:
            self._blocks.append((start, http_range(self.url, start, end - start, self._opener)))

    def _parse(self):
        h = self._head
        bo = {b"II": "<", b"MM": ">"}.get(h[:2])
        if not bo:
            raise COGError("ليس ملف TIFF")
        magic = struct.unpack(bo + "H", h[2:4])[0]
        big = magic == 43
        if magic not in (42, 43):
            raise COGError(f"توقيع TIFF غير معروف {magic}")
        self.bo = bo
        off = struct.unpack(bo + "Q", h[8:16])[0] if big else struct.unpack(bo + "I", h[4:8])[0]
        ifds = []
        while off:
            cnt_size, ent_size, next_fmt = (8, 20, "Q") if big else (2, 12, "I")
            n = struct.unpack(bo + ("Q" if big else "H"), self._bytes(off, cnt_size))[0]
            block = self._bytes(off + cnt_size, n * ent_size + (8 if big else 4))
            ifd = {}
            for k in range(n):
                e = block[k * ent_size:(k + 1) * ent_size]
                if big:
                    tag, typ, count = struct.unpack(bo + "HHQ", e[:12])
                    val_field, inline = e[12:20], 8
                else:
                    tag, typ, count = struct.unpack(bo + "HHI", e[:8])
                    val_field, inline = e[8:12], 4
                if tag not in TAGS or typ not in TYPES:
                    continue
                size, fmt = TYPES[typ]
                total = size * count
                if total <= inline:
                    raw = val_field[:total]
                else:
                    ptr = struct.unpack(bo + ("Q" if big else "I"), val_field)[0]
                    if tag in (324, 325, 273, 279):  # مصفوفات البلاطات: تُقرأ عند الحاجة فقط
                        ifd[TAGS[tag]] = ("lazy", ptr, count, fmt)
                        continue
                    raw = self._bytes(ptr, total)
                if typ == 2:
                    vals = raw.decode("ascii", "ignore").strip("\0 ")
                elif typ == 5:
                    p = struct.unpack(f"{bo}{2 * count}I", raw)
                    vals = [p[i] / p[i + 1] for i in range(0, len(p), 2)]
                else:
                    vals = list(struct.unpack(f"{bo}{count}{fmt}", raw))
                ifd[TAGS[tag]] = vals[0] if isinstance(vals, list) and len(vals) == 1 and tag not in (33550, 33922) else vals
            if "tile_w" not in ifd and "strip_offsets" in ifd:      # ملف بشرائط: الشريط بلاطة بعرض الصورة
                ifd.update(tile_w=ifd["width"], tile_h=min(ifd.get("rows_per_strip", ifd["height"]), ifd["height"]),
                           tile_offsets=ifd["strip_offsets"], tile_counts=ifd["strip_counts"], strips=True)
            ifds.append(ifd)
            off = struct.unpack(bo + next_fmt, block[n * ent_size:n * ent_size + (8 if big else 4)])[0]
        return ifds

    def _array(self, ifd, key):
        v = ifd[key]
        if isinstance(v, tuple) and v[0] == "lazy":
            _, ptr, count, fmt = v
            size = struct.calcsize(fmt)
            self._grouping, keep = True, self._grouping
            v = list(struct.unpack(f"{self.bo}{count}{fmt}", self._bytes(ptr, size * count)))
            self._grouping = keep
            ifd[key] = v
        return v if isinstance(v, list) else [v]

    def level_for(self, target_res):
        """أخشن مستوى دقته لا تتجاوز target_res (بالدرجات)."""
        best = 0
        for i, ifd in enumerate(self.ifds):
            if "tile_w" not in ifd:
                continue
            res = self.res[0] * self.ifds[0]["width"] / ifd["width"]
            if res <= target_res * 1.0001:
                best = i
        return best

    def _tile(self, level, tx, ty):
        key = (level, tx, ty)
        if key in self._tiles:
            return self._tiles[key]
        ifd = self.ifds[level]
        tw, th = ifd["tile_w"], ifd["tile_h"]
        across = -(-ifd["width"] // tw)
        idx = ty * across + tx
        off = self._array(ifd, "tile_offsets")[idx]
        cnt = self._array(ifd, "tile_counts")[idx]
        if cnt == 0:
            self._tiles[key] = None
            return None
        raw = self._bytes(off, cnt)
        comp = ifd.get("compression", 1)
        if comp == 5:
            raw = lzw_decode(raw)
        elif comp in (8, 32946):
            raw = zlib.decompress(raw)
        elif comp == 50000:
            raw = zstd_decode(raw)
        elif comp != 1:
            raise COGError(f"ضغط غير مدعوم {comp}")
        bits = ifd.get("bits", 16)
        bits = bits[0] if isinstance(bits, list) else bits
        sf = ifd.get("sample_format", 1)
        sf = sf[0] if isinstance(sf, list) else sf
        fmt = {(16, 1): "H", (16, 2): "h", (32, 1): "I", (32, 2): "i", (32, 3): "f", (8, 1): "B"}[(bits, sf)]
        if ifd.get("strips"):
            th = min(th, ifd["height"] - ty * th)      # الشريط الأخير أقصر
        n = tw * th
        if len(raw) != n * (bits // 8):  # بلاطة تالفة أو فك ضغط ناقص: لا تُملأ بأصفار
            raise COGError(f"حجم بلاطة غير متوقع: {len(raw)} بدل {n * (bits // 8)}")
        if ifd.get("predictor", 1) == 2 and sf != 3:
            vals = _undo_predictor(raw, tw, th, bits // 8, fmt)
        else:
            vals = list(struct.unpack(f"{self.bo}{n}{fmt}", raw))
        self._tiles[key] = vals
        return vals

    def sample(self, points, level=0):
        """قيم خام للنقاط [[lon, lat], ...] من المستوى level. None خارج الملف أو في بلاطة فارغة."""
        ifd = self.ifds[level]
        scale = self.ifds[0]["width"] / ifd["width"]
        rx, ry = self.res[0] * scale, self.res[1] * scale
        tw, th = ifd["tile_w"], ifd["tile_h"]
        if ifd.get("strips"):
            rows = {r // th for _, lat in points if 0 <= (r := int((self.origin[1] - lat) / ry)) < ifd["height"]}
            if len(rows) > 1:
                self._prefetch_strips(ifd, rows)
        out = []
        for lon, lat in points:
            col = int((lon - self.origin[0]) / rx)
            row = int((self.origin[1] - lat) / ry)
            if not (0 <= col < ifd["width"] and 0 <= row < ifd["height"]):
                out.append(None)
                continue
            tile = self._tile(level, col // tw, row // th)
            out.append(None if tile is None else tile[(row % th) * tw + col % tw])
        return out

    @property
    def nodata(self):
        v = self.ifds[0].get("nodata")
        try:
            return float(v) if v not in (None, "") else None
        except ValueError:
            return None
