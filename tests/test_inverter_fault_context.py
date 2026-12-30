"""Synthetic inverter faults; no account, private capture or hardware needed."""
import ast
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
from bridge_pure_modules import load_pure_module
from types import SimpleNamespace
import unittest

from test_account_discovery import inventory
from test_managed_dashboard import builder, cards, adapter_namespace, Registry, row, entry

ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'alphaess_portal_bridge'
helpers = load_pure_module('portal_observations')
context = helpers['inverter_fault_context']
NOW = datetime(2026, 12, 28, 16, 7, tzinfo=timezone.utc)
PAIRS = [('100004', 'Phase_locked_fault'), ('100003', 'Grid_UFP'), ('100002', 'Grid_OFP'),
         ('100001', 'Grid_UVP'), ('100000', 'Grid_OVP'), ('200018', 'Comm failure')]


def sample():
    devices = inventory()
    devices['ess'][0]['model'] = 'SMILE-S6-HV'
    faults = [{'sysSn': 'INV-A', 'errorCode': code, 'errorTitle': title,
               'ts': '2026-12-28 16:06:00', 'installAddress': 'PRIVATE-ADDRESS'}
              for code, title in PAIRS]
    return {'result': 'received', 'sites': [{
        'devices': devices, 'wallboxes': [{'sn': 'BOX-A'}], 'inverters': [{'sn': 'INV-A'}],
        'faults_result': 'received', 'faults_observed_at': NOW.isoformat(), 'faults': faults,
        'fault_history': [{'fault': fault, 'first_observed_at': NOW.isoformat(),
                           'last_observed_at': NOW.isoformat()} for fault in faults]}]}


def read(document, **kwargs):
    return context(document, 'BOX-A', 'INV-A', now=NOW, **kwargs)


def load_inverter_diagnosis_sensor():
    source = ast.parse((ROOT / 'sensor.py').read_text())
    cls = next(node for node in source.body if isinstance(node, ast.ClassDef)
               and node.name == 'AlphaESSInverterDiagnosisSensor')

    class Base:
        # Home Assistant Entity owns _context and assigns Context objects here.
        _context = None

        def __init__(self, co, entry, key):
            self.coordinator, self.key = co, key

        def async_set_context(self, context):
            self._context = context

    ns = {'AlphaESSWallboxEntity': Base, 'SensorEntity': type('SensorEntity', (), {}),
          'EntityCategory': SimpleNamespace(DIAGNOSTIC='diagnostic')}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(ROOT / 'sensor.py'), 'exec'), ns)
    return ns['AlphaESSInverterDiagnosisSensor']


