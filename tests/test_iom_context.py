"""أرقام IOM المنقولة: مجموعها يطابق التقرير، ولكل رقم صفحة، وهي سياق لا يدخل في الحساب."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = json.loads((ROOT / "config/impact_context/iom_climate_displacement_2023.json").read_text("utf-8"))
C = json.loads((ROOT / "config/impact_context/iom_vs_drought.json").read_text("utf-8"))


class IomContextTest(unittest.TestCase):
    def test_yearly_families_sum_to_the_report_total(self):
        years = {k: v for k, v in D["families_by_year"].items() if not k.startswith("_")}
        self.assertEqual(sum(years.values()), D["total"]["families"])
        self.assertEqual(D["total"]["individuals"], 55290)

    def test_every_block_cites_a_page(self):
        self.assertIn("page", D["total"])
        for k in ("families_by_year", "families_by_origin_governorate", "depopulation_pct_by_governorate"):
            self.assertIn("صفحة", D[k]["_note"])
        self.assertTrue(all("page" in x for x in D["later_figures"]))

    def test_governorate_ids_are_known(self):
        ids = {g["id"] for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]}
        for k in ("families_by_origin_governorate", "depopulation_pct_by_governorate"):
            self.assertTrue({x for x in D[k] if not x.startswith("_")} <= ids)

    def test_comparison_covers_the_same_years(self):
        self.assertEqual([r["year"] for r in C["rows"]], sorted(k for k in D["families_by_year"] if not k.startswith("_")))

    def test_not_used_by_the_engine(self):
        for f in (ROOT / "agews").glob("*.py"):
            self.assertNotIn("impact_context", f.read_text("utf-8"), f.name)


if __name__ == "__main__":
    unittest.main()
