import unittest
from datetime import date, timedelta

import verify_emdat as V


def series(years, hot):
    """مستوى يومي صفر، إلا الأيام في hot."""
    out = {}
    for y in years:
        d = date(y, 3, 1)
        while d.year == y and d.month < 5:
            out[d.isoformat()] = hot.get(d.isoformat(), 0)
            d += timedelta(days=1)
    return out


class Score(unittest.TestCase):
    def test_warned_against_chance(self):
        hot = {"2019-03-25": 3, "2015-03-26": 2}            # الحدث 2019 ملتقط، وسنة 2015 فيها إنذار بلا حدث
        daily = {"flood": {"g": series(range(2010, 2020), hot)}}
        events = [{"start": "2019-03-24", "end": "2019-04-02", "governorate_id": "g", "hazard": "flood", "source": "EM-DAT 2019-0141-IRQ"}]
        res, rows = V.score(events, daily)
        self.assertEqual(res["flood"]["2"]["warned"], 1)
        self.assertEqual(rows[0]["other_years"], 9)
        self.assertEqual(rows[0]["chance_L2"], round(1 / 9, 2))
        self.assertEqual(rows[0]["chance_L3"], 0.0)
        self.assertEqual(rows[0]["id"], "2019-0141-IRQ")

    def test_other_event_years_excluded_and_missing_data_skipped(self):
        daily = {"flood": {"g": series(range(2010, 2013), {})}}
        events = [{"start": "2011-03-10", "end": "2011-03-11", "governorate_id": "g", "hazard": "flood", "source": "EM-DAT a"},
                  {"start": "2012-03-10", "end": "2012-03-11", "governorate_id": "g", "hazard": "flood", "source": "EM-DAT b"},
                  {"start": "2012-03-10", "end": "2012-03-11", "governorate_id": "x", "hazard": "flood", "source": "EM-DAT c"}]
        _, rows = V.score(events, daily)
        self.assertEqual([r["other_years"] for r in rows], [1, 1])    # 2010 فقط لكل منهما
        self.assertEqual(len(rows), 2)

    def test_shift_handles_leap_day(self):
        self.assertEqual(V.shift(date(2020, 2, 29), 1), date(2021, 2, 28))


if __name__ == "__main__":
    unittest.main()
