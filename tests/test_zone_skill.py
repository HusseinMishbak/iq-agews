"""تحليل مهارة الجفاف حسب المنطقة: مجموعه يطابق الرقم الوطني المنشور، ولا يغيّر العتبات ولا القائمة المرجعية."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
Z = json.loads((ROOT / "config/zone_drought_skill.json").read_text("utf-8"))
V = json.loads((ROOT / "config/drought_validation.json").read_text("utf-8"))["current_configuration"]


class ZoneSkillTest(unittest.TestCase):
    def test_zones_add_up_to_the_published_national_counts(self):
        for period in ("to_split", "from_split", "all"):
            for m in ("tp", "fp", "fn", "tn"):
                self.assertEqual(sum(z[period][m] for z in Z["zones"].values()), V[period][m], (period, m))

    def test_every_governorate_is_in_exactly_one_zone(self):
        govs = [g for z in Z["zones"].values() for g in z["governorates"]]
        n = len(json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"])
        self.assertEqual((len(govs), len(set(govs))), (n, n))

    def test_sensitivity_seasons_have_sources_and_are_not_in_the_reference_list(self):
        ref = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]["drought"]["reference_droughts"]["seasons"]
        added = Z["sensitivity"]["added_seasons"]
        self.assertTrue(added)
        for season, source in added.items():
            self.assertNotIn(season, ref)              # تحليل حساسية فقط: القائمة المرجعية لم تُعدَّل
            self.assertTrue(source)

    def test_analysis_script_never_writes_the_thresholds(self):
        src = (ROOT / "zone_drought_skill.py").read_text("utf-8")
        self.assertNotIn("hazards.json\").write", src)
        self.assertNotIn("threshold_register", src)


if __name__ == "__main__":
    unittest.main()
