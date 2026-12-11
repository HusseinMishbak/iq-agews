import unittest

from agews.nogp import _secure_portal_url, _normalize_dataset, FOCUS_DATASETS


class NOGPCatalogTests(unittest.TestCase):
    def test_only_nogp_urls_are_retained(self):
        self.assertEqual(
            _secure_portal_url("http://nogp.gov.iq/api/v1/datasets/97"),
            "https://nogp.gov.iq/api/v1/datasets/97",
        )
        self.assertIsNone(_secure_portal_url("https://example.com/data.csv"))
        self.assertIsNone(_secure_portal_url("javascript:alert(1)"))

    def test_water_quality_dataset_is_context_only(self):
        item = {
            "id": 97,
            "name": {"ar": "قاعدة بيانات نوعية المياه سنة 2024", "en": "Water Quality Database 2024"},
            "description": {"ar": "جداول 2024", "en": "2024 tables"},
            "organization": {"id": 32, "name": {"ar": "وزارة البيئة", "en": "Ministry of Environment"}},
            "category": {"name": {"ar": "البيئة", "en": "Environment"}},
            "updated_at": "2026-07-27T07:54:44Z",
            "resource_count": 17,
            "landing_page": "http://nogp.gov.iq/DatasetDetails.aspx?id=97",
        }
        ds = _normalize_dataset(item)
        self.assertEqual(ds["domain"], "water_quality")
        self.assertFalse(ds["eligible_for_alerts"])
        self.assertTrue(ds["metadata_only"])
        self.assertEqual(ds["resource_count"], 17)
        self.assertEqual(ds["organization_ar"], "وزارة البيئة")

    def test_expected_focus_datasets_are_curated(self):
        self.assertIn(97, FOCUS_DATASETS)
        self.assertIn(101, FOCUS_DATASETS)
        self.assertIn(103, FOCUS_DATASETS)
        self.assertTrue(all(not x["alert_eligible"] for x in FOCUS_DATASETS.values()))


if __name__ == "__main__":
    unittest.main()
