"""اختبار سكربت عالم التوقع (قياس فقط)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import verify_forecast_world as FW  # noqa: E402


class Stats(unittest.TestCase):
    def test_bias_and_mae(self):
        self.assertEqual(FW._stats([1.0, -1.0, 3.0]), {"bias": 1.0, "mae": 1.67})

    def test_empty(self):
        self.assertIsNone(FW._stats([]))

    def test_missing_files_give_none(self):
        self.assertIsNone(FW.one("nowhere", Path("/nonexistent")))


if __name__ == "__main__":
    unittest.main()
