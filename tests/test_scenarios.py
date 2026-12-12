"""اختبارات سيناريوهات شاملة (المرحلة 9): من ملفات Cache إلى خط المعالجة إلى الإنذار وCAP.

تُكتب بيانات اصطناعية بدالة الحفظ الحقيقية (sources._save) في مجلد مؤقت، فتُختبر الصلاحية
والتوقع المنتهي والتغطية وسجل الإنذارات والمهام وملفات CAP كما في التشغيل الفعلي، دون شبكة.
"""
import json
import math
import random
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agews import cache as C  # noqa: E402
from agews import pipeline, protocols, report  # noqa: E402
from agews import sources as S  # noqa: E402

CFG = protocols.attach(json.loads((ROOT / "config" / "hazards.json").read_text("utf-8")))
GCFG = json.loads((ROOT / "config" / "governorates.json").read_text("utf-8"))
GOV = {"id": "kirkuk", "name": "كركوك", "zone": "north_rainfed", "pilot": True, "lat": 35.47, "lon": 44.39, "river_point": None}
NS = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
# تاريخ ثابت في الشتاء: السيناريوهات لا تعتمد على يوم التشغيل
TODAY = date(2027, 1, 10)
NOW = datetime(2027, 1, 10, 6, 0)


def archive(end, seed=1):
    """سجل يومي اصطناعي بموسمية معقولة لشمال العراق."""
    rng = random.Random(seed)
    t, d = [], date(1991, 1, 1)
    while d <= end:
        t.append(d.isoformat())
        d += timedelta(days=1)
    doy = [date.fromisoformat(x).timetuple().tm_yday for x in t]
    season = [math.cos(2 * math.pi * (k - 15) / 365) for k in doy]   # 1 في الشتاء، −1 في الصيف
    return {
        "time": t,
        "precipitation_sum": [max(0.0, rng.gauss(1.2 * max(s, 0), 2)) for s in season],
        "et0_fao_evapotranspiration": [max(0.1, 5 - 4 * s + rng.gauss(0, 0.5)) for s in season],
        "temperature_2m_max": [30 - 17 * s + rng.gauss(0, 2) for s in season],
        "temperature_2m_min": [15 - 13 * s + rng.gauss(0, 2.5) for s in season],
        "soil_moisture_0_to_7cm_mean": [min(0.45, max(0.05, 0.2 + 0.12 * s + rng.gauss(0, 0.03))) for s in season],
        "soil_moisture_7_to_28cm_mean": [0.22] * len(t),
    }


def forecast(start, tmin, tmax=15.0, rh=40.0, n=16):
    t = [(start + timedelta(days=i)).isoformat() for i in range(n)]
    return {"time": t, "temperature_2m_max": [tmax] * n, "temperature_2m_min": list(tmin) + [5.0] * (n - len(tmin)),
            "relative_humidity_2m_min": [rh] * n, "precipitation_sum": [0.0] * n}


