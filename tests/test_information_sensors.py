"""Local information/feedback sensors do not write to the portal or HA names."""
import ast
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

from test_managed_dashboard import builder, cards, adapter_namespace, Registry, row, entry

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/alphaess_portal_bridge'


def sensor_classes():
    tree = ast.parse((ROOT / 'sensor.py').read_text())
    names = {'AlphaESSSettingsFeedbackSensor', 'AlphaESSPortalNameSensor', 'AlphaESSScheduleDiagnosisSensor'}
    class Base:
        def __init__(self, co, entry, key):
            self.coordinator, self.key = co, key
        @property
        def wallbox(self): return self.coordinator.wallbox
        @property
        def settings_generation(self): return self.coordinator.profile
        @property
        def settings(self): return self.coordinator.wallbox.get(self.coordinator.profile, {})
    ns = {'AlphaESSWallboxEntity': Base, 'SensorEntity': type('SensorEntity', (), {}),
          'EntityCategory': SimpleNamespace(DIAGNOSTIC='diagnostic'),
          **runpy.run_path(str(ROOT / 'schedule.py'))}
    exec(compile(ast.Module(body=[node for node in tree.body if isinstance(node, ast.ClassDef)
                                 and node.name in names], type_ignores=[]), str(ROOT / 'sensor.py'), 'exec'), ns)
    return ns


class InformationSensorTests(unittest.TestCase):
    def test_settings_sensor_remains_available_and_exposes_only_the_last_transaction(self):
        feedback = runpy.run_path(str(ROOT / 'write_feedback.py'))['SettingsWriteFeedback']()
        co = SimpleNamespace(api=SimpleNamespace(settings_feedback=feedback))
        sensor = sensor_classes()['AlphaESSSettingsFeedbackSensor'](co, None)
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.key, 'settings_feedback')
        feedback.unchanged({('g2T', 'chargeCurrent'): (12, 'Ladestrom')})
        self.assertEqual(sensor.native_value, 'Bereits im Portal gesetzt')
        self.assertTrue(sensor.extra_state_attributes['Werteprüfung'][0]['Im Portal bestätigt'])

    def test_portal_name_is_separate_from_local_device_name_and_ids(self):
        co = SimpleNamespace(portal_name='Carport', device_name='Meine Garage', wallbox={})
        sensor = sensor_classes()['AlphaESSPortalNameSensor'](co, None)
        self.assertEqual(sensor.native_value, 'Carport')
        self.assertEqual(sensor.key, 'portal_name')
        self.assertEqual(co.device_name, 'Meine Garage')
        co.portal_name = 'x' * 300
        self.assertIsNone(sensor.native_value)
        co.portal_name = None
        co.portal_name_observed = True
        co.wallbox = {'nickName': 'Old config name'}
        self.assertIsNone(sensor.native_value)

    def test_failed_configuration_cannot_report_a_healthy_schedule(self):
        co = SimpleNamespace(data={'configuration_read_ok': False}, profile='g2T', wallbox={'g2T': {}})
        sensor = sensor_classes()['AlphaESSScheduleDiagnosisSensor'](co, None)
        self.assertEqual(sensor.native_value, 'Zeitfenster nicht auswertbar')
        self.assertIsNone(sensor.extra_state_attributes['Aktive Zeitfenster (empfangen)'])

    def test_dashboard_resolves_renamed_information_and_feedback_entities(self):
        resolved = adapter_namespace()['resolve_entities'](Registry({
            'sensor.my_feedback': row('settings_feedback'), 'sensor.my_name': row('portal_name'),
            'text.custom_cloud_name': row('portal_name_edit'),
            'sensor.my_schedule': row('schedule_diagnosis')}), entry())
        config = builder.build_dashboard([builder.WallboxDashboard('A', 'Garage', 'g2T', resolved)])
        tile_entities = {c['entity'] for c in cards(config['views'][3]) if c.get('type') == 'tile'}
        self.assertIn('sensor.my_feedback', tile_entities)
        self.assertIn('sensor.my_schedule', tile_entities)
        self.assertIn('sensor.my_name', str(config))
        self.assertIn('text.custom_cloud_name', str(config))
