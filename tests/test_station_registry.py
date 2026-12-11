import unittest
from agews.ingest import load_config, validate_station_registry_rows


def station(**overrides):
    row = {
        "station_id": "TIG-001",
        "source_org": "وزارة الموارد المائية",
        "source_system": "hydro-portal",
        "station_name": "محطة دجلة التجريبية",
        "governorate_id": "baghdad",
        "district": "الكرخ",
        "latitude": "33.31",
        "longitude": "44.37",
        "elevation_m": "34",
        "variables": "hydro.water_level;hydro.discharge",
        "status": "ACTIVE",
        "license": "اتفاق مشاركة بيانات تجريبي",
        "active_from": "2026-01-01",
        "active_to": "",
    }
    row.update(overrides)
    return row


class StationRegistryTests(unittest.TestCase):
    def setUp(self):
        variables, self.gov_ids = load_config()
        self.variables = set(variables)

    def test_valid_station_record(self):
        accepted, rejected = validate_station_registry_rows([station()], self.variables, self.gov_ids)
        self.assertEqual(len(accepted), 1)
        self.assertFalse(rejected)
        self.assertEqual(accepted[0]["governorate_id"], "baghdad")
        self.assertEqual(accepted[0]["variables"], "hydro.water_level;hydro.discharge")

    def test_station_outside_iraq_is_rejected(self):
        accepted, rejected = validate_station_registry_rows([station(latitude="51.5", longitude="44.3")], self.variables, self.gov_ids)
        self.assertFalse(accepted)
        self.assertTrue(any("النطاق الجغرافي" in x for x in rejected[0]["reasons"]))

    def test_unknown_variable_is_rejected(self):
        accepted, rejected = validate_station_registry_rows([station(variables="hydro.made_up")], self.variables, self.gov_ids)
        self.assertFalse(accepted)
        self.assertTrue(any("متغيرات غير موجودة" in x for x in rejected[0]["reasons"]))

    def test_duplicate_station_in_same_source_is_rejected(self):
        accepted, rejected = validate_station_registry_rows([station(), station()], self.variables, self.gov_ids)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(rejected), 1)
        self.assertTrue(any("مكرر" in x for x in rejected[0]["reasons"]))

    def test_end_date_before_start_date_is_rejected(self):
        accepted, rejected = validate_station_registry_rows([station(active_to="2025-01-01")], self.variables, self.gov_ids)
        self.assertFalse(accepted)
        self.assertTrue(any("يسبق" in x for x in rejected[0]["reasons"]))


if __name__ == "__main__":
    unittest.main()
