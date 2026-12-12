"""تحويل ERA5-Land الساعي إلى يومي، وET0 بمعادلة FAO-56."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import era5land as E  # noqa: E402


def hourly_csv(var, start_utc_day, values, hours=24):
    """CSV بصيغة CDS لـhours ساعة تبدأ من 21:00 UTC لليوم السابق (منتصف ليل بغداد)."""
    from datetime import datetime, timedelta
    t0 = datetime.fromisoformat(start_utc_day) - timedelta(hours=3)
    rows = [f"valid_time,{var},latitude,longitude"]
    for i in range(hours):
        v = values[i] if isinstance(values, list) else values
        rows.append(f"{(t0 + timedelta(hours=i)).isoformat(sep=' ')},{v},33.4,43.3")
    return (f"{var}.csv", "\n".join(rows) + "\n")


class FAO56Test(unittest.TestCase):
    def test_ra_example_8(self):
        self.assertAlmostEqual(E.ra_mj(-20, 246), 32.2, places=1)

    def test_et0_example_18(self):
        # بروكسل 6 يوليو: Tmax 21.5، Tmin 12.3، ea 1.409، u2 2.078، Rs 22.07، P 100.1 → ET0 ≈ 3.9
        self.assertAlmostEqual(E.et0_fao56(21.5, 12.3, 1.409, 2.078, 22.07, 100.1, 50.8, 187), 3.9, delta=0.05)

    def test_et0_never_negative(self):
        self.assertGreaterEqual(E.et0_fao56(2, -5, 0.5, 0.5, 0.5, 101, 36, 10), 0.0)


class DailyTest(unittest.TestCase):
    def test_local_day_aggregation(self):
        texts = [hourly_csv("tp", "2026-12-01", [0.001] + [-1e-9] * 23),   # 1 mm وقيم سالبة صغيرة
                 hourly_csv("t2m", "2026-12-01", [283.15 + i for i in range(24)]),
                 hourly_csv("swvl1", "2026-12-01", 0.2)]
        out = E.daily(E.parse_csvs(texts), 33.4)
        self.assertEqual(out["time"], ["2026-12-01"])
        self.assertEqual(out["precipitation_sum"], [1.0])
        self.assertEqual(out["temperature_2m_max"], [33.0])
        self.assertEqual(out["temperature_2m_min"], [10.0])
        self.assertEqual(out["soil_moisture_0_to_7cm_mean"], [0.2])
        self.assertEqual(out["et0_fao_evapotranspiration"], [None])  # متغيرات ET0 غير مكتملة

    def test_two_variables_in_one_file(self):
        """CDS يعيد u10 وv10 في ملف واحد، وd2m وt2m معاً."""
        rows = ["valid_time,d2m,t2m,latitude,longitude"]
        from datetime import datetime, timedelta
        t0 = datetime(2026, 11, 30, 21)
        rows += [f"{(t0 + timedelta(hours=i)).isoformat(sep=' ')},280.15,{290.15 + i},33.4,43.3" for i in range(24)]
        days = E.parse_csvs([("x.csv", "\n".join(rows))])
        self.assertEqual(len(days["2026-12-01"]["d2m"]), 24)
        self.assertEqual(len(days["2026-12-01"]["t2m"]), 24)

    def test_incomplete_day_is_none(self):
        out = E.daily(E.parse_csvs([hourly_csv("tp", "2026-12-01", 0.0, hours=20)]), 33.4)
        self.assertEqual(out["precipitation_sum"], [None])

    def test_full_et0_inputs(self):
        texts = [hourly_csv(v, "2026-07-01", val) for v, val in
                 (("t2m", 308.15), ("d2m", 278.15), ("sp", 100000), ("ssrd", 1.2e6), ("u10", 3), ("v10", 0))]
        et0 = E.daily(E.parse_csvs(texts), 33.4)["et0_fao_evapotranspiration"][0]
        self.assertTrue(5 < et0 < 15, et0)  # صيف عراقي حار وجاف


class FakeClient:
    url = "https://cds.test/api"

    def __init__(self, texts):
        self.texts, self.calls = texts, []

    def retrieve(self, dataset, inputs, log=None, max_wait=None):
        self.calls.append(inputs)
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n, t in self.texts:
                z.writestr(n, t)
        return buf.getvalue()


class SourceSelectionTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from unittest import mock
        from agews import cache as C
        from agews import sources as S
        self.S, self.C = S, C
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.p = [mock.patch.object(S, "CACHE", self.root), mock.patch.object(C, "CACHE", self.root)]
        for x in self.p:
            x.start()
        self.gov = {"id": "anbar", "name": "الأنبار", "lat": 33.4, "lon": 43.3}

    def tearDown(self):
        for x in self.p:
            x.stop()
        self.tmp.cleanup()

    def test_cds_fetch_writes_separate_cache_and_drops_edge_days(self):
        from datetime import date
        texts = [hourly_csv("tp", "2026-11-20", 0.0), hourly_csv("t2m", "2026-11-20", 290.0),
                 ("tp_edge.csv", "valid_time,tp,latitude,longitude\n2026-11-20 21:00:00,0.0,33.4,43.3\n")]
        c = FakeClient(texts)
        out = self.S.archive_daily_cds(self.gov, "2026-11-01", today=date(2026, 12, 11), client=c, log=lambda *_: None)
        self.assertEqual(out["time"], ["2026-11-20"])  # يوم 21 الناقص (ساعة واحدة) حُذف
        self.assertEqual(c.calls[0]["date"], ["2026-11-01/2026-12-03"])
        self.assertEqual(c.calls[0]["location"], {"longitude": 43.3, "latitude": 33.4})
        self.assertTrue((self.root / "archive_era5land_anbar.json").exists())
        self.assertFalse((self.root / "archive_era5_anbar.json").exists())
        meta = self.C.read_meta("archive_era5land_anbar", root=self.root)
        self.assertEqual(meta["source_id"], "cds_era5_land")

    def test_recent_cache_skips_cds(self):
        from datetime import date
        import json
        (self.root / "archive_era5land_anbar.json").write_text(json.dumps(
            {"time": ["2026-11-30"], "precipitation_sum": [0.0], "relative_humidity_2m_min": [40.0]}), "utf-8")
        c = FakeClient([])
        self.S.archive_daily_cds(self.gov, "1991-01-01", today=date(2026, 12, 11), client=c)
        self.assertEqual(c.calls, [])

    def test_cache_without_humidity_is_backfilled_from_start(self):
        from datetime import date
        import json
        (self.root / "archive_era5land_anbar.json").write_text(json.dumps(
            {"time": ["2026-11-30"], "precipitation_sum": [0.0]}), "utf-8")
        c = FakeClient([])
        try:
            self.S.archive_daily_cds(self.gov, "1991-01-01", today=date(2026, 12, 11), client=c)
        except Exception:
            pass                                      # FakeClient بلا بيانات؛ يكفي أن الطلب أُرسل من البداية
        self.assertEqual(len(c.calls), 1)
        self.assertTrue(json.dumps(c.calls[0], ensure_ascii=False).find("1991-01-01") >= 0)

    def test_pipeline_uses_one_source_only(self):
        from datetime import date
        from unittest import mock
        from agews import pipeline
        import json
        cfg = json.loads((ROOT / "config" / "hazards.json").read_text("utf-8"))
        gov = {**self.gov, "zone": "west", "pilot": True}
        with mock.patch.object(pipeline.CDS, "credentials", return_value=None):
            out = pipeline.run_governorate(gov, cfg, {}, offline=True, today=date(2026, 12, 11))
        self.assertEqual(out["archive_source"], "archive_era5")  # لا مفتاح ولا ملف CDS → Open-Meteo
        days = [f"2026-11-{d:02d}" for d in range(1, 31)]
        full = {"time": days, **{k: [0.0] * 30 for k in ("precipitation_sum", "et0_fao_evapotranspiration",
                                                          "temperature_2m_max", "soil_moisture_0_to_7cm_mean")}}
        (self.root / "archive_era5land_anbar.json").write_text(json.dumps(full), "utf-8")
        out = pipeline.run_governorate(gov, cfg, {}, offline=True, today=date(2026, 12, 11))
        self.assertEqual(out["archive_source"], "archive_era5land")
        self.assertNotIn("archive_era5", out["data_status"])


if __name__ == "__main__":
    unittest.main()
