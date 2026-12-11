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

    def test_measurement_must_match_registered_station(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "baghdad",
            "variables": "hydro.water_level;hydro.discharge", "status": "ACTIVE",
            "active_from": "2020-01-01", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)

    def test_measurement_from_unregistered_station_is_rejected(self):
        station = {
            "source_system": "hydro-portal", "station_id": "OTHER-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "baghdad",
            "variables": "hydro.discharge", "status": "ACTIVE",
            "active_from": "2020-01-01", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertFalse(accepted)
        self.assertTrue(any("غير موجودة في سجل المحطات" in x for x in rejected[0]["reasons"]))

    def test_measurement_must_match_station_governorate_and_variable(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "basra",
            "variables": "hydro.water_level", "status": "ACTIVE",
            "active_from": "2020-01-01", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertFalse(accepted)
        reasons = " ".join(rejected[0]["reasons"])
        self.assertIn("المحافظة الواردة لا تطابق", reasons)
        self.assertIn("المتغير غير مسجل", reasons)

    def test_inactive_station_cannot_supply_current_observation(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "baghdad",
            "variables": "hydro.discharge", "status": "INACTIVE",
            "active_from": "2020-01-01", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertFalse(accepted)
        self.assertTrue(any("ليست في حالة ACTIVE" in x for x in rejected[0]["reasons"]))

    def test_measurement_must_match_station_owner(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة البيئة", "governorate_id": "baghdad",
            "variables": "hydro.discharge", "status": "ACTIVE",
            "active_from": "2020-01-01", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertFalse(accepted)
        self.assertTrue(any("الجهة المالكة" in x for x in rejected[0]["reasons"]))

    def test_measurement_must_fall_within_station_active_period(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "baghdad",
            "variables": "hydro.discharge", "status": "ACTIVE",
            "active_from": "2026-12-12", "active_to": "",
        }
        accepted, rejected = validate_rows([row()], self.variables, self.gov_ids, now=NOW, stations=[station])
        self.assertFalse(accepted)
        self.assertTrue(any("يسبق تاريخ بدء تشغيل" in x for x in rejected[0]["reasons"]))

    def test_station_active_dates_use_iraq_local_timezone(self):
        station = {
            "source_system": "hydro-portal", "station_id": "TIG-001",
            "source_org": "وزارة الموارد المائية", "governorate_id": "baghdad",
            "variables": "hydro.discharge", "status": "ACTIVE",
            "active_from": "2026-12-11", "active_to": "",
        }
        # 22:00 UTC on 10 December is 01:00 on 11 December in Baghdad.
        accepted, rejected = validate_rows(
            [row(observed_at="2026-12-10T22:00:00Z")],
            self.variables, self.gov_ids, now=NOW, stations=[station],
        )
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)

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

    def test_validate_file_requires_and_checks_station_inventory(self):
        station_fields = [
            "station_id", "source_org", "source_system", "station_name", "governorate_id",
            "district", "latitude", "longitude", "elevation_m", "variables", "status",
            "license", "active_from", "active_to",
        ]
        station_row = {
            "station_id": "TIG-001", "source_org": "وزارة الموارد المائية",
            "source_system": "hydro-portal", "station_name": "محطة دجلة",
            "governorate_id": "baghdad", "district": "الكرخ", "latitude": "33.31",
            "longitude": "44.37", "elevation_m": "34", "variables": "hydro.discharge",
            "status": "ACTIVE", "license": "اتفاق تجريبي", "active_from": "2020-01-01", "active_to": "",
        }
        from agews.ingest import validate_file
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            station_path = tmp / "stations.csv"
            obs_path = tmp / "observations.csv"
            with station_path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=station_fields)
                writer.writeheader()
                writer.writerow(station_row)
            with obs_path.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(row().keys()))
                writer.writeheader()
                writer.writerow(row())
            accepted, rejected = validate_file(obs_path, now=NOW, station_registry_path=station_path)
            self.assertEqual(len(accepted), 1)
            self.assertFalse(rejected)

    def test_file_schema_is_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("date,value\n2026-12-11,4\n", encoding="utf-8")
            with self.assertRaises(Exception):
                validate_file(path, now=NOW)


if __name__ == "__main__":
    unittest.main()
