"""Simulated account inventories; no multi-device hardware claim or network."""
from __future__ import annotations

import ast
import asyncio
import copy
from pathlib import Path
import runpy
from bridge_pure_modules import load_pure_module
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from test_authentication_recovery import API, AuthenticationError, PortalConnectionError, extract
from test_settings_write_lock import ProductionMethods, sample_configuration

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/alphaess_portal_bridge'
D = runpy.run_path(str(ROOT / 'discovery.py'))
parse_devices, merge_bindings = D['parse_devices'], D['merge_bindings']


def inventory(inverter='INV-A', boxes=('BOX-A',)):
    return {'ess': [{'sysSn': inverter, 'evChargers': [
        {'sysSn': sn, 'model': 'SMILE-G3-EVCT11/S'} for sn in boxes]}],
        'others': [{'sysSn': sn, 'type': 'EvCharger'} for sn in boxes]}


class InventoryTests(unittest.TestCase):
    def test_portal_name_is_metadata_and_never_part_of_identity(self):
        document = inventory()
        document['ess'][0]['evChargers'][0]['nickName'] = 'Carport'
        result = parse_devices([document])
        self.assertEqual(result['found']['BOX-A']['portal_name'], 'Carport')
        binding = merge_bindings({'system_serial': 'OLD-INV', 'wallbox_serial': 'BOX-A'}, result['found'])
        self.assertEqual(binding['BOX-A']['identity'], 'OLD-INV')
        self.assertEqual(binding['BOX-A']['portal_name'], 'Carport')

    def test_multiple_boxes_on_same_inverter_and_duplicate_copies(self):
        result = parse_devices([inventory(boxes=('BOX-A', 'BOX-B'))])
        self.assertEqual(set(result['found']), {'BOX-A', 'BOX-B'})
        self.assertEqual({row['system_serial'] for row in result['found'].values()}, {'INV-A'})
        self.assertFalse(result['ambiguous'])

    def test_multiple_sites_and_inverters_and_order_independent_deduplication(self):
        docs = [inventory(), inventory('INV-B', ('BOX-B', 'BOX-C')), inventory()]
        expected = parse_devices(docs)
        self.assertEqual(parse_devices(docs[::-1]), expected)
        self.assertEqual({sn: row['system_serial'] for sn, row in expected['found'].items()},
                         {'BOX-A': 'INV-A', 'BOX-B': 'INV-B', 'BOX-C': 'INV-B'})

    def test_conflicting_nested_association_never_chooses_first(self):
        result = parse_devices([inventory(), inventory('INV-B')])
        self.assertFalse(result['found'])
        self.assertEqual(result['ambiguous'], {'BOX-A': ['INV-A', 'INV-B']})

    def test_standalone_even_one_inverter_requires_explicit_choice(self):
        document = inventory()
        document['ess'][0]['evChargers'] = []
        result = parse_devices([document])
        self.assertFalse(result['found'])
        self.assertEqual(result['ambiguous'], {'BOX-A': ['INV-A']})

    def test_nested_relation_wins_over_standalone_candidates_in_any_order(self):
        standalone = inventory('INV-B')
        standalone['ess'][0]['evChargers'] = []
        self.assertEqual(parse_devices([standalone, inventory()])['found']['BOX-A']['system_serial'], 'INV-A')
        self.assertEqual(parse_devices([inventory(), standalone])['found']['BOX-A']['system_serial'], 'INV-A')

    def test_override_expires_when_candidates_change(self):
        result = parse_devices([inventory(), inventory('INV-B')])
        resolved = D['resolve_assignments'](result, {'BOX-A': 'INV-B'})
        self.assertEqual(resolved['found']['BOX-A']['system_serial'], 'INV-B')
        self.assertTrue(D['resolve_assignments'](result, {'BOX-A': 'INV-C'})['ambiguous'])
        # An authoritative nested relation always overrides an old manual resolution.
        changed = D['resolve_assignments'](parse_devices([inventory('INV-C')]), {'BOX-A': 'INV-B'})
        self.assertEqual(changed['found']['BOX-A']['system_serial'], 'INV-C')

    def test_bad_inventory_rejected_instead_of_partially_accepting(self):
        for document in ({}, {'ess': None}, {'ess': [{'sysSn': 'INV', 'evChargers': [{}]}]},
                         {'ess': [None]}, {'ess': [], 'others': [{'type': 'EvCharger'}]}):
            with self.subTest(document=document), self.assertRaises(ValueError):
                parse_devices([inventory(), document])

    def test_legacy_replacement_keeps_old_identity_and_missing_device_returns(self):
        old = {'system_serial': 'OLD-INV', 'wallbox_serial': 'BOX-A'}
        found = parse_devices([inventory('NEW-INV')])['found']
        bound = merge_bindings(old, found)
        self.assertEqual(bound['BOX-A']['identity'], 'OLD-INV')
        self.assertEqual(bound['BOX-A']['system_serial'], 'NEW-INV')
        missing = merge_bindings({'wallboxes': bound}, {})
        self.assertTrue(missing['BOX-A']['missing'])
        returned = merge_bindings({'wallboxes': missing}, found)
        self.assertEqual(returned, bound)
        self.assertNotIn('wallboxes', old)  # pure operation, no half-written migration

    def test_legacy_without_box_requires_choice_if_identity_unknown(self):
        found = parse_devices([inventory('NEW', ('BOX-A', 'BOX-B'))])['found']
        with self.assertRaisesRegex(ValueError, 'legacy_choice_required'):
            merge_bindings({'system_serial': 'OLD'}, found)
        bound = merge_bindings({'system_serial': 'OLD'}, found, legacy_choice='BOX-B')
        self.assertEqual(bound['BOX-B']['identity'], 'OLD')
        self.assertEqual(bound['BOX-A']['identity'], 'BOX-A')

    def test_no_reassignment_to_new_box_when_original_disappears(self):
        result = merge_bindings({'system_serial': 'INV-A', 'wallbox_serial': 'OLD-BOX'},
                                parse_devices([inventory()])['found'])
        self.assertTrue(result['OLD-BOX']['missing'])
        self.assertEqual(result['OLD-BOX']['identity'], 'INV-A')
        self.assertEqual(result['BOX-A']['identity'], 'BOX-A')

    def test_other_entries_own_their_devices_and_legacy_inverter(self):
        found = parse_devices([inventory(), inventory('INV-B', ('BOX-B',))])['found']
        bindings = merge_bindings({}, found)
        for data in ({'wallbox_serial': 'BOX-B'}, {'wallboxes': {'BOX-B': {}}}, {'system_serial': 'INV-B'}):
            result = D['exclude_owned'](bindings, [SimpleNamespace(entry_id='other', data=data)], 'self')
            self.assertEqual(set(result), {'BOX-A'})


