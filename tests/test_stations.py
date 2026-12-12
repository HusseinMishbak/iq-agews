import unittest

from agews import stations as ST

GSOD = '"STATION","DATE","MAX","MIN","TEMP_ATTRIBUTES"\n"1","2025-07-01"," 122.0","  86.0","24"\n"1","2025-07-02","9999.9","  86.0","24"\n"1","2025-07-03"," 120.0","  86.0"," 4"\n'


def psv(rows):
    return "DATE|temperature|temperature_Quality_Code\n" + "\n".join("|".join(r) for r in rows)


class StationTest(unittest.TestCase):
    def test_gsod_converts_units_and_drops_bad_days(self):
        self.assertEqual(ST.parse_gsod(GSOD), {"2025-07-01": (50.0, 30.0)})

    def test_hourly_uses_local_day_and_needs_enough_hours(self):
        rows = [(f"2025-06-30T{h:02d}:00:00", "30", "1") for h in range(21, 24)] + [(f"2025-07-01T{h:02d}:00:00", "48" if h == 12 else "35", "1") for h in range(21)]
        self.assertEqual(ST.parse_ghcnh(psv(rows)), {"2025-07-01": (48.0, 30.0)})
        self.assertEqual(ST.parse_ghcnh(psv(rows[:15])), {})

    def test_hourly_drops_failed_quality_and_impossible_values(self):
        rows = [(f"2025-07-01T{h:02d}:00:00", "35", "1") for h in range(21)]
        for bad in (("2025-07-01T12:30:00", "59", "3"), ("2025-07-01T12:30:00", "99", "1")):
            self.assertEqual(ST.parse_ghcnh(psv(rows + [bad])), {"2025-07-01": (35.0, 35.0)})


if __name__ == "__main__":
    unittest.main()