class FaultContextTests(unittest.TestCase):
    def test_six_confirmed_pairs_keep_their_sources_and_originals(self):
        result = read(sample())
        self.assertTrue(result['fresh'])
        self.assertEqual(result['count'], 6)
        self.assertEqual([(f['code'], f['title']) for f in result['current']], PAIRS)
        self.assertTrue(all(f['meaning'] for f in result['current']))
        self.assertEqual({f['mapping'] for f in result['current']},
                         {'app_code_title_match', 'observed_portal_code_title_pair'})
        self.assertIn('Verbindung nicht angegeben', result['current'][5]['meaning'])
        self.assertNotIn('PRIVATE-ADDRESS', str(result))
        self.assertNotIn('sysSn', str(result))

    def test_pairs_work_across_models_but_unknown_codes_and_other_devices_are_not_misattributed(self):
        document = sample()
        site = document['sites'][0]
        site['faults'] += [{'sysSn': 'BOX-A', 'errorCode': 'WALLBOX'},
                           {'sysSn': 'OTHER-INVERTER', 'errorCode': 'OTHER'},
                           {'sysSn': 'INV-A', 'errorCode': 'FUTURE', 'errorTitle': 'New fault'}]
        self.assertEqual(read(document)['count'], 7)
        self.assertEqual(read(document)['current'][-1]['title'], 'New fault')
        self.assertIsNone(read(document)['current'][-1]['meaning'])
        site['devices']['ess'][0]['model'] = 'SMILE-G3-S5-INV'
        self.assertTrue(all(f['meaning'] for f in read(document)['current'][:6]))
        site['devices']['ess'][0].pop('model')
        self.assertTrue(all(f['meaning'] for f in read(document)['current'][:6]))
        site['devices']['ess'][0]['model'] = 'SMILE-S6-HV'
        site['faults'][0]['errorTitle'] = 'Different meaning'
        self.assertIsNone(read(document)['current'][0]['meaning'])

    def test_empty_list_retains_history_without_claiming_physical_clearance(self):
        document = sample()
        document['sites'][0]['faults'] = []
        result = read(document)
        self.assertTrue(result['fresh'])
        self.assertEqual(result['count'], 0)
        self.assertEqual(result['current'], [])
        self.assertEqual(len(result['recent']), 6)
        self.assertIn('Portalabfrage', result['summary'])
        self.assertIn('keine physische Fehlerbehebung', result['note'])

    def test_error_cooldown_old_future_and_naive_time_are_never_all_clear(self):
        for state in ('request_failed', 'unexpected_schema', 'unsupported_or_forbidden_cooldown'):
            document = sample()
            document['sites'][0]['faults_result'] = state
            self.assertFalse(read(document)['fresh'])
            self.assertIsNone(read(document)['count'])
            self.assertEqual(len(read(document)['recent']), 6)
        for stamp in (NOW - timedelta(seconds=331), NOW + timedelta(seconds=1), NOW.replace(tzinfo=None)):
            document = sample()
            document['sites'][0]['faults_observed_at'] = stamp.isoformat()
            self.assertFalse(read(document)['fresh'])
        document = sample()
        document['result'] = 'request_failed'
        self.assertFalse(read(document)['fresh'])

    def test_disabled_stopped_and_ambiguous_or_missing_binding_are_unknown(self):
        for kwargs in ({'enabled': False}, {'stopped': True}):
            result = read(sample(), **kwargs)
            self.assertFalse(result['fresh'])
            self.assertIsNone(result['count'])
            self.assertEqual(result['current'], [])
        document = sample()
        document['sites'] *= 2
        self.assertFalse(read(document)['fresh'])
        for box, inv in ((None, None), ('BOX-A', 'INV-B'), ('BOX-B', 'INV-A')):
            self.assertFalse(context(sample(), box, inv, now=NOW)['fresh'])

    def test_observation_projection_cannot_modify_raw_evidence(self):
        document = sample()
        before = copy.deepcopy(document)
        result = read(document)
        result['current'][0]['title'] = 'Changed locally'
        self.assertEqual(document, before)

    def test_presentation_is_bounded_but_count_still_covers_the_received_list(self):
        document = sample()
        document['sites'][0]['faults'] *= 10
        document['sites'][0]['fault_history'] *= 5
        result = read(document)
        self.assertEqual(result['count'], 60)
        self.assertEqual(len(result['current']), 8)
        self.assertEqual(len(result['recent']), 8)

    def test_standard_diagnostics_only_export_counts_and_known_flags(self):
        from test_diagnostics_privacy import load_helpers
        summarize = load_helpers()['_inverter_fault_summary']
        document = sample()
        document['sites'][0]['faults'][0]['errorTitle'] = 'PRIVATE-TITLE'
        co = SimpleNamespace(api=SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A'),
            portal_observer=SimpleNamespace(inverter_context=lambda box, inv: read(document)))
        self.assertEqual(summarize(co), {'observed': True, 'fresh': True, 'reported_count': 6})
        self.assertNotIn('PRIVATE', str(summarize(co)))

    def test_entity_stays_available_but_never_promotes_old_faults_to_current(self):
        co = SimpleNamespace(api=SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A'))
        sensor = load_inverter_diagnosis_sensor()(co, None)
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.key, 'inverter_diagnosis')
        self.assertEqual(sensor.native_value, 'Noch nicht abgefragt')
        document = sample()
        document['sites'][0]['faults_result'] = 'request_failed'
        co.portal_observer = SimpleNamespace(inverter_context=lambda box, inv: read(document))
        attrs = sensor.extra_state_attributes
        self.assertFalse(attrs['Aktuell auswertbar'])
        self.assertIsNone(attrs['Anzahl Meldungen in letzter Portalabfrage'])
        self.assertEqual(len(attrs['Zuletzt beobachtete Meldungen']), 6)

    def test_entity_preserves_home_assistants_state_context(self):
        co = SimpleNamespace(api=SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A'))
        sensor = load_inverter_diagnosis_sensor()(co, None)
        self.assertIsNone(sensor._context)
        ha_context = SimpleNamespace(id='synthetic-state', parent_id=None, user_id=None)
        sensor.async_set_context(ha_context)
        self.assertIs(sensor._context, ha_context)
        self.assertEqual(sensor.native_value, 'Noch nicht abgefragt')
        co.portal_observer = SimpleNamespace(inverter_context=lambda box, inv: read(sample()))
        self.assertEqual(sensor.extra_state_attributes['Anzahl Meldungen in letzter Portalabfrage'], 6)
        self.assertIs(sensor._context, ha_context)
        self.assertIsNone(sensor._context.parent_id)
        self.assertIsNone(sensor._context.user_id)
        # HA may clear its state context before writing a new state.
        sensor._context = None
        self.assertIsNone(sensor._context)
        self.assertEqual(sensor.extra_state_attributes['Anzahl Meldungen in letzter Portalabfrage'], 6)

    def test_dashboard_resolves_renamed_entity_and_keeps_wallbox_diagnosis_separate(self):
        resolved = adapter_namespace()['resolve_entities'](
            Registry({'sensor.my_custom_name': row('inverter_diagnosis')}), entry())
        self.assertEqual(resolved['inverter_diagnosis'], 'sensor.my_custom_name')
        config = builder.build_dashboard([builder.WallboxDashboard('A', 'Garage', 'g2T',
            {**resolved, 'diagnosis': 'sensor.wallbox_diagnosis'})])
        tiles = [card for card in cards(config['views'][3]) if card.get('type') == 'tile']
        self.assertTrue(any(card['entity'] == 'sensor.my_custom_name' for card in tiles))
        self.assertTrue(any(card['entity'] == 'sensor.wallbox_diagnosis' for card in tiles))