class DiscoveryRequests(unittest.IsolatedAsyncioTestCase):
    async def test_names_are_registered_for_privacy_before_later_fault_descriptions(self):
        document = inventory()
        document['ess'][0]['evChargers'][0]['nickName'] = 'Private Carport'
        remember = Mock()
        api = SimpleNamespace(history=SimpleNamespace(record=Mock(), add_private_context=remember),
            _async_get=AsyncMock(side_effect=[[{'id': 'site-A'}], document]))
        await D['discover'](api)
        remember.assert_any_call(document)

    async def test_complete_inventory_and_duplicate_site_ids(self):
        api = SimpleNamespace(history=SimpleNamespace(record=Mock()), _async_get=AsyncMock(side_effect=[
            [{'id': 'site-A'}, {'id': 'site-A'}, {'id': 'site-B'}], inventory(), inventory('INV-B', ('BOX-B',))]))
        result = await D['discover'](api)
        self.assertEqual(set(result['found']), {'BOX-A', 'BOX-B'})
        self.assertEqual(api._async_get.await_count, 3)
        self.assertNotIn('site-A', repr(api.history.record.call_args))
        self.assertNotIn('INV-A', repr(api.history.record.call_args))

    async def test_failure_of_one_site_cannot_be_accepted_as_partial_inventory(self):
        api = SimpleNamespace(history=None, _async_get=AsyncMock(side_effect=[
            [{'id': 'site-A'}, {'id': 'site-B'}], inventory(), PortalConnectionError(503)]))
        with self.assertRaises(PortalConnectionError):
            await D['discover'](api)

    async def test_invalid_site_id_not_used_in_request_path(self):
        api = SimpleNamespace(history=None, _async_get=AsyncMock(return_value=[{'id': '../private'}]))
        with self.assertRaises(ValueError):
            await D['discover'](api)
        self.assertEqual(api._async_get.await_count, 1)


