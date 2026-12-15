import json
import unittest
from datetime import date, timedelta
from pathlib import Path

import verify_fire_civil_defence as V
from verify_fire_mcd64 import spearman


def series(years, alerts=()):
    """مستوى 0 في أيار–حزيران من كل سنة، مع إنذارات {يوم: مستوى}."""
    s = {}
    for y in years:
        d = date(y, 5, 1)
        while d <= date(y, 6, 30):
            s[d] = 0
            d += timedelta(days=1)
    s.update(alerts)
    return s


WINS = {"w": {"start": "2019-05-08", "end": "2019-05-20", "national_count": 10,
              "governorates_with_fires": ["a", "b"], "counts": {"a": 5, "b": 1}}}


class CivilDefence(unittest.TestCase):
    def test_reference_is_fixed_and_counts_only(self):
        ref = json.loads((Path(V.__file__).parent / "config" / "fire_civil_defence_reference.json").read_text("utf-8"))
        w = ref["reference"]["windows"]
        self.assertEqual([w[k]["national_count"] for k in ("2019a", "2019b", "2020", "2024")], [329, 149, 121, 101])
        self.assertEqual(w["2019a"]["counts"], {"ninawa": 77, "salahaddin": 103, "kirkuk": 69, "diyala": 35})
        self.assertEqual(len(w["2019a"]["governorates_with_fires"]), 12)
        self.assertEqual(w["2024"]["counts"], {"ninawa": 20, "salahaddin": 15, "kirkuk": 15, "babil": 11})

    def test_window_coverage_rule(self):
        s = series([2019])
        self.assertEqual(len(V.window(s, date(2019, 5, 8), date(2019, 5, 20))), 13)
        for d in range(8, 12):                       # 4 أيام ناقصة من 13 = تغطية 69%
            del s[date(2019, 5, d)]
        self.assertIsNone(V.window(s, date(2019, 5, 8), date(2019, 5, 20)))
        self.assertIsNone(V.window({}, date(2019, 5, 8), date(2019, 5, 20)))

    def test_detection_hits_and_chance_from_other_years(self):
        lv = {"a": series([2018, 2019, 2020, 2021], {date(2019, 5, 10): 2, date(2020, 5, 9): 1}),
              "b": series([2018, 2019, 2020, 2021])}
        d = V.detection(lv, WINS)
        self.assertEqual((d["units"], d["not_covered"]), (2, []))
        self.assertEqual((d["1"]["hits"], d["2"]["hits"], d["3"]["hits"]), (1, 1, 0))
        self.assertEqual(d["1"]["rate"], 0.5)
        self.assertEqual(d["1"]["wilson95"], V.wilson(1, 2))
        # a: سنة واحدة من ثلاث أخرى فيها إنذار 1+، b: صفر؛ المتوسط 1/6
        self.assertEqual(d["1"]["chance"], round((1 / 3 + 0) / 2, 2))
        self.assertEqual(d["2"]["chance"], 0.0)

    def test_detection_reports_not_covered(self):
        d = V.detection({"a": series([2019, 2020])}, WINS)
        self.assertEqual((d["units"], d["not_covered"]), (1, [["w", "b"]]))

    def test_rank_and_national(self):
        lv = {"a": series([2019, 2020], {date(2019, 5, 10): 1, date(2019, 5, 11): 1}),
              "b": series([2019, 2020], {date(2019, 5, 12): 1}),
              "k": series([2019, 2020], {date(2019, 5, 12): 3})}
        r = V.rank(lv, WINS, spearman)["w"]
        self.assertEqual((r["n"], r["counts"], r["alert_days"], r["spearman"]), (2, [5, 1], [2, 1], None))
        n = V.national(lv, WINS, {"k"})
        self.assertEqual(n["governorates"], 2)
        self.assertEqual((n["w"]["alert_gov_days"], n["w"]["other_years"], n["w"]["years_at_or_above"]), (3, 1, 0))
        self.assertEqual(n["w"]["by_year"], {"2020": 0})

    def test_wilson(self):
        self.assertIsNone(V.wilson(0, 0))
        self.assertEqual(V.wilson(10, 12), [0.55, 0.95])


if __name__ == "__main__":
    unittest.main()
