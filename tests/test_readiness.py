"""اختبارات جاهزية المرحلة F: تمرين الاستعادة، وجاهزية إضافة محافظة."""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import daily  # noqa: E402
import restore_drill  # noqa: E402
from agews import pilot, readiness, restore  # noqa: E402

DAY = date(2027, 1, 5)


def shadow(store, levels):
    t = pilot.load()
    for i, lv in enumerate(levels):
        pilot.record({"generated": f"2027-01-0{i + 1}T06:00", "results": [
            {"id": "ninawa", "hazards": {"drought": {"level": lv, "data_month": "2026-12"}}}]}, t, store)
    return pilot.log_path(t, store)


class RestoreDrillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.live = self.tmp / "data"
        self.live.mkdir()
        (self.live / "forecast_log.json").write_text('{"a": 1}')
        (self.live / "alerts_log.json").write_text("[]")
        shadow(self.live / "pilot", [0, 1])
        self.backup = self.tmp / "backup"
        self.day = daily.backup(self.live, date(2027, 1, 4), dest=self.backup)

    def checks(self, **kw):
        return {n: (ok, d) for n, ok, d in restore.drill(self.day, self.live, daily.PRECIOUS, today=DAY, **kw)}

    def test_fresh_complete_backup_passes(self):
        c = self.checks()
        self.assertTrue(all(ok for ok, _ in c.values()), c)
        self.assertEqual(restore.latest(self.backup).name, "2027-01-04")

    def test_live_data_is_never_touched(self):
        before = {p: p.read_bytes() for p in self.live.rglob("*") if p.is_file()}
        self.checks()
        self.assertEqual(before, {p: p.read_bytes() for p in self.live.rglob("*") if p.is_file()})

    def test_old_incomplete_or_corrupt_backup_fails(self):
        self.assertFalse(self.checks(max_age_days=0)["عمر النسخة"][0])
        (self.live / "cap_state.json").write_text("{}")
        self.assertIn("cap_state.json", self.checks()["الاكتمال"][1])
        (Path(self.day) / "alerts_log.json").write_text("{not json")
        self.assertFalse(self.checks()["قراءة JSON"][0])

    def test_live_shadow_log_must_extend_the_backup(self):
        name = "سجل الظل drought-2026-27.jsonl"
        shadow(self.live / "pilot", [0, 1, 2])          # سجل جديد بعد النسخة: مقبول
        self.assertTrue(self.checks()[name][0])
        p = self.live / "pilot" / "drought-2026-27.jsonl"
        p.unlink()
        shadow(self.live / "pilot", [3])                 # أُعيدت كتابته من الصفر
        self.assertIn("ليس امتداداً", self.checks()[name][1])
        lines = p.read_text("utf-8").splitlines()
        p.write_text(lines[0].replace('"level":3', '"level":0') + "\n", "utf-8")
        self.assertIn("استعدها", self.checks()[name][1])

    def test_missing_shadow_backup_fails(self):
        shutil.rmtree(Path(self.day) / "pilot")
        self.assertEqual(self.checks()["سجل الظل drought-2026-27.jsonl"], (False, "لا نسخة منه"))

    def test_cli_reports_no_backup(self):
        self.assertEqual(restore_drill.main(["--day", str(self.tmp / "none")]), 1)


class GovernorateReadinessTest(unittest.TestCase):
    def test_existing_governorate_is_complete(self):
        r = readiness.governorate("sulaymaniyah", root=ROOT, cache=False)
        self.assertEqual(r["missing"], [])
        self.assertIn("config/boundaries/irq_adm1.geojson", r["covered"])

    def test_halabja_is_not_ready_and_overlaps_sulaymaniyah(self):
        r = readiness.governorate("halabja", root=ROOT, name_ar="حلبجة", cache=False)
        self.assertIn("config/governorates.json", r["missing"])
        self.assertIn("config/boundaries/irq_adm1.geojson", r["missing"])
        self.assertTrue(any("sulaymaniyah" in n for n in r["notes"]))

    def test_cache_patterns_are_checked_when_asked(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "data" / "cache"
            c.mkdir(parents=True)
            gids = [g["id"] for g in json.loads((ROOT / "config/governorates.json").read_text("utf-8"))["governorates"]]
            for g in gids:
                (c / f"fc16_{g}.json").write_text("{}")
            self.assertEqual(readiness.cache_patterns(c, gids), ["fc16_*.json"])
            self.assertEqual(readiness.missing_cache(c, gids, "halabja"), ["fc16_halabja.json"])
            self.assertEqual(readiness.missing_cache(c, gids, "ninawa"), [])


if __name__ == "__main__":
    unittest.main()
