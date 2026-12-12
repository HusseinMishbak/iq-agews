"""اختبارات CHIRPS على الأراضي الزراعية: الطلب على دفعات، وnodata، والتجميع الشهري، والاتفاق، والثقة."""
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import alerts as AL  # noqa: E402
from agews import cache as C  # noqa: E402
from agews import chirps as CH  # noqa: E402
from agews import indicators as I  # noqa: E402
from agews import sources as S  # noqa: E402

REG = json.loads((ROOT / "config" / "indicator_registry.json").read_text("utf-8"))["indicators"]


class FakeServ:
    """يحاكي ClimateSERV: كل طلب يعيد قيمة ثابتة لكل يوم في مداه، مع يوم nodata."""
    def __init__(self):
        self.jobs, self.submits = {}, []

    def __call__(self, url, data=None):
        if url.endswith("submitDataRequest/"):
            from urllib.parse import parse_qs
            q = {k: v[0] for k, v in parse_qs(data.decode()).items()}
            jid = f"j{len(self.jobs)}"
            self.jobs[jid] = q
            self.submits.append(q)
            return json.dumps([jid])
        jid = url.split("id=")[1]
        if "Progress" in url:
            return "[100.0]"
        q = self.jobs[jid]
        a = date(*map(int, (q["begintime"][6:], q["begintime"][:2], q["begintime"][3:5])))
        b = date(*map(int, (q["endtime"][6:], q["endtime"][:2], q["endtime"][3:5])))
        rows, d = [], a
        while d <= b:
            v = -9999.0 if d == date(2000, 1, 1) else 1.0
            rows.append({"year": d.year, "month": d.month, "day": d.day, "value": {"avg": v}})
            d += timedelta(days=1)
        return json.dumps({"data": rows})


class ChirpsTest(unittest.TestCase):
    def test_geometry_from_cropland_points(self):
        g = CH.cropland_geometry("baghdad")
        self.assertEqual(g["type"], "MultiPolygon")
        ring = g["coordinates"][0][0]
        self.assertEqual(ring[0], ring[-1])
        self.assertIsNone(CH.cropland_geometry("nowhere"))

    def test_fetch_in_ten_year_chunks_and_nodata(self):
        fake = FakeServ()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(S, "CACHE", Path(d)), mock.patch.object(C, "CACHE", Path(d)):
            out = CH.fetch({"id": "baghdad", "name": "بغداد"}, today=date(2026, 12, 12), http=fake, sleep=lambda s: None, log=lambda m: None)
            self.assertEqual(len(fake.submits), 4)                       # 1991–2000، 2001–2010، 2011–2020، 2021–الآن
            self.assertEqual(out["time"][0], "1991-01-01")
            self.assertIsNone(out["precipitation_sum"][out["time"].index("2000-01-01")])
            again = CH.fetch({"id": "baghdad", "name": "بغداد"}, today=date(2027, 1, 10), http=fake, sleep=lambda s: None, log=lambda m: None)
            self.assertEqual(len(fake.submits), 4)                       # أقل من 90 يوماً على آخر قيمة: لا طلب
            self.assertEqual(len(again["time"]), len(out["time"]))

    def test_monthly_precip_and_agreement(self):
        daily = {"time": ["2020-02-01", "2020-02-02"], "precipitation_sum": [1.0, None]}
        m = I.monthly_precip(daily)
        self.assertEqual(m["2020-02"]["p"], 1.0)
        self.assertFalse(m["2020-02"]["complete"])
        keys = [f"{y}-{mm:02d}" for y in range(2000, 2010) for mm in range(1, 13)]
        a = {k: (-1.5 if i % 10 == 0 else 0.3) for i, k in enumerate(keys)}
        b = dict(a)
        ag = I.series_agreement(a, b)
        self.assertEqual((ag["r"], ag["drought_agreement"]), (1.0, 1.0))
        self.assertIsNone(I.series_agreement({k: 0 for k in keys[:30]}, {k: 0 for k in keys[:30]}))

    def test_chirps_changes_drought_confidence_with_reason(self):
        base = {"level": 2, "evidence": [{"level": 2, "met": True, "conditions": [{"ind": "sm_pct", "met": True}]}]}
        c0, _ = AL.confidence(base, REG)
        c_low, why_low = AL.confidence({**base, "chirps": {"spi3": 0.4, "month": "2026-09"}}, REG)
        c_same, why = AL.confidence({**base, "chirps": {"spi3": -1.6, "month": "2026-09"}}, REG)
        self.assertEqual(c0, "متوسطة")
        self.assertEqual(c_low, "منخفضة")
        self.assertTrue(any("لا يؤكد" in w for w in why_low))
        self.assertEqual(c_same, "متوسطة")                                 # الحد الأعلى قبل اعتماد العتبات
        self.assertTrue(any("يؤكد العجز" in w and "2026-09" in w for w in why))


if __name__ == "__main__":
    unittest.main()
