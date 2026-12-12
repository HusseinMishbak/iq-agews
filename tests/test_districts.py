"""الأقضية: جدول OCHA، والمطابقة المتسامحة مع الإملاء، وأثرها في قراءة البلاغات. بلا شبكة."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import districts as DI  # noqa: E402
from agews import manual  # noqa: E402

DOC = json.loads((ROOT / "config" / "districts.json").read_text("utf-8"))
GOVS = {g["id"] for g in json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))["governorates"]}


class TableTest(unittest.TestCase):
    def test_source_licence_and_coverage(self):
        self.assertEqual(DOC["_license"], "CC BY-IGO")
        self.assertIn("humdata.org", DOC["_url"])
        self.assertEqual(len(DOC["_sha256"]), 64)
        self.assertEqual({d["gov_id"] for d in DOC["districts"]}, GOVS)      # كل محافظة لها أقضية
        self.assertEqual(len({d["pcode"] for d in DOC["districts"]}), len(DOC["districts"]))
        for d in DOC["districts"]:
            self.assertTrue(DI.ARABIC.search(d["ar"]) and d["en"] and not DI.ARABIC.search(d["en"]), d)

    def test_no_two_districts_collide_after_normalising(self):
        seen = {}
        for d in DOC["districts"]:
            k = (d["gov_id"], DI.normalize(d["ar"]))
            self.assertNotIn(k, seen, (d, seen.get(k)))
            seen[k] = d


class MatchTest(unittest.TestCase):
    def test_spelling_variants_match(self):
        for typed in ("أبو الخصيب", "ابي الخصيب", "أبي الخصيب", "قضاء أبو الخصيب", "ابو الخصيب "):
            r, why = DI.match("basra", typed)
            self.assertEqual((r and r["en"], why), ("Abu Al-Khaseeb", None), typed)

    def test_wrong_governorate_and_unknown_are_explained(self):
        r, why = DI.match("basra", "الشطرة")
        self.assertIsNone(r)
        self.assertIn("dhiqar", why)
        r, why = DI.match("basra", "الكرادة")
        self.assertIsNone(r)
        self.assertIn("غير معروف", why)
        self.assertEqual(DI.match("basra", "  "), (None, None))


class ReportLoadTest(unittest.TestCase):
    HEAD = "date,governorate_id,indicator,value,source,reporter,note,report_status,subject,district,approved_by\n"

    def load(self, rows):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "obs.csv"
            p.write_text(self.HEAD + "".join(r.rstrip("\n") + ",ok\n" for r in rows), "utf-8")
            return manual.load([p], GOVS, {"ec_dsm", "pest_level"}, {"ec_dsm": 30, "pest_level": 30}, today=date(2027, 1, 15),
                               reporters={("x", "enter"), ("ok", "approve")})

    def test_matched_district_keeps_typed_text_and_adds_english(self):
        recs, issues, _ = self.load(["2027-01-14,basra,ec_dsm,6.5,MoWR,x,,,,أبو الخصيب\n"])
        r = recs["basra", "ec_dsm"]
        self.assertEqual((r["district"], r["district_en"], r["district_pcode"]), ("أبو الخصيب", "Abu Al-Khaseeb", "IRQ.002.001"))
        self.assertEqual(issues, [])

    def test_spelling_variants_are_one_site(self):
        # "لا إصابة" بإملاء آخر لاسم القضاء نفسه، وبتاريخ أحدث، تحل محل البلاغ الأقدم في الموقع نفسه
        recs, _, _ = self.load(["2027-01-10,salahaddin,pest_level,2,MoA,x,,confirmed,السونة,الشرقاط\n",
                                "2027-01-12,salahaddin,pest_level,0,MoA,x,,reported,السونة,قضاء الشرقاط\n"])
        self.assertEqual(recs["salahaddin", "pest_level"]["value"], 0)

    def test_unmatched_district_is_accepted_with_a_note(self):
        recs, issues, _ = self.load(["2027-01-14,basra,ec_dsm,4.0,MoWR,x,,,,الشطرة\n"])
        self.assertEqual(recs["basra", "ec_dsm"]["district"], "الشطرة")
        self.assertNotIn("district_en", recs["basra", "ec_dsm"])
        self.assertTrue(any("محافظة أخرى" in i for i in issues))

    def test_station_coordinates_are_not_matched(self):
        _, issues, _ = self.load(["2027-01-14,basra,ec_dsm,4.0,MoWR,x,,,,30.500;47.800\n"])
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
