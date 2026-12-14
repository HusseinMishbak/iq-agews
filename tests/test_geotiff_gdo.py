import io
import struct
import unittest
import zipfile

import verify_gdo as V
from agews import geotiff as GT


def lzw_encode(data):
    """مرمّز LZW بسيط بأسلوب TIFF لاختبار فك الضغط."""
    table = {bytes([i]): i for i in range(256)}
    codes, w, nxt, width = [256], b"", 258, 9
    widths = [9]
    for c in data:
        wc = w + bytes([c])
        if wc in table:
            w = wc
            continue
        codes.append(table[w]); widths.append(width)
        table[wc] = nxt; nxt += 1
        if nxt >= (1 << width) and width < 12:          # يطابق توقيت فك الضغط في TIFF
            width += 1
        if nxt >= 4093:                                   # الجدول ممتلئ: رمز مسح
            codes.append(256); widths.append(width)
            table = {bytes([i]): i for i in range(256)}
            nxt, width = 258, 9
        w = bytes([c])
    if w:
        codes.append(table[w]); widths.append(width)
    codes.append(257); widths.append(width)
    bits = "".join(format(c, f"0{n}b") for c, n in zip(codes, widths))
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def tiny_tiff(values, w, h, comp=5):
    raw = struct.pack(f"<{w * h}f", *values)
    body = lzw_encode(raw) if comp == 5 else raw
    entries = [(256, 3, 1, w), (257, 3, 1, h), (258, 3, 1, 32), (259, 3, 1, comp), (277, 3, 1, 1), (339, 3, 1, 3),
               (273, 4, 1, None), (278, 3, 1, h), (279, 4, 1, len(body)), (33550, 12, 3, None), (33922, 12, 6, None)]
    n = len(entries)
    ifd = 8
    extra = ifd + 2 + 12 * n + 4
    scale = struct.pack("<3d", 1.0, 1.0, 0.0)
    tie = struct.pack("<6d", 0, 0, 0, 40.0, 37.0, 0)
    data_off = extra + len(scale) + len(tie)
    out = b"II*\0" + struct.pack("<I", ifd) + struct.pack("<H", n)
    for tag, typ, cnt, val in entries:
        if tag == 273:
            val = data_off
        if tag == 33550:
            out += struct.pack("<HHII", tag, typ, cnt, extra); continue
        if tag == 33922:
            out += struct.pack("<HHII", tag, typ, cnt, extra + len(scale)); continue
        out += struct.pack("<HHI", tag, typ, cnt) + (struct.pack("<HH", val, 0) if typ == 3 else struct.pack("<I", val))
    return out + b"\0\0\0\0" + scale + tie + body


class Reader(unittest.TestCase):
    def test_lzw_roundtrip(self):
        for data in (b"", b"a", b"TOBEORNOTTOBEORTOBEORNOT" * 50, bytes(range(256)) * 40):
            self.assertEqual(GT.lzw_decode(lzw_encode(data)), data)

    def test_read_and_lookup(self):
        vals = [float(i) for i in range(12)]
        for comp in (1, 5):
            g, w, h, geo, nd = GT.read(tiny_tiff(vals, 4, 3, comp))
            self.assertEqual((w, h, geo), (4, 3, (40.0, 37.0, 1.0, 1.0)))
            self.assertEqual(GT.value_at(g, w, h, geo, 41.5, 35.5, nd), 5.0)       # الصف 1، العمود 1
            self.assertIsNone(GT.value_at(g, w, h, geo, 30.0, 35.5, nd))

    def test_rejects_non_tiff(self):
        with self.assertRaises(GT.GeoTiffError):
            GT.read(b"<html>")


class Gdo(unittest.TestCase):
    def test_extract_names_dates(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("spg03_m_wld_20230101_m.tif", tiny_tiff([float(i) for i in range(12)], 4, 3))
        out = V.extract(buf.getvalue(), [{"id": "g", "lon": 41.5, "lat": 35.5}])
        self.assertEqual(out, {"2023-01-01": {"g": 5.0}})

    def test_monthly_max_and_compare(self):
        mm = V.monthly_max({"2023-01-01": {"g": 1.0}, "2023-01-11": {"g": 3.0}, "2023-02-01": {"g": None}})
        self.assertEqual(mm, {"g": {"2023-01": 3.0}})
        ours = {"g": {"spi3": {}, "level": {"2023-01": 2, "2023-02": 0}}}
        r = V.risk_compare(ours, {"g": {"2023-01": 3.0, "2023-02": 2.0}})
        self.assertEqual((r["hits"], r["misses"], r["false_alarms"]), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
