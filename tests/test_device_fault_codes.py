"""Validate the recovered device catalog and its code-namespace boundaries."""
import copy
import json
from pathlib import Path
import unittest

from bridge_pure_modules import load_pure_module

C = load_pure_module('device_fault_codes')
describe = C['describe_site_fault']
candidate = C['device_code_candidate']
SOURCE = C['SITE_FAULT_SOURCE']


class DeviceFaultCatalogTests(unittest.TestCase):
    def test_all_40_codes_match_the_recovered_evidence_exactly(self):
        root = Path(__file__).resolve().parents[1]
        evidence = json.loads((root / 'docs/development/APP_DEVICE_CODES.json').read_text())
        expected = {row['code']: row['name'] for row in evidence['device_codes']}
        catalog = C['DEVICE_FAULT_CODES']
        self.assertEqual(len(expected), 40)
        self.assertEqual({code: row[0] for code, row in catalog.items()}, expected)
        for code, (name, _meaning) in catalog.items():
            result = describe(code, name, source=SOURCE)
            self.assertTrue(result['meaning'])
            self.assertEqual(result['mapping'], 'app_code_title_match')
            self.assertEqual(result['mapping_source'], C['CATALOG_SOURCE'])
            self.assertIsNone(result['catalog_candidate'])

    def test_code_number_alone_is_a_candidate_not_an_explanation(self):
        for name in (None, '', 'Different manufacturer description'):
            result = describe('100000', name, source=SOURCE)
            self.assertIsNone(result['meaning'])
            self.assertEqual(result['mapping'], 'portal_original')
            self.assertEqual(result['catalog_candidate']['name'], 'Grid_OVP')
            self.assertFalse(result['catalog_candidate']['verified_for_source'])

    def test_api_business_errors_cannot_be_interpreted_as_device_faults(self):
        for source in ('api_error', 'http_error', 'wallbox_live_fault_code', None):
            result = describe(100000, 'Grid_OVP', source=source)
            self.assertIsNone(result['meaning'])
            self.assertIsNone(result['catalog_candidate'])
        result = describe(100000, 'Missing contact email', source='api_error')
        self.assertEqual(result['mapping'], 'portal_original')

    def test_only_case_spaces_and_underscores_are_normalized(self):
        for title in ('Grid_relay_fault', 'Grid relay fault', '  GRID   RELAY FAULT  '):
            self.assertIsNotNone(describe('100010', title, source=SOURCE)['meaning'])
        for title in ('Grid_relay_fault_extra', 'Grid-relais fault', 'Not Grid_relay_fault'):
            self.assertIsNone(describe(100010, title, source=SOURCE)['meaning'])
        self.assertIsNone(describe(100011, 'Grid_relay_fault', source=SOURCE)['meaning'])

    def test_invalid_unknown_and_boolean_codes_have_no_candidate(self):
        for code in (True, False, 4.0, {}, [], None, '1e5', '+4', '4.0', '999999999999', 999999, -4):
            self.assertIsNone(candidate(code))
            self.assertIsNone(describe(code, 'Inverter Lost', source=SOURCE)['meaning'])
        self.assertEqual(candidate(' 39 ')['name'], 'EVChargerLost')

    def test_observed_extra_pairs_remain_separate_from_the_40_app_entries(self):
        self.assertNotIn(100004, C['DEVICE_FAULT_CODES'])
        self.assertNotIn(200018, C['DEVICE_FAULT_CODES'])
        for code, title in ((100004, 'Phase_locked_fault'), (200018, 'Comm failure')):
            result = describe(code, title, source=SOURCE)
            self.assertIsNotNone(result['meaning'])
            self.assertEqual(result['mapping'], 'observed_portal_code_title_pair')
            self.assertEqual(result['mapping_source'], 'regional_site_fault_observation')
            self.assertIsNone(candidate(code))

    def test_returned_hints_do_not_modify_the_shared_catalog(self):
        before = copy.deepcopy(C['DEVICE_FAULT_CODES'])
        hint = candidate(39)
        hint['name'] = 'Changed locally'
        result = describe(39, None, source=SOURCE)
        result['catalog_candidate']['name'] = 'Changed too'
        self.assertEqual(C['DEVICE_FAULT_CODES'], before)