class Scenario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.cache, self.state, self.site = base / "cache", base / "state", base / "site"
        self.patches = [mock.patch.object(S, "CACHE", self.cache), mock.patch.object(C, "CACHE", self.cache)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def put(self, kind, obj):
        S._save(f"{kind}_{GOV['id']}", obj)

    def approve(self):
        """لجنة التفعيل توافق على كل مهام التأكيد المفتوحة."""
        tasks = json.loads((self.state / "action_tasks.json").read_text("utf-8"))
        rows = [f"{t['id']},منفذ,{NOW + timedelta(hours=1)},لجنة," for t in tasks if t["kind"] == "confirm" and t["closed"] is None]
        (self.state / "status.csv").write_text("task_id,status,date,reporter,note\n" + "\n".join(rows) + "\n", "utf-8")

    def run_once(self, when=None):
        r = pipeline.run_governorate(GOV, CFG, {}, offline=True, today=TODAY)
        data = {"generated": (when or NOW).isoformat(timespec="minutes"), "results": [r],
                "today": TODAY.isoformat(), "demo": False}
        with mock.patch("builtins.print"):
            report.build(data, CFG, GCFG, self.site, status_paths=[self.state / "status.csv"], store_dir=self.state, approvers={"لجنة"})
        return data, r

    def cap_files(self):
        return sorted((self.site / "cap").glob("*.xml"))

    # 1) توقف كل المصادر: لا قيمة تُعرض "عادي"، ولا إنذار، ولا CAP
    def test_all_sources_down(self):
        data, r = self.run_once()
        self.assertIsNone(r["overall"])
        self.assertEqual(r["coverage"]["status"], "none")
        for hz in ("drought", "heat", "frost", "livestock_heat", "dust"):
            self.assertTrue(r["hazards"][hz]["no_data"], hz)
            self.assertIsNone(r["hazards"][hz]["level"], hz)
        self.assertEqual(data["alerts"], [])
        self.assertEqual(self.cap_files(), [])
        self.assertIn("pests", r["coverage"]["missing_manual"])        # لا بلاغ ≠ لا خطر

    # 2) صقيع نادر محلياً: إنذار كامل السجل، ومهمة تأكيد، وCAP صالح
    def test_rare_frost_produces_full_alert_and_valid_cap(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", forecast(TODAY, [-18.0, -16.0]))
        data, r = self.run_once()
        fr = r["hazards"]["frost"]
        self.assertEqual(fr["level"], 3, fr.get("indicators"))
        self.assertGreaterEqual(fr["indicators"]["winter_cold_rp"], 10)
        a = next(x for x in data["alerts"] if x["hazard_id"] == "frost")
        self.assertEqual(a["confidence"], "منخفضة")                      # مهارة توقع برد الشتاء مقيسة ومنخفضة
        self.assertIn("المحاصيل", a["domains"])
        self.assertIn("بانتظار", a["review"])
        frost = [t for t in data["action_tasks"] if t["hazard_id"] == "frost"]
        self.assertTrue(any(t["kind"] == "confirm" for t in frost))
        self.assertFalse([t for t in frost if t["kind"] == "action" and t["level"] >= 2])   # لا إجراء قبل الموافقة
        self.assertEqual(self.cap_files(), [])
        self.approve()
        self.run_once(NOW + timedelta(hours=2))
        caps = self.cap_files()
        self.assertEqual(len(caps), 1)
        root = ET.parse(caps[0]).getroot()                              # XML سليم
        info = root.find("c:info", NS)
        self.assertEqual(root.find("c:status", NS).text, "Test")
        self.assertEqual(info.find("c:certainty", NS).text, "Unknown")
        self.assertEqual(info.find("c:severity", NS).text, "Extreme")
        self.assertIsNotNone(info.find("c:expires", NS))
        names = [p.find("c:valueName", NS).text for p in info.findall("c:parameter", NS)]
        self.assertIn("confidence", names)
        self.assertIn("review_status", names)
        # ترتيب عناصر info وفق مخطط CAP 1.2
        order = [e.tag.split("}")[1] for e in info]
        self.assertLess(order.index("certainty"), order.index("expires"))
        self.assertLess(order.index("expires"), order.index("headline"))
        self.assertLess(order.index("instruction"), order.index("parameter"))
        self.assertLess(order.index("parameter"), order.index("area"))

    # 3) توقع منتهي الصلاحية لا يُقيَّم كأنه للأيام القادمة
    def test_expired_forecast_is_not_used(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", forecast(TODAY - timedelta(days=20), [-18.0]))
        _, r = self.run_once()
        for hz in ("heat", "frost", "livestock_heat"):
            self.assertTrue(r["hazards"][hz]["no_data"], hz)
            self.assertTrue(any("أفق التوقع انتهى" in x for x in r["hazards"][hz]["reasons"]), hz)
        self.assertIsNotNone(r["hazards"]["drought"]["level"])         # الرصد التاريخي ما زال صالحاً

    # 4) توقع لم يتحقق: الإنذار ينتهي، والمهام تُلغى، ويُسجَّل الانتهاء
    def test_forecast_that_did_not_materialise(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", forecast(TODAY, [-18.0]))
        d1, _ = self.run_once(NOW)
        self.assertTrue(any(a["hazard_id"] == "frost" for a in d1["alerts"]))
        self.put("fc16", forecast(TODAY, [3.0]))
        d2, r2 = self.run_once(NOW + timedelta(days=1))
        self.assertEqual(r2["hazards"]["frost"]["level"], 0)
        self.assertFalse(any(a["hazard_id"] == "frost" for a in d2["alerts"]))
        self.assertTrue(any(e["change"] == "انتهى" for e in d2["alerts_log"]))
        frost_tasks = [t for t in d2["action_tasks"] if t["hazard_id"] == "frost"]
        self.assertTrue(frost_tasks and all(t["closed"] for t in frost_tasks))
        self.assertTrue(all(t["status"] == protocols.CANCELLED for t in frost_tasks))
        self.assertEqual(self.cap_files(), [])

    # 4ب) انقطاع بيانات خطر قائم: المهام تبقى مفتوحة، ولا يُسجَّل "انتهى"، ويعود الإنذار بمعرّفه
    def test_outage_during_an_active_alert(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        self.put("fc16", forecast(TODAY, [-18.0]))
        d1, _ = self.run_once(NOW)
        (self.cache / f"fc16_{GOV['id']}.json").rename(self.cache / "hidden.json")
        (self.cache / f"fc16_{GOV['id']}.meta.json").unlink()
        d2, r2 = self.run_once(NOW + timedelta(days=1))
        self.assertIsNone(r2["hazards"]["frost"]["level"])
        self.assertFalse([a for a in d2["alerts"] if a["hazard_id"] == "frost"])
        tasks = [t for t in d2["action_tasks"] if t["hazard_id"] == "frost"]
        self.assertTrue(tasks and all(t["closed"] is None for t in tasks))
        self.assertFalse(any(e["change"] == "انتهى" for e in d2["alerts_log"]))
        self.put("fc16", forecast(TODAY, [-18.0]))
        d3, _ = self.run_once(NOW + timedelta(days=2))
        frost = lambda d: [a["id"] for a in d["alerts"] if a["hazard_id"] == "frost"]  # noqa: E731
        self.assertEqual(frost(d1), frost(d3))
        self.assertEqual(len([t for t in d3["action_tasks"] if t["hazard_id"] == "frost"]), len(tasks))   # لا مهام مكررة

    # 5) سجل متأخر: يُقيَّم ويُوسم متأخراً
    def test_stale_archive_is_flagged(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=120)))
        _, r = self.run_once()
        self.assertIn("drought", r["coverage"]["stale"])
        self.assertTrue(r["hazards"]["drought"]["stale_data"])

    # 6) الصحة البشرية خارج النطاق حتى مع وجود بيانات لها
    def test_human_health_never_alerts(self):
        self.put("archive_era5land", archive(TODAY - timedelta(days=5)))
        data, r = self.run_once()
        self.assertNotIn("health", r["hazards"])
        self.assertFalse(any(a["hazard_id"] == "health" for a in data["alerts"]))
        self.assertNotIn("health", data["action_kpis"]["by_status"])


if __name__ == "__main__":
    unittest.main()
