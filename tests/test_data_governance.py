import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class DataGovernanceTests(unittest.TestCase):
    def test_institution_registry_has_required_disclosure(self):
        data = json.loads((ROOT / 'config' / 'data_sources.json').read_text(encoding='utf-8'))
        self.assertIn('policy_ar', data)
        self.assertGreaterEqual(len(data['sources']), 6)
        ids = {x['id'] for x in data['sources']}
        self.assertTrue({'nogp', 'moe_eis', 'mowr_hydrology', 'imo', 'moh_dhis2', 'moa_agriculture', 'veterinary_empres'} <= ids)
        for source in data['sources']:
            for field in ('institution_ar', 'domain_ar', 'status', 'status_ar', 'access_model_ar', 'verified_ar', 'next_step_ar'):
                self.assertTrue(source.get(field), f"{source.get('id')} missing {field}")
            self.assertFalse(source.get('alert_feed'), f"{source.get('id')} cannot feed alerts until approved")
            for key in ('url', 'api_url'):
                value = source.get(key)
                self.assertTrue(value is None or value.startswith('https://'), f"unsafe {key} for {source['id']}")

    def test_only_nogp_catalog_is_marked_connected(self):
        data = json.loads((ROOT / 'config' / 'data_sources.json').read_text(encoding='utf-8'))
        connected = [x['id'] for x in data['sources'] if x['status'] == 'connected_catalog']
        self.assertEqual(connected, ['nogp'])

    def test_station_dictionary_has_units_and_no_automatic_engine_mapping(self):
        data = json.loads((ROOT / 'config' / 'data_variables.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(data['variables']), 10)
        for code, spec in data['variables'].items():
            self.assertTrue(spec.get('units'), code)
            self.assertIsNone(spec.get('engine_indicator'), code)


if __name__ == '__main__':
    unittest.main()