# Execute the actual BoundPortalApi against the existing API boundary double.
source = ast.parse((ROOT / 'account.py').read_text())
account_ns = {'AlphaESSPortalApi': API, 'PortalConnectionError': PortalConnectionError}
exec(compile(ast.Module(body=[node for node in source.body if isinstance(node, ast.ClassDef)],
                        type_ignores=[]), str(ROOT / 'account.py'), 'exec'), account_ns)
Bound = account_ns['BoundPortalApi']


def bound_api(sn, inverter, parent=None, lock=None, missing=False):
    parent = parent or SimpleNamespace(_async_token=AsyncMock(return_value='token'),
                                      _api_url='https://example.invalid', _reject_authentication=Mock())
    history = SimpleNamespace(record=Mock(), add_identifier=Mock(), enabled=True)
    config = {'username': 'example', 'password': 'password', 'wallbox_serial': sn, 'system_serial': inverter}
    api = Bound(SimpleNamespace(session=SimpleNamespace()), config, parent,
                {'missing': missing}, history, lock or asyncio.Lock())
    return api, history


class AccountSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_account_token_and_independent_feedback(self):
        parent = SimpleNamespace(_async_token=AsyncMock(return_value='shared'), _api_url='https://example.invalid')
        a, _ = bound_api('BOX-A', 'INV-A', parent)
        b, _ = bound_api('BOX-B', 'INV-B', parent)
        await a._async_token()
        await b._async_token()
        self.assertEqual(a._token, b._token)
        self.assertEqual(a._api_url, b._api_url)
        self.assertIsNot(a.command_feedback, b.command_feedback)
        self.assertIsNot(a.settings_feedback, b.settings_feedback)

    async def test_forbidden_inverter_does_not_invalidate_account_password(self):
        api, _ = bound_api('BOX-A', 'OLD')
        error = api._reject_authentication('system check', 403)
        self.assertIsInstance(error, PortalConnectionError)
        api._account_parent._reject_authentication.assert_not_called()
        api._reject_authentication('live status', 401)
        api._account_parent._reject_authentication.assert_called_once_with('live status', 401)

    async def test_missing_binding_blocks_requests_before_network(self):
        api, _ = bound_api('BOX-A', 'INV-A', missing=True)
        with self.assertRaises(PortalConnectionError):
            await api._async_get('/internal/v1/ess/INV-A', step='wallbox settings')
        api._account_parent._async_token.assert_not_awaited()

    async def test_wrong_configuration_blocks_control_write(self):
        from unittest.mock import patch
        api, _ = bound_api('BOX-A', 'INV-A')
        for step in ('wallbox configuration', 'wallbox control settings', 'wallbox settings', 'time period settings'):
            with self.subTest(step=step), patch.object(API, '_async_get', AsyncMock(return_value={'evCharger': [{'sn': 'BOX-B'}]})):
                api._find_wallbox_data = Mock(return_value={})
                with self.assertRaises(PortalConnectionError):
                    await api._async_get('/internal/v1/ess/INV-A', step=step)

    async def test_history_events_remain_attributable_to_the_right_wallbox(self):
        api, history = bound_api('BOX-A', 'INV-A')
        api.history.record('control', event='sent')
        history.record.assert_called_once_with('control', event='sent', wallbox_serial='BOX-A', system_serial='INV-A')

    async def test_shared_inverter_lock_prevents_lost_configuration_changes(self):
        # Real write methods, two distinct API instances, one inverter document.
        lock = asyncio.Lock()
        payload = sample_configuration()
        second = copy.deepcopy(payload['evCharger'][0]); second['sn'] = 'ALP_SECOND'
        payload['evCharger'].append(second)
        calls = []
        class Writer(ProductionMethods):
            def __init__(self, sn):
                self._wallbox_serial, self._system_serial = sn, 'SHARED-INV'
                self._settings_write_lock = lock
                self._charge_current_request_id = 0
            async def _async_get(self, path, **kwargs):
                calls.append(('GET', self._wallbox_serial, path))
                document = copy.deepcopy(payload)
                await asyncio.sleep(0)
                return document
            async def _async_authenticated_patch(self, path, document, **kwargs):
                calls.append(('PATCH', self._wallbox_serial, path))
                payload.clear(); payload.update(copy.deepcopy(document))
        a, b = Writer('ALP_TEST'), Writer('ALP_SECOND')
        await asyncio.gather(a.async_update_wallbox_settings(charge_current=10), b.async_update_wallbox_settings(charge_current=14))
        self.assertEqual([box['g2T']['chargeCurrent'] for box in payload['evCharger']], [10, 14])
        self.assertEqual([kind for kind, *_ in calls], ['GET', 'PATCH', 'GET', 'PATCH'])
        self.assertEqual({path for _, _, path in calls}, {'/internal/v1/ess/SHARED-INV'})


class SetupLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import logging
        from datetime import datetime, timedelta, timezone
        tree = ast.parse((ROOT / '__init__.py').read_text())
        setup = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_setup_entry')
        class RemoveImports(ast.NodeTransformer):
            def visit_ImportFrom(self, node):
                return None  # inject dashboard boundary below
        setup = RemoveImports().visit(setup)
        self.entry = SimpleNamespace(entry_id='same-entry', data={
            'username': 'example', 'password': 'secret', 'system_serial': 'OLD-INV', 'wallbox_serial': 'BOX-A'}, options={}, hooks=[])
        self.entry.async_on_unload = self.entry.hooks.append
        self.manager = SimpleNamespace(async_entries=lambda _: [self.entry],
            async_reload=AsyncMock(), async_forward_entry_setups=AsyncMock())
        def update(entry, **kwargs):
            for k, v in kwargs.items():
                setattr(entry, k, v)
        self.manager.async_update_entry = Mock(side_effect=update)
        async def execute(fn, *args):
            return fn(*args)
        self.hass = SimpleNamespace(data={}, session=SimpleNamespace(),
            config_entries=self.manager, async_add_executor_job=execute,
            bus=SimpleNamespace(async_listen_once=lambda *args: lambda: None))
        self.timers = []
        def track(hass, fn, interval):
            self.timers.append((fn, interval))
            return lambda: None
        self.history = SimpleNamespace(enabled=True, record=Mock(), add_identifier=Mock(), async_flush=AsyncMock(), async_close=AsyncMock())
        def api_factory(hass, config, parent, binding, history, lock):
            api = Bound(hass, config, parent, binding, history, lock)
            api.wallbox_generation = lambda data: (data or {}).get('profile')
            return api
        class Coordinator:
            def __init__(self, hass, api, **kwargs):
                self.api, self.data, self.last_update_success = api, None, True
                self.stop_followup_refresh = Mock(); self.stop_live_polling = Mock(); self.start_live_polling = Mock()
                self.async_update_listeners = Mock()
            async def async_config_entry_first_refresh(self):
                self.data = {'profile': 'g2T', 'wallbox_serial': self.api._wallbox_serial}
        self.discover = AsyncMock(return_value=parse_devices([inventory('NEW-INV')]))
        class NotReady(Exception):
            pass
        self.NotReady = NotReady
        ns = {'HomeAssistant': object, 'ConfigEntry': object, 'asyncio': asyncio, 'timedelta': timedelta,
              'dt_util': SimpleNamespace(now=lambda: datetime.now(timezone.utc)),
              'AlphaESSPortalApi': lambda h, c: SimpleNamespace(history=None), 'ApiHistory': lambda *a, **k: self.history,
              'diagnostic_build': lambda: {}, 'discover': self.discover, 'merge_bindings': merge_bindings,
              'resolve_assignments': D['resolve_assignments'], 'exclude_owned': D['exclude_owned'],
              'BoundPortalApi': api_factory, 'AlphaESSWallboxCoordinator': Coordinator,
              'ConfigEntryNotReady': NotReady, 'ConfigEntryAuthFailed': type('AuthFailed', (Exception,), {}),
              'AuthenticationError': AuthenticationError, 'PortalConnectionError': PortalConnectionError,
              'CONF_SYSTEM_SERIAL': 'system_serial', 'CONF_WALLBOX_SERIAL': 'wallbox_serial',
              'CONF_USERNAME': 'username', 'CONF_PASSWORD': 'password', 'CONF_RECORD_API_HISTORY': 'record_api_history',
              'CONF_UPDATE_INTERVAL': 'interval', 'DEFAULT_UPDATE_INTERVAL_SECONDS': 30,
              'DOMAIN': 'bridge', 'PLATFORMS': [], 'EVENT_HOMEASSISTANT_STOP': 'stop',
              'async_track_time_interval': track, '_cleanup_old_entities': Mock(),
              'async_call_later': lambda *args: lambda: None,
              **{name: value for name, value in load_pure_module('portal_observations').items()
                 if name in {'PortalObservations', 'SAMPLE_CHECK_INTERVAL_SECONDS'}},
              'persistent_notification': SimpleNamespace(async_create=Mock(), async_dismiss=Mock()),
              '_LOGGER': logging.getLogger('test-account'), 'async_setup_dashboard': AsyncMock()}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[setup], type_ignores=[])), 'account setup', 'exec'), ns)
        self.setup = ns['async_setup_entry']

    async def rediscover(self):
        callback = next(fn for fn, interval in self.timers if fn.__name__ == 'rediscover')
        await callback(None)

    async def test_startup_after_swap_preserves_entry_and_identity_then_rediscovers(self):
        self.assertTrue(await self.setup(self.hass, self.entry))
        root = self.hass.data['bridge']['same-entry']
        self.assertEqual(root.identity_prefix, 'OLD-INV')
        self.assertEqual(root.api._system_serial, 'NEW-INV')
        self.assertEqual(self.entry.entry_id, 'same-entry')
        self.discover.return_value = parse_devices([inventory('NEWER-INV')])
        await self.rediscover()
        self.assertEqual(self.entry.data['wallboxes']['BOX-A']['identity'], 'OLD-INV')
        self.assertEqual(self.entry.data['wallboxes']['BOX-A']['system_serial'], 'NEWER-INV')
        self.manager.async_reload.assert_awaited_once_with('same-entry')

    async def test_two_same_inverter_boxes_share_lock_and_different_inverters_do_not(self):
        self.discover.return_value = parse_devices([inventory('INV-A', ('BOX-A', 'BOX-B')), inventory('INV-B', ('BOX-C',))])
        await self.setup(self.hass, self.entry)
        children = self.hass.data['bridge']['same-entry'].account_coordinators
        self.assertEqual(len(children), 3)
        self.assertIs(children['BOX-A'].api._settings_write_lock, children['BOX-B'].api._settings_write_lock)
        self.assertIsNot(children['BOX-A'].api._settings_write_lock, children['BOX-C'].api._settings_write_lock)
        self.assertIs(children['BOX-A'].api._account_parent, children['BOX-C'].api._account_parent)
        for child in children.values():
            child.start_live_polling.assert_called_once()

    async def test_failed_inventory_keeps_previous_mapping_and_does_not_reload(self):
        await self.setup(self.hass, self.entry)
        before = copy.deepcopy(self.entry.data)
        self.discover.side_effect = PortalConnectionError(503)
        await self.rediscover()
        self.assertEqual(self.entry.data, before)
        self.manager.async_reload.assert_not_awaited()

    async def test_portal_rename_updates_information_without_reloading_or_renaming_ha(self):
        await self.setup(self.hass, self.entry)
        root = self.hass.data['bridge']['same-entry']
        original_name = root.device_name
        document = inventory('NEW-INV')
        document['ess'][0]['evChargers'][0]['nickName'] = 'Carport'
        self.discover.return_value = parse_devices([document])
        await self.rediscover()
        self.manager.async_reload.assert_not_awaited()
        self.assertEqual(root.portal_name, 'Carport')
        self.assertEqual(root.device_name, original_name)
        self.assertEqual(root.identity_prefix, 'OLD-INV')
        root.async_update_listeners.assert_called_once()
        self.assertEqual(self.entry.data['wallboxes']['BOX-A']['portal_name'], 'Carport')

    async def test_missing_box_is_retained_and_no_live_polling_started(self):
        self.discover.return_value = parse_devices([{'ess': [], 'others': []}])
        await self.setup(self.hass, self.entry)
        root = self.hass.data['bridge']['same-entry']
        self.assertFalse(root.last_update_success)
        self.assertTrue(root.api._binding_missing)
        self.assertEqual(root.identity_prefix, 'OLD-INV')
        root.start_live_polling.assert_not_called()
        self.assertIn('BOX-A', self.entry.data['wallboxes'])

    async def test_inventory_started_during_rename_cannot_restore_an_old_name(self):
        await self.setup(self.hass, self.entry)
        root = self.hass.data['bridge']['same-entry']
        root.api._portal_name_write_revision = 1
        stale = inventory('NEW-INV')
        stale['ess'][0]['evChargers'][0]['nickName'] = 'Old cloud name'
        async def late_inventory(*args):
            # A user-initiated name write completes while discovery is awaiting.
            root.api._portal_name_write_revision = 2
            root.portal_name = 'Verified cloud name'
            stored = self.entry.data['wallboxes']['BOX-A']
            self.entry.data['wallboxes']['BOX-A'] = {**stored, 'portal_name': root.portal_name}
            return parse_devices([stale])
        self.discover.side_effect = late_inventory
        await self.rediscover()
        self.assertEqual(root.portal_name, 'Verified cloud name')
        self.assertEqual(self.entry.data['wallboxes']['BOX-A']['portal_name'], 'Verified cloud name')
        self.manager.async_reload.assert_not_awaited()

    async def test_new_box_adds_on_rediscovery_and_old_box_is_not_deleted(self):
        await self.setup(self.hass, self.entry)
        self.discover.return_value = parse_devices([inventory('NEW-INV', ('BOX-B',))])
        await self.rediscover()
        stored = self.entry.data['wallboxes']
        self.assertTrue(stored['BOX-A']['missing'])
        self.assertFalse(stored['BOX-B']['missing'])
        self.assertEqual(stored['BOX-A']['identity'], 'OLD-INV')
        self.assertEqual(stored['BOX-B']['identity'], 'BOX-B')
        self.manager.async_reload.assert_awaited_once()


class CommandRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_use_each_wallbox_and_its_own_inverter(self):
        from test_authentication_recovery import Session
        for sn, inverter in (('BOX-A', 'INV-A'), ('BOX-B', 'INV-B')):
            with self.subTest(wallbox=sn):
                api, _ = bound_api(sn, inverter)
                api._session = Session([(200, {'evCharger': [{'sn': sn, 'g2T': {'chargeStrategy': 0}}]}),
                                        (200, {'status': 'PendingStart'}), (200, {})])
                api._find_wallbox_data = ProductionMethods._find_wallbox_data
                api._settings_from_wallbox = ProductionMethods._settings_from_wallbox
                await api._async_execute_wallbox_control('START')
                self.assertEqual(api._session.gets, [f'https://example.invalid/internal/v1/ess/{inverter}',
                                  f'https://example.invalid/internal/v1/ev-charger/{sn}/real-status'])
                self.assertEqual(api._session.logins[0],
                                 (f'https://example.invalid/internal/v1/ev-charger/{sn}/events', {'control': 'START'}))


class AccountArchivePrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def test_multiple_wallboxes_keep_distinct_pseudonyms_and_unknown_payloads(self):
        import json
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile
        History = runpy.run_path(str(ROOT / 'api_history.py'))['ApiHistory']
        with TemporaryDirectory() as folder:
            Path(folder, ".storage").mkdir()
            hass = SimpleNamespace(config=SimpleNamespace(path=lambda *parts: str(Path(folder).joinpath(*parts))),
                                   async_add_executor_job=asyncio.to_thread)
            history = History(hass, 'account-entry', True, (), password='SECRET-PASSWORD')
            a = account_ns['WallboxHistory'](history, 'PRIVATE-BOX-A', 'PRIVATE-INVERTER')
            b = account_ns['WallboxHistory'](history, 'PRIVATE-BOX-B', 'PRIVATE-INVERTER')
            a.record('api', method='GET', response={'futureMetric': {'newField': [None, 3.14]}, 'sn': 'PRIVATE-BOX-A'})
            b.record('api', method='GET', response={'futureMetric': {'newField': [None, 0]}, 'sn': 'PRIVATE-BOX-B'})
            with await history.async_export({}, {}) as output, ZipFile(output) as archive:
                raw = b'\n'.join(archive.read(name) for name in archive.namelist())
                self.assertNotIn(b'PRIVATE-', raw)
                self.assertNotIn(b'SECRET-PASSWORD', raw)
                events = [json.loads(line) for line in archive.read('api-verlauf.jsonl').splitlines()]
                self.assertNotEqual(events[0]['wallbox_serial'], events[1]['wallbox_serial'])
                self.assertEqual(events[0]['system_serial'], events[1]['system_serial'])
                self.assertIn(b'futureMetric', raw)
                self.assertIn(b'3.14', raw)
