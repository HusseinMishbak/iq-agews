import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from agews.ingest import stage_result, validate_file, validate_rows, load_config


NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def row(**overrides):
    data = {
        "observed_at": "2026-12-11T08:00:00Z",
        "received_at": "2026-12-11T09:00:00Z",
        "source_org": "وزارة الموارد المائية",
        "source_system": "hydro-portal",
        "station_id": "TIG-001",
        "governorate_id": "baghdad",
        "district": "الكرخ",
        "variable": "hydro.discharge",
        "value": "125.5",
        "unit": "m3/s",
        "quality_flag": "GOOD",
        "license": "اتفاق مشاركة بيانات تجريبي",
        "source_record_id": "rec-001",
    }
    data.update(overrides)
    return data


class StationIngestTests(unittest.TestCase):
    def setUp(self):
        self.variables, self.gov_ids = load_config()

    def test_valid_record_is_normalized_and_not_promoted(self):
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW)
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)
        self.assertTrue(accepted[0]["eligible_for_indicator_review"])
        self.assertIsNone(accepted[0]["engine_indicator"])
        self.assertEqual(accepted[0]["observed_at"], "2026-12-11T08:00:00Z")

    def test_timezone_is_mandatory(self):
        accepted, rejected = validate_rows([row(observed_at="2026-12-11T08:00:00")], self.variables, self.gov_ids, now=NOW)
        self.assertFalse(accepted)
        self.assertIn("يجب أن يتضمن الوقت منطقة زمنية (مثل +03:00 أو Z)", rejected[0]["reasons"])

    def test_unit_mismatch_is_rejected(self):
        accepted, rejected = validate_rows([row(unit="km/h")], self.variables, self.gov_ids, now=NOW)
        self.assertFalse(accepted)
        self.assertTrue(any("الوحدة لا تطابق" in x for x in rejected[0]["reasons"]))

    def test_unknown_governorate_is_rejected(self):
        accepted, rejected = validate_rows([row(governorate_id="unknown")], self.variables, self.gov_ids, now=NOW)
        self.assertFalse(accepted)
        self.assertTrue(any("معرّف محافظة غير معروف" in x for x in rejected[0]["reasons"]))

    def test_duplicate_source_record_is_rejected(self):
        accepted, rejected = validate_rows([row(), row()], self.variables, self.gov_ids, now=NOW)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(rejected), 1)
        self.assertTrue(any("سجل مكرر" in x for x in rejected[0]["reasons"]))

    def test_suspect_record_is_staged_but_not_eligible_for_review(self):
        accepted, rejected = validate_rows([row(quality_flag="SUSPECT")], self.variables, self.gov_ids, now=NOW)
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)
        self.assertFalse(accepted[0]["eligible_for_indicator_review"])

    def test_future_observation_is_rejected(self):
        accepted, rejected = validate_rows([row(observed_at="2026-12-12T08:00:00Z")], self.variables, self.gov_ids, now=NOW)
        self.assertFalse(accepted)
        self.assertTrue(any("المستقبل" in x for x in rejected[0]["reasons"]))

    def test_staging_writes_quarantine_and_does_not_touch_alert_input(self):
        accepted, rejected = validate_rows([row(), row(value="999999999")], self.variables, self.gov_ids, now=NOW)
        with tempfile.TemporaryDirectory() as tmp:
            result = stage_result(Path("sample.csv"), accepted, rejected, Path(tmp))
            self.assertFalse(result["alert_engine_updated"])
            self.assertTrue((Path(tmp) / "sample_accepted.csv").exists())
            rejected_payload = json.loads((Path(tmp) / "sample_rejected.json").read_text(encoding="utf-8"))
            self.assertEqual(len(rejected_payload), 1)

    def test_file_schema_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("date,value\n2026-12-11,4\n", encoding="utf-8")
            with self.assertRaises(Exception):
                validate_file(path, now=NOW)


if __name__ == "__main__":
    unittest.main()
