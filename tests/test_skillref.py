import json
import tempfile
import unittest
from pathlib import Path

from agews import net
from agews import skillref as S

ROOT = Path(__file__).resolve().parent.parent
HEAD = "DATE|visibility|pres_wx_MW1|pres_wx_MW2|pres_wx_MW3"


def psv(rows):
    return "\n".join([HEAD] + ["|".join(r) for r in rows]) + "\n"


def day(date_utc, hours, extra=()):
    """تقرير لكل ساعة في القائمة، بلا طقس، ثم التقارير الإضافية."""
    return [(f"{date_utc}T{h:02d}:00:00", "10.0", "", "", "") for h in hours] + list(extra)


class Weather(unittest.TestCase):
    def test_dust_code_with_low_visibility_is_dust_day(self):
        rows = day("2024-05-01", range(0, 20), [("2024-05-01T09:00:00", "4.0", "DU:06", "", "")])
        out = S.parse_weather(psv(rows))
        self.assertEqual(out["2024-05-01"][1:], [True, False])

    def test_dust_code_with_good_visibility_is_not_dust_day(self):
        rows = day("2024-05-01", range(0, 20), [("2024-05-01T09:00:00", "8.0", "DU:07", "", "")])
        self.assertFalse(S.parse_weather(psv(rows))["2024-05-01"][1])

    def test_haze_is_not_dust(self):
        rows = day("2024-05-01", range(0, 20), [("2024-05-01T09:00:00", "2.0", "HZ:05", "", "")])
        self.assertFalse(S.parse_weather(psv(rows))["2024-05-01"][1])

    def test_storm_code_is_severe(self):
        rows = day("2024-05-01", range(0, 20), [("2024-05-01T09:00:00", "3.0", "", "DS:31", "")])
        self.assertEqual(S.parse_weather(psv(rows))["2024-05-01"][1:], [True, True])

    def test_very_low_visibility_is_severe(self):
        rows = day("2024-05-01", range(0, 20), [("2024-05-01T09:00:00", "0.8", "DU:06", "", "")])
        self.assertTrue(S.parse_weather(psv(rows))["2024-05-01"][2])

    def test_local_day_is_utc_plus_three(self):
        rows = [("2024-05-01T22:00:00", "3.0", "DU:07", "", "")]
        self.assertIn("2024-05-02", S.parse_weather(psv(rows)))

    def test_bare_numeric_code(self):
        rows = [("2024-05-01T09:00:00", "3.0", "07", "", "")]
        self.assertTrue(S.parse_weather(psv(rows))["2024-05-01"][1])


class Load(unittest.TestCase):
    CFG = {"stations": {"baghdad": {"ghcnh": "X1"}, "kirkuk": {"gsod": "1"}}}

    def test_short_days_dropped_and_cached(self):
        full = day("2024-05-01", range(0, 24), [("2024-05-01T09:00:00", "3.0", "DU:06", "", "")])
        short = day("2024-05-03", range(0, 5))
        calls = []

        def get(url):
            calls.append(url)
            if "2023" in url:
                raise net.HttpError(url, 404)
            return psv(full + short)

        with tempfile.TemporaryDirectory() as d:
            out = S.load_weather("baghdad", [2023, 2024], d, get=get, config=self.CFG)
            self.assertNotIn("2024-05-03", out)
            self.assertTrue(out["2024-05-01"][0])
            self.assertTrue((Path(d) / "station_ghcnhwx_X1_2024.json").exists())
            again = S.load_weather("baghdad", [2023, 2024], d, offline=True, config=self.CFG)
            self.assertEqual(again, out)
            self.assertEqual(len(calls), 2)

    def test_no_airport_station(self):
        self.assertEqual(S.load_weather("kirkuk", [2024], "/nonexistent", config=self.CFG), {})

    def test_server_error_raises(self):
        def get(url):
            raise net.HttpError(url, 500)
        with tempfile.TemporaryDirectory() as d, self.assertRaises(net.HttpError):
            S.load_weather("baghdad", [2024], d, get=get, config=self.CFG)


class Rules(unittest.TestCase):
    def test_rule_read_from_config(self):
        dust = json.loads((ROOT / "config/hazards.json").read_text("utf-8"))["hazards"]["dust"]
        rule = S.dust_level_rule(dust)
        self.assertEqual([r[0] for r in rule], [1, 2, 3])
        self.assertTrue(all(r[1] in ("p90", "p98", "p995") for r in rule))

    def test_cams_levels(self):
        rule = [(1, "p90", 1.4), (2, "p98", 1.3)]
        clim = {"p90": 100, "p98": 300}
        hist = {"time": ["d1", "d2", "d3", "d4"], "dust": [100, 150, 400, None]}
        self.assertEqual(S.cams_levels(hist, clim, rule), {"d1": 0, "d2": 1, "d3": 2})

    def test_auc(self):
        self.assertEqual(S.auc([3, 4], [1, 2]), 1.0)
        self.assertEqual(S.auc([1, 2], [1, 2]), 0.5)
        self.assertIsNone(S.auc([], [1]))

    def test_matched_frequency(self):
        m = S.matched_frequency([5, 1], [4, 0, 0])
        self.assertEqual(m, {"threshold_ratio": 4, "pod": 0.5})

    def test_tmin_bias_uses_only_training_period(self):
        pairs = [("i", "g", "2025-01-10", 2.0, 0.0)] * 70 + [("i", "g", "2025-08-10", 10.0, 0.0)] * 70
        b = S.tmin_bias(pairs, "2025-06-30")
        self.assertAlmostEqual(b["g", 1], 2.0)
        self.assertEqual(b["g", 8], 0.0)

    def test_tmin_bias_needs_enough_pairs(self):
        b = S.tmin_bias([("i", "g", "2025-01-10", 2.0, 0.0)] * 10, "2025-06-30")
        self.assertEqual(b["g", 1], 0.0)


if __name__ == "__main__":
    unittest.main()
