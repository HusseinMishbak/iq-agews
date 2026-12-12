"""دراسة الفترة المرجعية: الحساب حسب العقد، والصقيع غير المحسوب يبقى فارغاً لا صفراً."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import assess_baseline as A  # noqa: E402


class BaselineTest(unittest.TestCase):
    def test_share_of_days_by_period(self):
        years = [{"1995": [80, 10, 10, 0], "2022": [50, 0, 25, 25]}, {"1995": [100, 0, 0, 0]}]
        self.assertEqual(A.share(years, 2, 1991, 2000), 5.0)
        self.assertEqual(A.share(years, 3, 2021, 2025), 25.0)
        self.assertIsNone(A.share([{}], 1, 1991, 2000))

    def test_study_does_not_change_the_operational_baseline(self):
        self.assertEqual(json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))["base_period"], [1991, 2020])
        d = json.loads(A.OUT.read_text("utf-8"))["bases"]
        self.assertEqual(set(d), {"1991-2020", "1996-2025", "2006-2025"})
        self.assertTrue(all(v is None for v in d["2006-2025"]["frost"]["2"].values()))
        self.assertGreater(d["1996-2025"]["heat"]["2"]["2021-2025"], 2 * d["1996-2025"]["heat"]["2"]["2011-2020"])


if __name__ == "__main__":
    unittest.main()
