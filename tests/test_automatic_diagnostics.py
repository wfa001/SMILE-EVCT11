"""Exercise the complete runner against a simulated portal and durable store."""
import asyncio
import ast
import copy
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from zipfile import ZipFile

from bridge_pure_modules import load_pure_module
from test_authentication_recovery import PortalConnectionError, make_api, ROOT
from test_settings_write_lock import FakePortal
import test_api_history as history_tests

A = load_pure_module('automatic_diagnostics')
O = load_pure_module('portal_observations')


def wallbox():
    return {'sn': 'BOX-A', 'model': 'SMILE-G3-EVCT11/S', 'phase': 'three', 'futureMetadata': {'keep': [0, None]},
            'g2T': {'chargeStrategy': 1, 'obcPhase': 1, 'smartMode': False,
                    'powerShareRole': 'STANDALONE', 'isSupportGunLineSelfLock': True,
                    'gunLineSelfLockEnable': True,
                    'timePeriods': [{'isEnable': True, 'startTime': f'0{i}:00', 'endTime': f'0{i}:30',
                                     'chargeMode': 4 if i == 2 else 1, 'chargeCurrent': 16} for i in range(3)]}}


class Store:
    def __init__(self):
        self.data = None
        self.saved = []
        self.fail = False

    async def async_save(self, data):
        if self.fail:
            raise OSError('disk unavailable')
        self.data = copy.deepcopy(data)
        self.saved.append(copy.deepcopy(data))

    async def async_load(self):
        return copy.deepcopy(self.data)


class Server:
    def __init__(self):
        self.time = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        self.original = wallbox()
        self.box = copy.deepcopy(self.original)
        self.gets, self.writes = [], []
        self.after_write = None
        self.before_get = None
        self.connected = False
        self.timestamp = None
        self.shared = False
        self.store = Store()
        self.api = SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A', _binding_missing=False,
            _settings_write_lock=asyncio.Lock(), _command_lock=asyncio.Lock(),
            _account_parent=SimpleNamespace(_authentication_error=None),
            history=SimpleNamespace(enabled=True, record=Mock()),
            _async_get=self.get, _async_authenticated_patch=self.patch,
            _find_wallbox_data=lambda config, sn: next((b for b in config.get('evCharger', []) if b.get('sn') == sn), None))
        self.observer = O['PortalObservations'](self.api, lambda: {'BOX-A': 'INV-A'},
            now=lambda: self.time, today=lambda: self.time.date(), clock=lambda: self.time.timestamp())
        self.runner = self.make_runner()

    def make_runner(self):
        return A['AutomaticDiagnostics'](self.api, self.observer, self.store, Mock(),
            sleep=self.sleep, now=lambda: self.time, home_timezone='Europe/Berlin')

    async def sleep(self, seconds):
        self.time += timedelta(seconds=seconds)
        await asyncio.sleep(0)

    async def get(self, path, *, params=None, step, supplemental):
        self.gets.append((path, copy.deepcopy(params), step))
        assert supplemental
        if self.before_get:
            self.before_get(path, step)
        if path == '/internal/v1/ess/INV-A':
            boxes = [copy.deepcopy(self.box)]
            if self.shared:
                boxes.append({'sn': 'BOX-B', 'g2T': {}})
            return {'basic': {'sysSn': 'INV-A'}, 'evCharger': boxes, 'battery': {'neverWrite': True}}
        if path == '/internal/v1/ev-charger/BOX-A':
            return {'sn': 'BOX-A', 'sysSn': 'INV-A', 'model': self.box['model']}
        if path.endswith('/real-status'):
            return {'status': 'Charging' if self.connected else 'NotInsertedGun', 'gunIsLock': self.connected,
                    'power': 1000 if self.connected else 0,
                    'statusTs': self.timestamp or self.time.isoformat()}
        if path == '/support-hub/charging/pile/match':
            return [{'id': 'CONFIG-A', 'model': 'MODEL-X', 'version': 'variant'}]
        return {'received': True, 'futureMetric': [0, None]}

    async def patch(self, path, payload, *, step, track_feedback):
        assert path == '/internal/v1/ess/INV-A'
        assert list(payload) == ['evCharger']
        assert track_feedback is False
        assert self.store.data is not None, 'Durable journal must exist before every PATCH'
        assert self.api._automatic_test_active
        self.writes.append(copy.deepcopy(payload))
        self.box = copy.deepcopy(payload['evCharger'][0])
        if self.after_write:
            await self.after_write(len(self.writes))


class AutomaticDiagnosticTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = Server()

    async def test_complete_run_changes_one_field_at_a_time_and_restores_after_every_trial(self):
        await self.s.runner.run()
        plan = A['trial_plan'](self.s.original)
        self.assertGreaterEqual(len(plan), 8)
        self.assertEqual(len(self.s.writes), 2 * len(plan))
        for i, (path, value) in enumerate(plan):
            self.assertEqual(self.s.writes[2*i]['evCharger'][0], A['changed_box'](self.s.original, path, value))
            self.assertEqual(self.s.writes[2*i+1]['evCharger'], [self.s.original])
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNone(self.s.store.data)
        self.assertEqual(self.s.runner.report['state'], 'completed')
        self.assertEqual(self.s.runner.report['restoration'], 'original_read_back')
        self.assertTrue(all('events' not in path and 'upgrade' not in path for path, _, _ in self.s.gets))
        self.assertFalse(self.s.api._automatic_test_active)
        self.assertFalse(self.s.observer._test_running)
        self.assertEqual(self.s.api._automatic_test_epoch, 2)

    async def test_read_matrix_includes_bounded_experiments_but_no_unrelated_endpoints(self):
        self.s.connected = True  # Read-only tests work; every active trial is skipped.
        await self.s.runner.run()
        energies = [params for path, params, _ in self.s.gets if path.endswith('/energy')]
        self.assertEqual({p['dimension'] for p in energies}, {'DAY', 'MONTH', 'YEAR', 'HOUR'})
        [power] = [params for path, params, _ in self.s.gets if path.endswith('/power')]
        self.assertEqual(power['beginDateTime'], '2027-01-01T23:00:00Z')
        self.assertEqual(power['endDateTime'], '2027-01-02T22:59:59Z')
        self.assertEqual(self.s.writes, [])
        self.assertEqual(self.s.runner.report['active_tests'], 'vehicle_or_status_not_safe_for_trial')
        self.assertEqual(self.s.runner.report['restoration'], 'not_needed')

    async def test_naive_old_or_missing_status_timestamp_cannot_start_active_tests(self):
        for value in ('2027-01-02T12:00:00', '2020-01-01T00:00:00+00:00', 'invalid'):
            s = Server()
            s.timestamp = value
            await s.runner.run()
            self.assertEqual(s.writes, [])

    async def test_g1t_unknown_model_and_multi_box_have_read_only_coverage(self):
        for model, shared in (('SMILE-EVCT11', False), ('UNKNOWN', False), ('SMILE-G3-EVCT11/S', True)):
            s = Server()
            s.box['model'] = model
            s.shared = shared
            await s.runner.run()
            self.assertFalse(s.writes)
            self.assertEqual(s.runner.report['active_tests'], 'active_layout_not_verified')

    async def test_external_change_is_not_overwritten_by_rollback(self):
        async def change(count):
            if count == 1:
                self.s.box['futureMetadata']['external'] = 7
        self.s.after_write = change
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 1)
        self.assertEqual(self.s.box['futureMetadata']['external'], 7)
        self.assertIsNotNone(self.s.store.data)
        self.assertEqual(self.s.runner.report['state'], 'recovery_required')
        self.assertEqual(self.s.runner.report['restoration'], 'not_confirmed')

    async def test_timeout_after_server_acceptance_restores_only_after_target_is_read_back(self):
        async def fail_once(count):
            if count == 1:
                raise PortalConnectionError(None)
        self.s.after_write = fail_once
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 2)
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNone(self.s.store.data)
        self.assertEqual(self.s.runner.report['state'], 'stopped')
        self.assertEqual(self.s.runner.report['restoration'], 'original_read_back')

    async def test_cancellation_waits_for_inflight_write_then_restores_original(self):
        entered, finish = asyncio.Event(), asyncio.Event()
        async def block_once(count):
            if count == 1:
                entered.set()
                await finish.wait()
        self.s.after_write = block_once
        task = asyncio.create_task(self.s.runner.run())
        await entered.wait()
        task.cancel()
        await asyncio.sleep(0)
        self.assertFalse(task.done())
        finish.set()
        await task
        self.assertEqual(self.s.box, self.s.original)
        self.assertEqual(len(self.s.writes), 2)
        self.assertIsNone(self.s.store.data)
        self.assertFalse(self.s.api._automatic_test_active)

    async def test_connection_during_trial_leaves_journal_and_restore_only_resumes_after_unplug(self):
        async def connect(count):
            if count == 1:
                self.s.connected = True
        self.s.after_write = connect
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 1)
        self.assertIsNotNone(self.s.store.data)
        recovered = self.s.make_runner()
        await recovered.load()
        await recovered.run(recovery_only=True)
        self.assertEqual(len(self.s.writes), 1)
        self.s.connected = False
        await recovered.run(recovery_only=True)
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNone(self.s.store.data)
        self.assertEqual(len(self.s.writes), 2)  # No new trial after recovery.

    async def test_rate_limit_stops_recovery_reads_and_persists_pause_across_restart(self):
        async def limit(count):
            if count == 1:
                raise PortalConnectionError(429)
        self.s.after_write = limit
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 1)
        self.assertIn('not_before', self.s.store.data)
        count = len(self.s.gets)
        self.s.observer._optional_pause_until = 0  # Simulate a fresh HA process.
        recovered = self.s.make_runner()
        await recovered.load()
        await recovered.run(recovery_only=True)
        self.assertEqual(len(self.s.gets), count)
        self.s.time += timedelta(seconds=901)
        await recovered.run(recovery_only=True)
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNone(self.s.store.data)

    async def test_uncertain_write_that_is_not_observed_keeps_journal_until_later_verification(self):
        async def no_apply(path, payload, **kwargs):
            self.s.writes.append(copy.deepcopy(payload))
            raise PortalConnectionError(None)
        self.s.api._async_authenticated_patch = no_apply
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 1)
        self.assertEqual(self.s.box, self.s.original)
        self.assertEqual(self.s.runner.report['restoration'], 'not_confirmed')
        self.s.time += timedelta(seconds=121)
        recovered = self.s.make_runner()
        await recovered.load()
        await recovered.run(recovery_only=True)
        self.assertIsNone(self.s.store.data)
        self.assertEqual(len(self.s.writes), 1)

    async def test_save_failure_authentication_pause_and_recording_disabled_cannot_write(self):
        self.s.store.fail = True
        await self.s.runner.run()
        self.assertFalse(self.s.writes)
        self.assertIsNone(self.s.runner.journal)
        for disabled in ('auth', 'history'):
            s = Server()
            if disabled == 'auth':
                s.api._account_parent._authentication_error = 'paused'
            else:
                s.api.history.enabled = False
            await s.runner.run()
            self.assertFalse(s.gets)
            self.assertFalse(s.writes)

    async def test_tampered_or_old_assignment_journal_never_creates_a_write(self):
        original = self.s.original
        target = copy.deepcopy(original)
        target['houseHoldCurrent'] = 999
        for system in ('INV-A', 'OTHER'):
            self.s.runner.journal = {'format': 1, 'wallbox_serial': 'BOX-A', 'system_serial': system,
                'original': original, 'target': target, 'started_at': self.s.time.isoformat()}
            await self.s.runner.run(recovery_only=True)
            self.assertFalse(self.s.writes)
            self.assertEqual(self.s.runner.report['state'], 'recovery_required')

    async def test_display_failure_cannot_interrupt_the_recovery(self):
        self.s.runner.notify = Mock(side_effect=RuntimeError('display failed'))
        await self.s.runner.run()
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNone(self.s.store.data)

    async def test_plan_never_invents_missing_globals_permissions_limits_or_g1t_phase_controls(self):
        paths = {path for path, value in A['trial_plan'](self.s.original)}
        self.assertNotIn(('g2T', 'chargeStrategy'), paths)
        self.assertNotIn(('houseHoldCurrent',), paths)
        self.assertNotIn(('allowInstallersControl',), paths)
        self.assertNotIn(('g2T', 'chargeCurrent'), paths)
        without_phase = copy.deepcopy(self.s.original)
        without_phase.pop('phase')
        self.assertNotIn(('g2T', 'obcPhase'), {p for p, v in A['trial_plan'](without_phase)})
        for p in self.s.original['g2T']['timePeriods']:
            p['isEnable'] = False
        self.s.original['g2T']['timePeriods'][0]['isEnable'] = True
        self.assertNotIn(('g2T', 'timePeriods', 0, 'isEnable'),
                         {path for path, value in A['trial_plan'](self.s.original)})

    async def test_existing_api_blocks_new_user_settings_and_commands_during_the_test(self):
        portal = FakePortal()
        portal._automatic_test_active = True
        for action in (portal.async_update_wallbox_settings(charge_current=10),
                       portal.async_update_time_period(0, enabled=False)):
            with self.assertRaises(ValueError):
                await action
        self.assertFalse(portal.patches)
        api, session = make_api([])
        api._automatic_test_active = True
        with self.assertRaises(ValueError):
            await api.async_control_wallbox('START')
        self.assertFalse(session.gets)
        self.assertFalse(session.logins)

    async def test_an_old_queued_setting_is_not_sent_after_a_test_epoch(self):
        api = FakePortal()
        await api._settings_write_lock.acquire()
        task = asyncio.create_task(api.async_update_wallbox_settings(charge_current=10))
        await asyncio.sleep(0)
        api._automatic_test_epoch = 2
        api._settings_write_lock.release()
        with self.assertRaises(ValueError):
            await task
        self.assertFalse(api.patches)

    async def test_an_old_queued_start_command_is_not_sent_after_a_test_epoch(self):
        api, session = make_api([])
        await api._command_lock.acquire()
        task = asyncio.create_task(api.async_control_wallbox('START'))
        await asyncio.sleep(0)
        api._automatic_test_epoch = 2
        api._command_lock.release()
        with self.assertRaises(ValueError):
            await task
        self.assertFalse(session.gets)
        self.assertFalse(session.logins)

    async def test_existing_global_fields_are_changed_without_inventing_strategy_or_missing_fields(self):
        for mode, current in ((1, None), (4, 10)):
            s = Server()
            s.original['g2T'].update(chargeStrategy=0, chargeMode=mode)
            if current is not None:
                s.original['g2T']['chargeCurrent'] = current
            s.box = copy.deepcopy(s.original)
            await s.runner.run()
            self.assertEqual(s.box, s.original)
            paths = [row['test'] for row in s.runner.report['steps']]
            self.assertIn('g2T.chargeMode' if mode == 1 else 'g2T.chargeCurrent', paths)
            self.assertNotIn('g2T.chargeStrategy', paths)
            self.assertTrue(all(w['evCharger'][0]['g2T']['chargeStrategy'] == 0 for w in s.writes))

    async def test_power_history_uses_23_or_25_hour_days_at_dst_changes(self):
        for instant, expected_hours in ((datetime(2027, 3, 28, 12, tzinfo=timezone.utc), 23),
                                        (datetime(2027, 10, 31, 12, tzinfo=timezone.utc), 25)):
            s = Server()
            s.time, s.connected = instant, True
            await s.runner.run()
            [params] = [params for path, params, step in s.gets if path.endswith('/power')]
            begin = datetime.fromisoformat(params['beginDateTime'].replace('Z', '+00:00'))
            end = datetime.fromisoformat(params['endDateTime'].replace('Z', '+00:00'))
            self.assertEqual((end - begin).total_seconds() + 1, expected_hours * 3600)

    async def test_snapshot_contains_progress_not_the_private_rollback_document(self):
        await self.s.runner.run()
        report = self.s.observer.snapshot()['automatic_checks']['BOX-A']
        self.assertEqual(report['restoration'], 'original_read_back')
        self.assertNotIn('original', report)
        self.assertNotIn('target', report)
        self.assertNotIn('futureMetadata', str(report))

    async def test_cancel_before_first_task_tick_cannot_start_writes_after_unload(self):
        task = self.s.runner.start(asyncio.create_task)
        self.assertIs(task, self.s.runner.start(asyncio.create_task))
        await self.s.runner.stop()
        await asyncio.sleep(0)
        self.assertFalse(self.s.gets)
        self.assertFalse(self.s.writes)
        self.assertIsNone(self.s.runner.task)
        await self.s.runner.start(asyncio.create_task)
        self.assertEqual(self.s.runner.report['state'], 'completed')

    async def test_failed_journal_deletion_preserves_pending_state_even_after_original_readback(self):
        async def fail_deletion(count):
            if count == 2:
                self.s.store.fail = True
        self.s.after_write = fail_deletion
        await self.s.runner.run()
        self.assertEqual(len(self.s.writes), 2)
        self.assertEqual(self.s.box, self.s.original)
        self.assertIsNotNone(self.s.store.data)
        self.assertIsNotNone(self.s.runner.journal)
        self.assertEqual(self.s.runner.report['state'], 'recovery_required')
        self.s.store.fail = False
        await self.s.runner.run(recovery_only=True)
        self.assertIsNone(self.s.store.data)
        self.assertIsNone(self.s.runner.journal)
        self.assertEqual(len(self.s.writes), 2)

    async def test_account_observer_never_runs_optional_probes_during_active_tests(self):
        self.s.observer._test_running = True
        await self.s.observer.async_sample()
        self.assertEqual(await self.s.observer.async_check_models('BOX-A', 'INV-A'),
                         'wait_for_diagnostic_pause')
        self.assertFalse(self.s.gets)

    async def test_button_second_press_cancels_and_next_press_with_a_journal_only_restores(self):
        tree = ast.parse((ROOT / 'button.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlphaESSAutomaticCheckButton')
        class Base:
            def __init__(self, co, entry, key): self.coordinator = co
        ns = {'AlphaESSWallboxEntity': Base, 'ButtonEntity': type('ButtonEntity', (), {}),
              'EntityCategory': SimpleNamespace(DIAGNOSTIC='diagnostic'), 'HomeAssistantError': RuntimeError}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(ROOT / 'button.py'), 'exec'), ns)
        button = ns[cls.name](None, None)
        button._prepare = AsyncMock()
        button.hass = SimpleNamespace(async_create_task=asyncio.create_task)
        button._runner = self.s.runner
        await button.async_press()
        self.assertIsNotNone(self.s.runner.task)
        await button.async_press()
        self.assertIsNone(self.s.runner.task)
        self.assertFalse(self.s.gets)
        self.s.runner.journal = {'pending': True}
        start = Mock()
        self.s.runner.start = start
        await button.async_press()
        start.assert_called_once_with(asyncio.create_task, recovery_only=True)


class AutomaticDiagnosticPrivacyTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = history_tests.ApiHistoryTests.asyncSetUp
    history = history_tests.ApiHistoryTests.history

    async def test_new_get_paths_and_step_reports_keep_evidence_without_private_identifiers(self):
        api, _ = make_api([(200, {'sn': 'PRIVATE-CHARGER', 'sysSn': 'PRIVATE-INVERTER',
                                 'futureMetric': [0, None], 'accessToken': 'PRIVATE-TOKEN'})] * 2)
        api._wallbox_serial, api._system_serial = 'PRIVATE-CHARGER', 'PRIVATE-INVERTER'
        api.history = self.history()
        for value in ('PRIVATE-CHARGER', 'PRIVATE-INVERTER'):
            api.history.add_identifier(value)
        api._token, api._expires_at = 'test', float('inf')
        await api._async_get('/internal/v1/ess/PRIVATE-INVERTER',
            step='automatic check configuration', supplemental=True)
        await api._async_get('/internal/v1/ev-charger/PRIVATE-CHARGER/energy',
            params={'dimension': 'HOUR', 'startDate': '2027-01-02', 'endDate': '2027-01-02'},
            step='automatic check energy_hour_experimental', supplemental=True)
        api.history.record('bridge', event='automatic_check_progress', report={
            'state': 'completed', 'steps': [{'test': 'g2T.obcPhase', 'result': 'target_and_original_read_back'}]})
        with await api.history.async_export({}, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            for value in (b'PRIVATE-CHARGER', b'PRIVATE-INVERTER', b'PRIVATE-TOKEN'):
                self.assertNotIn(value, raw)
            events = list(map(json.loads, archive.read('api-verlauf.jsonl').splitlines()))
            self.assertEqual(events[0]['endpoint'], '/internal/v1/ess/[system]')
            self.assertEqual(events[1]['endpoint'], '/internal/v1/ev-charger/[wallbox]/energy')
            self.assertTrue(events[1]['wallbox_serial'].startswith('id-'))
            self.assertTrue(events[1]['system_serial'].startswith('id-'))
            self.assertEqual(events[1]['request']['dimension'], 'HOUR')
            self.assertIn(b'futureMetric', raw)
            self.assertIn(b'automatic_check_progress', raw)
