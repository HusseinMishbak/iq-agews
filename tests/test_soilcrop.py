"""رطوبة التربة على النقاط الزراعية، بلا شبكة."""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from agews import cropmask
from agews import soilcrop as SC


class Client:
    """CDS وهمي: رطوبة ثابتة تساوي 0.1 + خط الطول/1000، للفترة المطلوبة."""

    def __init__(self):
        self.asked = []

    def retrieve(self, ds, inputs, log=None, max_wait=None):
        a, b = inputs["date"][0].split("/")
        self.asked.append((a, b))
        t, end = datetime.fromisoformat(a), datetime.fromisoformat(b) + timedelta(hours=23)
        rows = ["valid_time,swvl1,latitude,longitude"]
        v = 0.1 + inputs["location"]["longitude"] / 1000
        while t <= end:
            rows.append(f"{t.isoformat(sep=' ')},{v},33,44")
            t += timedelta(hours=1)
        return ("\n".join(rows) + "\n").encode()


class PointsTest(unittest.TestCase):
    def test_points_are_deterministic_real_and_weighted(self):
        for gid, pts in cropmask.load().items():
            a = SC.spread_points(pts)
            self.assertEqual(a, SC.spread_points(list(reversed(pts))), gid)
            self.assertEqual(len(a), SC.N_POINTS, gid)
            self.assertEqual(sum(w for _, w in a), len(pts), gid)
            self.assertTrue(all(p in pts for p, _ in a), gid)
            self.assertEqual(len({tuple(p) for p, _ in a}), SC.N_POINTS, gid)


class FetchTest(unittest.TestCase):
    def test_fetch_resumes_with_new_months_only(self):
        pts = [[44.0 + i, 33.0] for i in range(5)]
        SC_START, SC.START = SC.START, "2026-01-01"
        try:
            with tempfile.TemporaryDirectory() as d:
                c = Client()
                r = SC.fetch("x", pts, date(2026, 3, 20), c, d, log=lambda *_: None)
                self.assertEqual(len(c.asked), 5)
                self.assertEqual(set(r["points"][0]["monthly"]), {"2026-01", "2026-02"})
                SC.fetch("x", pts, date(2026, 3, 25), c, d, log=lambda *_: None)
                self.assertEqual(len(c.asked), 5)                       # لا شهر جديداً مكتملاً
                r = SC.fetch("x", pts, date(2026, 4, 20), c, d, log=lambda *_: None)
                self.assertEqual(c.asked[-1], ("2026-02-28", "2026-03-31"))
                self.assertEqual(max(r["points"][0]["monthly"]), "2026-03")
        finally:
            SC.START = SC_START


class PercentileTest(unittest.TestCase):
    @staticmethod
    def data(n=5, dry=2):
        """30 سنة؛ في آخرها نقاط dry جافة والبقية رطبة."""
        pts = []
        for i in range(n):
            m = {f"{y}-01": 0.2 + 0.001 * (y - 1991) for y in range(1991, 2021)}
            m["2021-01"] = 0.05 if i < dry else 0.4
            pts.append({"point": [44 + i, 33], "weight": 1, "monthly": m})
        return {"points": pts}

    def test_share_of_dry_cropland(self):
        pct, share = SC.percentiles(self.data(), [1991, 2020])
        self.assertEqual(share["2021-01"], 40)
        self.assertGreater(pct["2021-01"], 90)                        # المتوسط وحده يخفي خمسَي الأرض الجافة

    def test_month_missing_at_one_point_is_not_averaged(self):
        d = self.data()
        del d["points"][0]["monthly"]["2021-01"]
        self.assertNotIn("2021-01", SC.percentiles(d, [1991, 2020])[0])

    def test_too_few_points_gives_nothing(self):
        self.assertEqual(SC.percentiles(self.data(n=3), [1991, 2020]), ({}, {}))
        self.assertEqual(SC.percentiles(None, [1991, 2020]), ({}, {}))


if __name__ == "__main__":
    unittest.main()
