"""Dated portal totals: no invented zeroes, cumulative meter or hardware I/O."""
import ast
import copy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from bridge_pure_modules import load_pure_module

E = load_pure_module('portal_energy')
O = load_pure_module('portal_observations')
ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'alphaess_portal_bridge'


def series(end=date(2027, 1, 2)):
    params = E['energy_window'](end)
    start = end - timedelta(days=6)
    return {'ts': [(start + timedelta(days=i)).isoformat() for i in range(7)],
            'evCharger': [0, 0, 2, 0, 3.25, 0, 4], 'summary': {'evCharger': 9.25}}, params


class PortalEnergyTests(unittest.TestCase):
    def test_complete_zero_and_nonzero_totals_use_portal_summary_without_mutating_input(self):
        payload, params = series()
        before = copy.deepcopy(payload)
        result = E['daily_energy_series'](payload, params)
        self.assertEqual(result['value'], 9.25)
        self.assertEqual(result['quality'], 'complete')
        self.assertEqual(payload, before)
        payload['evCharger'] = [0] * 7
        payload['summary']['evCharger'] = 0
        self.assertEqual(E['daily_energy_series'](payload, params)['value'], 0)

    def test_missing_and_null_days_are_distinct_and_never_fill_zero(self):
        payload, params = series()
        absent = payload['ts'].pop(0)
        payload['evCharger'].pop(0)
        payload['evCharger'][0] = None
        result = E['daily_energy_series'](payload, params)
        self.assertEqual(result['quality'], 'incomplete')
        self.assertIsNone(result['value'])
        self.assertEqual(result['missing_dates'], [absent])
        self.assertEqual([r['state'] for r in result['days'][:3]], ['missing', 'null', 'received'])

    def test_negative_bool_text_nan_and_infinity_are_not_energy(self):
        for raw in (-0.01, True, '4', float('nan'), float('inf'), 10 ** 1000, {'future': 4}):
            with self.subTest(raw=raw):
                payload, params = series()
                payload['evCharger'][3] = raw
                result = E['daily_energy_series'](payload, params)
                self.assertEqual(result['quality'], 'invalid_values')
                self.assertIsNone(result['value'])

    def test_duplicate_out_of_range_nondate_and_mismatched_lists_are_rejected(self):
        for mutate in (
            lambda p: p['ts'].__setitem__(1, p['ts'][0]),
            lambda p: p['ts'].__setitem__(1, '2026-01-01'),
            lambda p: p['ts'].__setitem__(1, {'date': '2027-01-01'}),
            lambda p: p['evCharger'].pop(),
        ):
            payload, params = series()
            mutate(payload)
            self.assertEqual(E['daily_energy_series'](payload, params)['quality'], 'unexpected_schema')

    def test_reordered_dates_are_associated_by_date_and_summary_cannot_mask_mismatch(self):
        payload, params = series()
        payload['ts'].reverse()
        payload['evCharger'].reverse()
        result = E['daily_energy_series'](payload, params)
        self.assertEqual(result['days'][0]['kwh'], 0)
        self.assertEqual(result['days'][-1]['kwh'], 4)
        payload['summary']['evCharger'] = 100
        self.assertEqual(E['daily_energy_series'](payload, params)['quality'], 'summary_mismatch')
        payload.pop('summary')
        self.assertEqual(E['daily_energy_series'](payload, params)['quality'], 'summary_missing_or_invalid')

    def test_calendar_window_spans_year_and_dst_without_assuming_86400_seconds(self):
        for end in (date(2027, 1, 2), date(2027, 3, 28), date(2027, 10, 31)):
            payload, params = series(end)
            self.assertEqual(E['daily_energy_series'](payload, params)['quality'], 'complete')
            self.assertEqual(params['startDate'], (end - timedelta(days=6)).isoformat())
        self.assertIsNone(E['daily_energy_series']({}, {})['value'])

    def test_numeric_overflow_in_a_future_schema_cannot_break_the_sampler(self):
        payload, params = series()
        payload['evCharger'] = [10 ** 308] * 7
        self.assertEqual(E['daily_energy_series'](payload, params)['quality'], 'summary_mismatch')

    def test_model_catalog_is_only_shape_evidence_even_when_empty_or_multiple(self):
        for payload in ([], [{'id': 'C1', 'model': 'MODEL-X', 'version': 'variant'}],
                        [{'id': 1, 'model': 'MODEL-X'}, {'id': '2', 'model': 'MODEL-Y'}]):
            result = E['model_catalog_shape'](payload)
            self.assertTrue(result['schema_matches_app'])
            self.assertEqual(result['candidate_count'], len(payload))
            self.assertIn('not_control_permission', result['interpretation'])
        for payload in ({'items': []}, [None], [{'id': True, 'model': 'X'}],
                        [{'id': 1, 'model': ''}], [{'id': 1, 'model': 'X', 'version': 3}]):
            self.assertFalse(E['model_catalog_shape'](payload)['schema_matches_app'])


class PortalEnergyObservationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.time = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        self.bindings = {'BOX-A': 'INV-A'}
        self.api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
                                   _authentication_error=None, _async_get=AsyncMock(),
                                   _find_wallbox_data=lambda doc, sn: doc['evCharger'][0])
        self.observer = O['PortalObservations'](self.api, lambda: self.bindings,
            now=lambda: self.time, today=lambda: self.time.date())

    def put_energy(self):
        payload, params = series(self.time.date())
        self.source = {'response': payload, 'request_params': params, 'response_request_params': params,
                       'result': 'received', 'observed_at': self.time.isoformat()}
        self.observer._sample = {'wallbox_readbacks': [{'sn': 'BOX-A', 'system_serial': 'INV-A',
            'sources': {'energy_seven_days': self.source}}]}

    def observe_zone(self, zone, inverter='INV-A'):
        self.observer.observe_wallbox({'wallbox_serial': 'BOX-A', 'configuration': {
            'basic': {'sysSn': inverter, 'timezone': zone}, 'evCharger': [{'g2T': {}}]}}, self.api)

    async def test_old_period_failure_stale_and_reassigned_device_never_expose_cached_energy(self):
        self.put_energy()
        context = lambda: self.observer.energy_context('BOX-A', 'INV-A')
        self.assertEqual(context()['value'], 9.25)
        self.time += timedelta(seconds=361)
        self.assertEqual(context()['quality'], 'not_current')
        self.put_energy()
        self.source['result'] = 'request_failed'
        self.assertIsNone(context()['value'])
        self.put_energy()
        self.time += timedelta(days=1)
        self.assertEqual(context()['quality'], 'period_changed')
        self.put_energy()
        self.bindings['BOX-A'] = 'INV-B'
        self.assertEqual(context()['quality'], 'binding_changed')
        self.assertIsNone(self.observer.energy_context('BOX-A', 'INV-B')['value'])

    async def test_disabled_recording_and_unload_hide_even_valid_cached_values(self):
        self.put_energy()
        self.api.history.enabled = False
        self.assertIsNone(self.observer.energy_context('BOX-A', 'INV-A')['value'])
        self.api.history.enabled = True
        self.observer.stop()
        self.assertIsNone(self.observer.energy_context('BOX-A', 'INV-A')['value'])

    async def test_verified_site_zone_changes_day_invalid_or_other_inverter_zone_cannot(self):
        self.time = datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc)
        self.observe_zone('Europe/Berlin')
        context = self.observer.energy_date_context('BOX-A')
        self.assertEqual(context['request_params']['endDate'], '2027-01-02')
        self.assertEqual(context['date_basis'], 'verified_ess_configuration')
        for zone, inverter in (('Invalid/Zone', 'INV-A'), ('Europe/Berlin', 'INV-B')):
            self.observe_zone(zone, inverter)
            context = self.observer.energy_date_context('BOX-A')
            self.assertEqual(context['request_params']['endDate'], '2027-01-01')
            self.assertEqual(context['date_basis'], 'home_assistant_timezone_fallback')

    async def test_actual_energy_get_uses_verified_zone_and_keeps_response_period_on_a_later_failure(self):
        self.time = datetime(2027, 1, 1, 23, 30, tzinfo=timezone.utc)
        self.observe_zone('Europe/Berlin')
        payload, expected = series(date(2027, 1, 2))
        async def reply(path, **kwargs):
            if path.endswith('/energy'):
                self.assertEqual(kwargs['params'], expected)
                return payload
            return {}
        self.api._async_get.side_effect = reply
        await self.observer._sample_wallboxes()
        source = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']['energy_seven_days']
        self.assertEqual(source['validation']['quality'], 'complete')
        self.assertEqual(source['timezone'], 'Europe/Berlin')
        self.time += timedelta(days=1)
        self.api._async_get.side_effect = RuntimeError('failed')
        await self.observer._sample_wallboxes()
        source = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']['energy_seven_days']
        self.assertNotEqual(source['request_params'], source['response_request_params'])
        self.assertEqual(source['response_request_params'], expected)
        self.assertIsNone(self.observer.energy_context('BOX-A', 'INV-A')['value'])

    async def test_new_binding_cannot_inherit_old_sources_while_first_read_is_running(self):
        self.put_energy()
        self.bindings['BOX-A'] = 'INV-B'
        async def reply(*args, **kwargs):
            self.assertIsNone(self.observer.energy_context('BOX-A', 'INV-B')['value'])
            return {}
        self.api._async_get.side_effect = reply
        await self.observer._sample_wallboxes()


