"""اختبارات CHIRPS v3 على الأراضي الزراعية: الأولي والنهائي، وnodata، وحد الطلبات، والاتفاق، والثقة."""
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


class Inline:
    """منفّذ متزامن بدل العمليات."""
    def __init__(self, n):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def submit(self, f, *a):
        from concurrent.futures import Future
        r = Future()
        try:
            r.set_result(f(*a))
        except Exception as e:
            r.set_exception(e)
        return r


def index(*months, ext="cog"):
    return "".join(f'<a href="chirps-v3.0.{m}.{ext}">x</a>' for m in months) + '<a href="../">up</a>'


class ChirpsTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        p = mock.patch.object(CH, "CACHE", Path(t.name))
        p.start()
        self.addCleanup(p.stop)
        self.read = []

    def run_import(self, final, prelim, fail=()):
        def reader(url, pts, owner):
            self.read.append(url.rsplit("/", 1)[1])
            if any(f in url for f in fail):
                raise OSError("x")
            return {"baghdad": {"mean": 5.0 if "prelim" in url else 9.0, "n": 38}}
        return CH.import_archive(log=lambda *_: None, get=lambda u: index(*final) if u == CH.FINAL else index(*prelim, ext="tif"), reader=reader, pool=Inline)

    def test_final_replaces_preliminary_and_import_resumes(self):
        r = self.run_import(["1990.12", "2026.09", "2026.10"], ["2026.10", "2026.11"])
        self.assertEqual(self.read, ["chirps-v3.0.2026.09.cog", "chirps-v3.0.2026.10.cog", "chirps-v3.0.2026.11.tif"])   # قبل 1991 لا يُجلب، والنهائي يغني عن الأولي
        self.assertEqual((r["last"], r["prelim"]), ("2026-11", ["2026-11"]))
        self.assertTrue(CH.monthly_series()["baghdad"]["2026-11"]["prelim"])
        self.read.clear()
        self.run_import(["2026.09", "2026.10", "2026.11"], ["2026.11"])
        self.assertEqual(self.read, ["chirps-v3.0.2026.11.cog"])
        self.assertEqual(CH.monthly_series()["baghdad"]["2026-11"], {"p": 9.0, "complete": True, "prelim": False})

    def test_failed_month_is_reported_and_retried(self):
        self.assertEqual(self.run_import(["2026.09", "2026.10"], [], fail=["2026.09"])["failed"], ["2026-09"])
        self.assertNotIn("2026-09", CH.load())
        self.read.clear()
        self.run_import(["2026.09", "2026.10"], [])
        self.assertEqual(self.read, ["chirps-v3.0.2026.09.cog"])

    def test_data_for_old_cropland_points_is_not_used(self):
        self.run_import(["2026.10"], [])
        with mock.patch.object(CH.cropmask, "outdated", lambda *a: {"baghdad"}):
            self.assertEqual(CH.monthly_series(), {})
            self.read.clear()
            self.run_import(["2026.10"], [])
            self.assertEqual(len(self.read), 1)

    def test_month_mean_drops_nodata_and_sparse_governorates(self):
        class Fake:
            def __init__(self, url):
                pass

            def sample(self, pts, level):
                return [10.0, 20.0, 30.0, 40.0, -9999.0, float("nan"), None, 1.0]
        r = CH.read_month("u", [[0, 0]] * 8, ["a"] * 5 + ["b"] * 3, opener=Fake)
        self.assertEqual(r, {"a": {"mean": 25.0, "n": 4}})           # 80% صالحة تُقبل، و33% لا

    def test_rate_limit_waits_as_the_server_asks(self):
        import urllib.error
        waits, calls = [], []

        def fn():
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.HTTPError("u", 429, "x", {"Retry-After": "7"} if len(calls) == 1 else {}, None)
            return "ok"
        self.assertEqual(CH.patient(fn, sleep=waits.append), "ok")
        self.assertEqual(waits, [7, 120])

    def test_old_month_neither_confirms_nor_contradicts(self):
        self.assertTrue(CH.usable("2026-10", "2026-11"))
        self.assertFalse(CH.usable("2026-07", "2026-11"))
        base = {"level": 2, "evidence": [{"level": 2, "met": True, "conditions": [{"ind": "sm_pct", "met": True}]}]}
        old = {"spi3": 0.9, "month": "2026-07", "usable": False, "prelim": False}
        self.assertEqual(AL.confidence({**base, "chirps": old}, REG), AL.confidence(base, REG))
        why = AL.confidence({**base, "chirps": {**old, "month": "2026-11", "usable": True, "prelim": True}}, REG)[1]
        self.assertTrue(any("2026-11، أولي" in w for w in why))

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
