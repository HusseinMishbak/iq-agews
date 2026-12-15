"""اختبارات: أثر المناخ المرجعي، والتحقق بمخطط CAP الرسمي (اختياري)، وقدرة تجربة الظل (قياس وحساب فقط)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import shadow_trial_power as SP  # noqa: E402
import verify_climatology_bias as CB  # noqa: E402
import verify_cap_lifecycle as VC  # noqa: E402


class ClimatologyBias(unittest.TestCase):
    def test_levels_follow_engine_return_periods(self):
        self.assertEqual([CB.level_rp(x) for x in (1.5, 2, 5, 9.9, 10, 50)], [0, 1, 2, 2, 3, 3])

    def test_contingency(self):
        c = CB.cont([True, True, False, False], [True, False, True, False])
        self.assertEqual((c["hits"], c["misses"], c["false"], c["pod"], c["far"]), (1, 1, 1, 0.5, 0.5))

    def test_winter_season_spans_new_year(self):
        self.assertEqual((CB.season("2020-12-31"), CB.season("2021-01-01"), CB.season("2021-03-01")), (2020, 2020, None))


class TrialPower(unittest.TestCase):
    def test_wilson_interval_narrows_with_more_events(self):
        lo5, hi5 = SP.wilson(0.6, 5)
        lo40, hi40 = SP.wilson(0.6, 40)
        self.assertLess(lo5, lo40)
        self.assertGreater(hi5, hi40)
        self.assertLessEqual(lo5, 0.6)

    def test_needed_is_monotonic_in_bound(self):
        self.assertLess(SP.needed(0.79, 0.4), SP.needed(0.79, 0.6))


class XsdOptional(unittest.TestCase):
    def test_xsd_check_is_skipped_without_messages_or_tool(self):
        r = VC.xsd_check([], "missing.xsd")
        self.assertTrue(r is None or r == (0, 0, []))


if __name__ == "__main__":
    unittest.main()
