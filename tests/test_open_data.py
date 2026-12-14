"""أسعار WFP ومقارنة المحطات: النتائج محفوظة بمصدرها وترخيصها، ولا تدخل في الحساب."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class OpenDataTest(unittest.TestCase):
    def test_prices_cite_source_and_licence(self):
        d = json.loads((ROOT / "config/impact_context/wfp_prices.json").read_text("utf-8"))
        self.assertEqual(d["source"]["licence"], "CC BY-IGO")
        self.assertIn("Rice", d["commodities"])
        self.assertTrue(all(v["unit"] == "IQD" for v in d["commodities"].values()))

    def test_station_comparison_is_pooled_from_station_rows(self):
        d = json.loads((ROOT / "config/station_era5_comparison.json").read_text("utf-8"))
        self.assertEqual(d["pooled"]["days"], sum(v["days"] for v in d["stations"].values()))
        self.assertEqual(d["source"], "NOAA NCEI GSOD")

    def test_not_used_by_the_engine(self):
        for f in (ROOT / "agews").glob("*.py"):
            s = f.read_text("utf-8")
            self.assertNotIn("wfp_prices", s, f.name)
            self.assertNotIn("station_era5_comparison", s, f.name)


if __name__ == "__main__":
    unittest.main()
