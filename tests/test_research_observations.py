"""Pending tests are diagnostic data, never new API probes or control rules."""
import copy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from bridge_pure_modules import load_pure_module

R = load_pure_module('research_diagnostics')
O = load_pure_module('portal_observations')


def observe(status, system=None, configuration_ok=True, source='real_status'):
    return R['research_observation']({'g2T': {'chargeStrategy': 0, 'timePeriods': []}},
        system, status, source=source, configuration_ok=configuration_ok)


class ResearchTests(unittest.TestCase):
    def test_explicit_name_readback_is_reported_without_exposing_the_name(self):
        api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
            _find_wallbox_data=lambda document, sn: document,
            portal_name_result={'accepted':True,'verified':True})
        observer = O['PortalObservations'](api, lambda: {})
        observer.observe_wallbox({'wallbox_serial':'BOX', 'configuration':{'g2T':{}},
            'wallbox_status':{'status':'PendingStart'}}, api)
        result = observer.snapshot()['pending_test_observations']['BOX']['observation']
        self.assertEqual(result['pending_tests']['portal_rename'], 'explicit_write_and_readback_verified')

    def test_energy_null_missing_zero_negative_and_invalid_are_distinct(self):
        result = observe({'chargingAmount': 0, 'sessionChargingAmount': None},
                         {'ev1_chgenergy_real': -2, 'ev2_chgenergy_real': 'private@example.test'})
        fields = {(v['source'], v['field']): v for v in result['energy_candidates']}
        self.assertEqual(fields['selected_status', 'chargingAmount']['value'], 0)
        self.assertEqual(fields['selected_status', 'sessionChargingAmount']['state'], 'null')
        self.assertEqual(fields['selected_status', 'lastChargingAmount']['state'], 'missing')
        self.assertEqual(fields['system', 'ev1_chgenergy_real']['state'], 'negative')
        self.assertEqual(fields['system', 'ev2_chgenergy_real']['state'], 'invalid')
        self.assertNotIn('private@', str(result))

    def test_app_difference_is_reported_without_releasing_a_bridge_control(self):
        result = observe({'status': 'InsufficientPower'})['control_comparison']
        self.assertFalse(result['STOP']['bridge_allowed'])
        self.assertTrue(result['STOP']['app_reference_allowed'])
        self.assertTrue(result['STOP']['different'])
        for kwargs in ({'configuration_ok': False}, {'source': 'system'}):
            self.assertEqual(observe({'status': 'InsufficientPower'}, **kwargs)
                             ['control_comparison']['result'], 'not_comparable')

    def test_timestamps_do_not_assume_timezone_or_numeric_unit(self):
        self.assertEqual(observe({})['reported_status_timestamp']['state'], 'missing')
        self.assertEqual(observe({'statusTs': '2026-12-28 17:00:00'})
                         ['reported_status_timestamp']['state'], 'timezone_not_confirmed')
        self.assertEqual(observe({'statusTs': 123})['reported_status_timestamp']['state'], 'numeric_unit_not_confirmed')
        old = datetime.now(timezone.utc) - timedelta(minutes=5)
        stamp = observe({'statusTs': old.isoformat()})['reported_status_timestamp']
        self.assertGreaterEqual(stamp['age_seconds'], 299)

    def test_throttle_records_transitions_and_failed_configuration_without_erasing_schema(self):
        now = [0]
        api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
                              _find_wallbox_data=lambda document, sn: document)
        observer = O['PortalObservations'](api, lambda: {}, clock=lambda: now[0])
        data = {'wallbox_serial': 'BOX-A', 'configuration': {'g1T': {}},
                'wallbox_status': {'status': 'PendingStart'}, 'wallbox_status_source': 'real_status'}
        observer.observe_wallbox(data, api)
        before = copy.deepcopy(observer.snapshot()['wallboxes'])
        for _ in range(10):
            now[0] += 5
            observer.observe_wallbox(data, api)
        events = lambda: [c for c in api.history.record.call_args_list
                           if c.kwargs.get('event') == 'pending_test_observation']
        self.assertEqual(len(events()), 1)
        now[0] = 60
        observer.observe_wallbox(data, api)
        self.assertEqual(len(events()), 2)
        data['configuration_read_ok'] = False
        data['configuration'] = {}
        data['wallbox_status'] = {'status': 'Charging'}
        observer.observe_wallbox(data, api)
        self.assertEqual(len(events()), 3)
        self.assertEqual(observer.snapshot()['wallboxes'], before)
        latest = observer.snapshot()['pending_test_observations']['BOX-A']['observation']
        self.assertFalse(latest['configuration_read_ok'])
        self.assertEqual(latest['status'], 'Charging')
        self.assertEqual(latest['pending_tests']['firmware_ev1_ev4'], 'wallbox_target_not_verified_no_scan_or_update')

    def test_recording_disabled_does_not_collect_research(self):
        api = SimpleNamespace(history=SimpleNamespace(enabled=False, record=Mock()))
        observer = O['PortalObservations'](api, lambda: {})
        observer.observe_wallbox({'wallbox_serial': 'BOX-A'}, api)
        self.assertEqual(observer.snapshot()['pending_test_observations'], {})
        api.history.record.assert_not_called()
