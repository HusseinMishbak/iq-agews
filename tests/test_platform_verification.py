"""اختبارات سكربتات التحقق من مكونات المنصة: ضبط الجودة، وCAP، والنشرة (قياس فقط)."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import verify_bulletin as VB  # noqa: E402
import verify_cap_lifecycle as VC  # noqa: E402
import verify_ingest_qc as VQ  # noqa: E402

GOOD = """<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
  <identifier>IQAG-basra-heat-1</identifier>
  <sender>iq-agews-prototype</sender>
  <sent>2026-12-15T06:00:00+03:00</sent>
  <status>Test</status>
  <msgType>Alert</msgType>
  <scope>Restricted</scope>
  <restriction>test</restriction>
  <info>
    <language>ar</language>
    <category>Met</category>
    <event>x</event>
    <urgency>Future</urgency>
    <severity>Moderate</severity>
    <certainty>Possible</certainty>
    <effective>2026-12-15T06:00:00+03:00</effective>
    <expires>2026-12-20T23:59:00+03:00</expires>
    <area>
      <areaDesc>البصرة</areaDesc>
      <polygon>30.0,47.0 30.5,47.0 30.5,47.5 30.0,47.0</polygon>
    </area>
  </info>
</alert>"""


class CapChecker(unittest.TestCase):
    def test_valid_message_passes(self):
        self.assertEqual(VC.check_message(ET.fromstring(GOOD.split("\n", 1)[1]), set()), [])

    def test_every_known_distortion_is_caught(self):
        res = VC.checker_selftest(ET.fromstring(GOOD.split("\n", 1)[1]))
        self.assertTrue(all(res.values()), res)

    def test_reference_to_unsent_message_is_caught(self):
        m = ET.fromstring(GOOD.split("\n", 1)[1])
        m.find(VC.NS + "msgType").text = "Update"
        ref = ET.SubElement(m, VC.NS + "references")
        ref.text = "iq-agews-prototype,IQAG-x,2026-12-14T06:00:00+03:00"
        m.remove(ref)
        m.insert(8, ref)
        self.assertTrue(any("references" in e for e in VC.check_message(m, set())))
        self.assertFalse(any("references" in e for e in VC.check_message(
            m, {("iq-agews-prototype", "IQAG-x", "2026-12-14T06:00:00+03:00")})))


class QcFaults(unittest.TestCase):
    def test_flagging_follows_qc_ranges(self):
        self.assertTrue(VQ._flagged("temperature_2m_max", 40 + 273.15))      # كلفن يُكشف
        self.assertFalse(VQ._flagged("temperature_2m_max", 40 + 15))         # قفزة داخل المدى لا تُكشف
        self.assertTrue(VQ._flagged("precipitation_sum", -0.1))

    def test_frost_contingency(self):
        c = VQ._cont([(-1, -2), (1, -1), (-1, 2), (5, 6)])
        self.assertEqual((c["frost_hits"], c["frost_false"], c["frost_misses"]), (1, 1, 1))


class QcWithoutStations(unittest.TestCase):
    def test_station_part_is_skipped_not_fatal(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            pooled, rows = VQ.tmin_vs_stations(Path(d), [{"id": "basra"}], {})
        self.assertEqual((pooled["days"], rows), (0, {}))


class BulletinNumbers(unittest.TestCase):
    def test_arabic_and_latin_digits_compare_equal(self):
        self.assertEqual(VB.nums("العظمى ٤٥٫٥ °م"), VB.nums("Tmax 45.5 °C"))
        self.assertNotEqual(VB.nums("45"), VB.nums("54"))


if __name__ == "__main__":
    unittest.main()
