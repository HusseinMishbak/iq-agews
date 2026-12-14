"""تحقق THI: تحويل نقطة الندى إلى رطوبة، وقراءة GSOD، وأيام التجاوز."""
import unittest

import verify_thi as V


class TestThiVerification(unittest.TestCase):
    def test_rh_from_dewpoint(self):
        self.assertAlmostEqual(V.rh_from_dewpoint(20.0, 20.0), 100.0, places=6)
        # 40 °م ونقطة ندى 10 °م: نحو 17% (جداول Magnus)
        self.assertAlmostEqual(V.rh_from_dewpoint(40.0, 10.0), 16.7, delta=0.3)
        self.assertEqual(V.rh_from_dewpoint(10.0, 15.0), 100.0)   # لا تتجاوز التشبع

    def test_parse_skips_missing_and_sparse_days(self):
        text = ('"DATE","DEWP","DEWP_ATTRIBUTES","MAX","TEMP_ATTRIBUTES"\n'
                '"2024-07-01","50.0","24","104.0","24"\n'
                '"2024-07-02","9999.9"," 0","104.0","24"\n'
                '"2024-07-03","50.0","24","104.0"," 4"\n'
                '"2024-07-04","50.0","24","9999.9","24"\n')
        self.assertEqual(V.parse(text), {"2024-07-01": (40.0, 10.0)})

    def test_window_level_needs_three_day_run(self):
        hot = {"07": {1: 79, 2: 84, 3: 89}}
        days = ["2024-07-01", "2024-07-02", "2024-07-03"]
        rule = V.load_rule()
        self.assertEqual(V.window_level(rule, days, [80, 80, 80], hot), 1)
        self.assertEqual(V.window_level(rule, days, [80, 70, 80], hot), 0)
        self.assertEqual(V.window_level(rule, days, [90, 90, 90], hot), 3)
        # المستويات تُصعد بالتتابع: يوم شديد منفرد بلا تتابع المستوى 1 لا يطلق إنذاراً
        self.assertEqual(V.window_level(rule, days, [70, 90, 70], hot), 0)


if __name__ == "__main__":
    unittest.main()