class PortalEnergyEntityTests(unittest.TestCase):
    def test_optional_entity_exposes_dated_values_without_meter_statistics_or_extra_gets(self):
        tree = ast.parse((ROOT / 'sensor.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                   and n.name == 'AlphaESSPortalPeriodEnergySensor')
        class Base:
            def __init__(self, co, entry, key): self.coordinator, self.key = co, key
        ns = {'AlphaESSWallboxEntity': Base, 'SensorEntity': type('SensorEntity', (), {}),
              'EntityCategory': SimpleNamespace(DIAGNOSTIC='diagnostic'),
              'SensorDeviceClass': SimpleNamespace(ENERGY='energy'),
              'UnitOfEnergy': SimpleNamespace(KILO_WATT_HOUR='kWh')}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(ROOT / 'sensor.py'), 'exec'), ns)
        context = {'quality': 'complete', 'value': 0, 'days': [], 'observed_at': 'test'}
        observer = SimpleNamespace(energy_context=Mock(side_effect=lambda *args: context.copy()))
        co = SimpleNamespace(portal_observer=observer, api=SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A'))
        sensor = ns[cls.name](co, None)
        self.assertFalse(sensor._attr_entity_registry_enabled_default)
        self.assertIsNone(sensor._attr_state_class)
        self.assertEqual(sensor.key, 'portal_energy_seven_days')
        self.assertEqual(sensor.native_value, 0)
        self.assertTrue(sensor.available)
        context.update(quality='incomplete', value=None)
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.native_value)
        self.assertEqual(sensor.extra_state_attributes['Datenqualität'], 'incomplete')
        co.portal_observer = None
        self.assertFalse(sensor.available)


class PortalEnergyRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_setup_registers_optional_period_sensor_only_for_g2t(self):
        tree = ast.parse((ROOT / 'sensor.py').read_text())
        setup = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_setup_entry')
        names = {n.func.id for n in ast.walk(setup) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id.startswith('AlphaESS')}
        ns = {name: (lambda *args, name=name: name) for name in names}
        ns.update(HomeAssistant=object, ConfigEntry=object, AddEntitiesCallback=object,
                  DOMAIN='bridge', coordinators=lambda account: [account],
                  UnitOfPower=SimpleNamespace(WATT='W'))
        exec(compile(ast.Module(body=[setup], type_ignores=[]), str(ROOT / 'sensor.py'), 'exec'), ns)
        for profile in ('g1T', 'g2T'):
            co = SimpleNamespace(entity_profile=profile)
            hass = SimpleNamespace(data={'bridge': {'entry': co}})
            added = []
            await ns['async_setup_entry'](hass, SimpleNamespace(entry_id='entry'), added.extend)
            self.assertEqual('AlphaESSPortalPeriodEnergySensor' in added, profile == 'g2T')
