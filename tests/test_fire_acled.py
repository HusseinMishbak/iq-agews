import tempfile
import unittest
from datetime import date
from pathlib import Path

import verify_fire_acled as V


class Acled(unittest.TestCase):
    def test_load_maps_admin1_and_dedups_days(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.csv"
            p.write_text("id,date,admin1,lat,lon,geo_precision\n1,19-05-31,Kirkuk,35.7,44.1,2\n2,19-05-31,Kirkuk,35.8,44.2,1\n"
                         "3,20-05-15,Salah ,34.2,44.1,1\n4,20-05-15,Unknown,0,0,1\n", "utf-8")
            self.assertEqual(V.load_events(p), {("kirkuk", date(2019, 5, 31)), ("salahaddin", date(2020, 5, 15))})

    def test_score_pod_with_tolerance_and_chance(self):
        lv = {"g": {date(2020, 5, d): 0 for d in range(1, 32)}}
        lv["g"][date(2020, 5, 10)] = 2
        ev = {("g", date(2020, 5, 12)), ("g", date(2020, 5, 25)), ("x", date(2020, 5, 1))}
        s = V.score(lv, ev)
        self.assertEqual((s["events_total"], s["events_scored"]), (3, 2))
        self.assertEqual((s["2"]["hits"], s["2"]["pod"]), (1, 0.5))
        self.assertEqual(s["2"]["chance"], round(7 / 31, 2))
        self.assertEqual(s["3"]["hits"], 0)


if __name__ == "__main__":
    unittest.main()
