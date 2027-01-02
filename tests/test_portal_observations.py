"""Exercise optional diagnostic reads without account access or hardware writes."""
import asyncio
import ast
import copy
from datetime import date
import json
from pathlib import Path
import runpy
from bridge_pure_modules import load_pure_module
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from zipfile import ZipFile

from test_account_discovery import inventory
import test_api_history as history_tests
from test_authentication_recovery import make_api, PortalConnectionError

ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'alphaess_portal_bridge'
O = load_pure_module('portal_observations')
Observer = O['PortalObservations']


def registered_sampling_timer_seconds():
    """Use the production HA timer cadence in the simulated scheduler."""
    tree = ast.parse((ROOT / '__init__.py').read_text())
    timer = next(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'async_track_time_interval'
                 and any(isinstance(arg, ast.Attribute) and arg.attr == 'async_sample'
                         for arg in node.args))
    delta = timer.args[2]
    seconds = next(kw.value for kw in delta.keywords if kw.arg == 'seconds')
    return O[seconds.id] if isinstance(seconds, ast.Name) else seconds.value


class ObservationTests(unittest.TestCase):
    def test_short_external_setting_changes_are_sampled_without_extra_gets(self):
        now = [0]
        api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
                              _find_wallbox_data=lambda document, sn: document)
        observer = Observer(api, lambda: {}, clock=lambda: now[0])
        settings = {'chargeStrategy': 1, 'obcPhase': 3,
                    'timePeriods': [{'isEnable': True, 'startTime': f'{i:02}:00',
                                     'endTime': f'{i+1:02}:00'} for i in range(3)]}
        data = {'wallbox_serial': 'BOX', 'configuration': {'g2T': settings},
                'wallbox_status': {'status': 'ChargingStopped'}, 'wallbox_status_source': 'real_status'}
        for index, value in ((None, None), (2, False), (0, False), (0, True), (2, True)):
            if index is not None:
                settings['timePeriods'][index]['isEnable'] = value
            observer.observe_wallbox(data, api)
            now[0] += 5
        observations = [c.kwargs['observation'] for c in api.history.record.call_args_list
                        if c.kwargs.get('event') == 'pending_test_observation']
        self.assertEqual([o['schedule']['active_count'] for o in observations], [3, 2, 1, 2, 3])
        observer.observe_wallbox(data, api)
        self.assertEqual(sum(c.kwargs.get('event') == 'pending_test_observation'
                             for c in api.history.record.call_args_list), 5)
        settings['obcPhase'] = 1
        observer.observe_wallbox(data, api)
        settings['chargeStrategy'] = 2
        observer.observe_wallbox(data, api)
        self.assertEqual(sum(c.kwargs.get('event') == 'pending_test_observation'
                             for c in api.history.record.call_args_list), 7)
        settings['timePeriods'][0]['startTime'] = '00:10'
        observer.observe_wallbox(data, api)
        self.assertEqual(sum(c.kwargs.get('event') == 'pending_test_observation'
                             for c in api.history.record.call_args_list), 8)

    def test_hidden_flags_are_evidence_not_new_write_permissions(self):
        box = {'g1T': {'obcPhase': 3, 'timePeriods': [], 'enableObcSet': True},
               'powerShare': {'availability': 'HIDDEN_NOT_SUPPORTED', 'canEditEnabled': False,
                              'canEditTotalPowerLimited': True},
               'futureField': {'newMetric': 19.74}}
        observation = O['wallbox_observation'](box, {'ev7_chgenergy_real': 0}, {'status': 'PendingStart'})
        self.assertEqual(observation['profile'], 'g1T')
        self.assertEqual(observation['reported_capabilities']['powerShare.availability'], 'HIDDEN_NOT_SUPPORTED')
        self.assertTrue(observation['reported_capabilities']['g1T.enableObcSet'])
        schema = {row['path']: row['type'] for row in observation['configuration_schema']}
        self.assertEqual(schema['futureField.newMetric'], 'float')
        self.assertEqual(schema['g1T.timePeriods'], 'list')
        self.assertEqual(observation['session_candidate_fields'],
                         {'system': ['ev7_chgenergy_real'], 'selected_status': []})
        self.assertEqual(observation['interpretation'], 'reported_fields_only_not_control_permission')

    def test_system_fallback_is_not_mislabeled_as_a_real_status_reply(self):
        observation = O['wallbox_observation']({'g1T': {}}, {}, {'ev1_chgenergy_real': 0},
                                             status_source='system')
        self.assertEqual(observation['selected_status_source'], 'system')
        self.assertEqual(observation['session_candidate_fields']['selected_status'], ['ev1_chgenergy_real'])

    def test_live_numeric_wallbox_code_is_only_an_unconfirmed_diagnostic_hint(self):
        status = {'status': 'Fault', 'faultCode': 39}
        for profile in ('g1T', 'g2T'):
            observation = O['wallbox_observation']({profile: {}}, {}, status, status_source='real_status')
            hint = observation['live_fault_catalog_candidate']
            self.assertEqual(hint['field'], 'wallbox_status.faultCode')
            self.assertEqual(hint['candidate']['name'], 'EVChargerLost')
            self.assertFalse(hint['candidate']['verified_for_source'])
            fallback = O['wallbox_observation']({profile: {}}, status, status, status_source='system')
            self.assertIsNone(fallback['live_fault_catalog_candidate'])
        self.assertEqual(status, {'status': 'Fault', 'faultCode': 39})

    def test_changes_are_recorded_and_failed_settings_reads_cannot_remove_fields(self):
        api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
                              _find_wallbox_data=lambda document, sn: document)
        observer = Observer(api, lambda: {})
        data = {'wallbox_serial': 'BOX-A', 'configuration': {'g1T': {'enable': True, 'newField': 3}}}
        observer.observe_wallbox(data, api)
        observer.observe_wallbox(copy.deepcopy(data), api)
        self.assertEqual(sum(call.kwargs.get('event') == 'portal_field_observation'
                             for call in api.history.record.call_args_list), 1)
        failed = {**data, 'configuration': {}, 'configuration_read_ok': False}
        observer.observe_wallbox(failed, api)
        self.assertEqual(sum(call.kwargs.get('event') == 'portal_field_observation'
                             for call in api.history.record.call_args_list), 1)
        data['configuration']['g1T'] = {'enable': False, 'futureMetric': 0}
        observer.observe_wallbox(data, api)
        event = api.history.record.call_args.kwargs
        self.assertEqual(event['added_fields'], ['g1T.futureMetric'])
        self.assertEqual(event['removed_fields'], ['g1T.newField'])
        snapshot = observer.snapshot()
        snapshot['wallboxes'].clear()
        self.assertTrue(observer.snapshot()['wallboxes'])

    def test_ambiguous_site_is_not_chosen_even_with_a_matching_inverter(self):
        result = O['matched_sites']({'site-A': inventory(), 'site-B': inventory()}, {'BOX-A': 'INV-A'})
        self.assertEqual(result, {})
        self.assertEqual(O['matched_sites']({'site-A': inventory()}, {'BOX-A': 'INV-WRONG'}), {})


class SamplingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 10
        self.faults = [{'sysSn': 'INV-A', 'errorCode': 'UNKNOWN-NEW-FAULT', 'errorLevel': 'WARNING'},
                       {'sysSn': 'BOX-A', 'errorCode': 39}, {'sysSn': 'UNRELATED', 'errorCode': 99}]
        self.api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
                                   _authentication_error=None, _async_get=AsyncMock(side_effect=self.reply))
        self.observer = Observer(self.api, lambda: {'BOX-A': 'INV-A'}, clock=lambda: self.now,
                                 today=lambda: date(2026, 12, 26))

    async def reply(self, path, *, params=None, step, supplemental):
        self.assertTrue(supplemental)
        if path.endswith('/sites'):
            return [{'id': 'site-A'}]
        if path.endswith('/devices'):
            return inventory()
        if path.startswith('/internal/v1/ev-charger/BOX-A'):
            if path.endswith('/energy'):
                self.assertEqual(params, {'dimension': 'DAY', 'startDate': '2026-12-20', 'endDate': '2026-12-26'})
                return {'ts': ['2026-12-26'], 'evCharger': [None], 'newEnergyField': 0}
            return {'sn': 'BOX-A', 'model': 'SMILE-EVCT11', 'setting': {'enable': False},
                    'futureField': {'unseenFlag': True}}
        if path.endswith('/faults'):
            return copy.deepcopy(self.faults)
        self.assertEqual(path, '/internal/v1/sites/site-A/fault')
        self.assertIn(params['sysSn'], ('INV-A', 'BOX-A'))
        return {**params, 'errorContent': 'Manufacturer solution', 'futureFaultMetric': [0, None, 2]}

    async def test_reads_faults_and_inverter_details_without_changing_the_wallbox(self):
        await self.observer.async_sample()
        paths = [call.args[0] for call in self.api._async_get.call_args_list]
        self.assertEqual(len(paths), 9)
        self.assertFalse(any('events' in path or 'un-bind' in path or 'iterate' in path for path in paths))
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(len(site['faults']), 3)
        self.assertEqual(len(site['fault_details']), 2)
        self.assertEqual(site['fault_details'][0]['response']['errorCode'], 'UNKNOWN-NEW-FAULT')
        self.assertEqual(site['fault_details'][0]['response']['futureFaultMetric'], [0, None, 2])
        [wallbox] = self.observer.snapshot()['optional_reads']['wallbox_readbacks']
        self.assertEqual(wallbox['sources']['charge_strategy']['response']['setting']['enable'], False)
        self.assertEqual(wallbox['sources']['energy_seven_days']['response']['evCharger'], [None])
        await self.observer.async_sample()
        self.assertEqual(self.api._async_get.await_count, 9)

    async def test_startup_offset_does_not_skip_the_next_diagnostic_refresh(self):
        starts = []
        async def reply(path, **kwargs):
            if kwargs['step'] == 'diagnostic site list':
                starts.append(self.now)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = reply
        self.now = 15.001  # Initial read fires separately, fifteen seconds after setup.
        await self.observer.async_sample()
        interval = registered_sampling_timer_seconds()
        for nominal in range(interval, 346, interval):
            self.now = nominal + .001
            await self.observer.async_sample()
        self.assertEqual(len(starts), 2)
        self.assertGreaterEqual(starts[1] - starts[0], O['SAMPLE_INTERVAL_SECONDS'])
        self.assertLessEqual(starts[1] - starts[0], 330.01)

    async def test_timer_jitter_does_not_double_interval_or_increase_request_rate(self):
        starts = []
        async def reply(path, **kwargs):
            if kwargs['step'] == 'diagnostic site list':
                starts.append(self.now)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = reply
        self.now = 15.004
        await self.observer.async_sample()
        interval = registered_sampling_timer_seconds()
        for index, nominal in enumerate(range(interval, 1801, interval)):
            self.now = nominal + (.001 if index % 2 else .004)
            await self.observer.async_sample()
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertGreaterEqual(len(gaps), 4)
        self.assertTrue(all(O['SAMPLE_INTERVAL_SECONDS'] - 1e-6 <= gap <= 330.01 for gap in gaps), gaps)

    async def test_frequent_timer_checks_still_respect_rate_limit_cooldown(self):
        starts = []
        async def limited(path, **kwargs):
            starts.append(self.now)
            raise PortalConnectionError(429)
        self.api._async_get.side_effect = limited
        self.now = 15.001
        await self.observer.async_sample()
        interval = registered_sampling_timer_seconds()
        for nominal in range(interval, 946, interval):
            self.now = nominal + .001
            await self.observer.async_sample()
        self.assertEqual(len(starts), 2)
        self.assertGreaterEqual(starts[1] - starts[0], 900)
        self.assertLessEqual(starts[1] - starts[0], 930.01)

    async def test_unavailable_direct_read_retains_raw_fields_and_other_sources_still_succeed(self):
        await self.observer.async_sample()
        previous = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']['charge_strategy']
        async def missing(path, **kwargs):
            if path.endswith('/charge-strategy'):
                raise PortalConnectionError(404)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = missing
        self.now += 300
        await self.observer.async_sample()
        sources = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']
        self.assertEqual(sources['charge_strategy']['result'], 'request_failed')
        self.assertEqual(sources['charge_strategy']['response'], previous['response'])
        self.assertEqual(sources['charge_strategy']['observed_at'], previous['observed_at'])
        self.assertEqual(sources['advanced_strategy']['result'], 'received')
        self.now += 300
        await self.observer.async_sample()
        self.assertEqual(self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]
                         ['sources']['charge_strategy']['result'], 'unsupported_or_forbidden_cooldown')

    async def test_large_wallbox_inventory_limits_direct_requests_without_reassigning(self):
        self.observer.bindings = lambda: {f'BOX-{letter}': 'INV-A' for letter in 'ABCDE'}
        await self.observer.async_sample()
        self.assertEqual(self.observer.snapshot()['optional_reads']['wallbox_reads_result'], 'too_many_wallboxes')
        self.assertFalse(any('/ev-charger/' in call.args[0] for call in self.api._async_get.call_args_list))

    async def test_cancel_during_direct_read_preserves_previous_reply_without_claiming_it_is_fresh(self):
        await self.observer.async_sample()
        previous = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']['details']
        entered = asyncio.Event()
        async def blocked(path, **kwargs):
            if path == '/internal/v1/ev-charger/BOX-A':
                entered.set()
                await asyncio.Event().wait()
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = blocked
        self.now += 300
        task = asyncio.create_task(self.observer.async_sample())
        await entered.wait()
        self.observer.stop()
        with self.assertRaises(asyncio.CancelledError):
            await task
        current = self.observer.snapshot()['optional_reads']['wallbox_readbacks'][0]['sources']['details']
        self.assertEqual(current['result'], 'interrupted')
        self.assertEqual(current['response'], previous['response'])
        self.assertEqual(current['observed_at'], previous['observed_at'])

    async def test_transient_fault_failure_keeps_previous_data_and_timestamp(self):
        await self.observer.async_sample()
        previous = self.observer.snapshot()['optional_reads']['sites'][0]
        async def broken(path, **kwargs):
            if path.endswith('/faults'):
                raise PortalConnectionError(503)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = broken
        self.now += 300
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults_result'], 'request_failed')
        self.assertEqual(site['faults_http_status'], 503)
        self.assertEqual(site['faults'], previous['faults'])
        self.assertEqual(site['faults_observed_at'], previous['faults_observed_at'])

    async def test_changed_fault_schema_is_raw_evidence_and_does_not_clear_previous_faults(self):
        await self.observer.async_sample()
        async def changed(path, **kwargs):
            if path.endswith('/faults'):
                return {'futureEnvelope': []}
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = changed
        self.now += 300
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults_result'], 'unexpected_schema')
        self.assertEqual(site['faults'], self.faults)

    async def test_rate_limit_stops_optional_batch_and_delays_next_attempt(self):
        async def limited(path, **kwargs):
            if path.endswith('/fault'):
                raise PortalConnectionError(429)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = limited
        await self.observer.async_sample()
        self.assertEqual(sum(call.args[0].endswith('/fault') for call in self.api._async_get.call_args_list), 1)
        self.assertEqual(self.observer.snapshot()['optional_reads']['result'], 'request_failed')
        count = self.api._async_get.await_count
        self.now += 300
        await self.observer.async_sample()
        self.assertEqual(self.api._async_get.await_count, count)

    async def test_overall_timeout_releases_sampler_and_preserves_previous_observations(self):
        await self.observer.async_sample()
        previous = self.observer.snapshot()['optional_reads']['sites']
        async def blocked(*args, **kwargs):
            await asyncio.Event().wait()
        self.api._async_get.side_effect = blocked
        self.now += 300
        original_timeout = asyncio.timeout
        with patch.object(asyncio, 'timeout', side_effect=lambda seconds: original_timeout(0.001)) as timeout:
            await self.observer.async_sample()
        timeout.assert_called_once_with(20)
        self.assertIsNone(self.observer._running)
        self.assertEqual(self.observer.snapshot()['optional_reads']['result'], 'request_failed')
        self.assertEqual(self.observer.snapshot()['optional_reads']['sites'], previous)

    async def test_missing_optional_endpoint_uses_cooldown_without_pausing_authentication(self):
        async def missing(path, **kwargs):
            if path.endswith('/faults'):
                raise PortalConnectionError(404)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = missing
        await self.observer.async_sample()
        self.now += 300
        await self.observer.async_sample()
        self.assertEqual(sum(call.args[0].endswith('/faults') for call in self.api._async_get.call_args_list), 1)
        self.assertIsNone(self.api._authentication_error)
        self.assertEqual(self.observer.snapshot()['optional_reads']['sites'][0]['faults_result'],
                         'unsupported_or_forbidden_cooldown')

    async def test_does_not_poll_when_recording_disabled_auth_paused_or_stopped(self):
        for condition in ('disabled', 'paused', 'stopped'):
            self.api.history.enabled = condition != 'disabled'
            self.api._authentication_error = 'paused' if condition == 'paused' else None
            if condition == 'stopped':
                self.observer.stop()
            await self.observer.async_sample()
        self.api._async_get.assert_not_awaited()

    async def test_invalid_partial_inventory_and_ambiguous_sites_never_get_fault_requests(self):
        for ids in ([{'id': '../invalid'}], [{'id': f'site-{i}'} for i in range(5)],
                    [{'id': 'site-A'}, {'id': 'site-B'}]):
            async def reply(path, **kwargs):
                if path.endswith('/sites'):
                    return ids
                return inventory()
            self.api._async_get = AsyncMock(side_effect=reply)
            observer = Observer(self.api, lambda: {'BOX-A': 'INV-A'})
            await observer.async_sample()
            self.assertFalse(any(call.args[0].endswith('/faults') for call in self.api._async_get.call_args_list))

    async def test_detail_budget_and_duplicate_faults_do_not_multiply_reads(self):
        self.faults = [{'sysSn': 'BOX-A', 'errorCode': n} for n in range(10)] * 2
        await self.observer.async_sample()
        self.assertEqual(sum(call.args[0].endswith('/fault') for call in self.api._async_get.call_args_list), 3)

    async def test_six_brief_faults_all_get_details_even_after_the_list_is_empty(self):
        self.faults = [{'sysSn': 'INV-A', 'errorCode': str(100000 + n), 'ts': '2026-12-28 16:06:00'}
                       for n in range(6)]
        await self.observer.async_sample()
        self.faults = []
        self.now += 300
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults'], [])
        self.assertEqual(len(site['fault_history']), 6)
        self.assertTrue(all(event['detail']['result'] == 'received' for event in site['fault_history']))
        calls = [call for call in self.api._async_get.call_args_list if call.args[0].endswith('/fault')]
        self.assertEqual({call.kwargs['params']['errorCode'] for call in calls},
                         {str(100000 + n) for n in range(6)})
        self.assertEqual(len(calls), 6)
        self.now += 300
        await self.observer.async_sample()
        self.assertEqual(sum(call.args[0].endswith('/fault') for call in self.api._async_get.call_args_list), 6)

    async def test_catalog_enriches_inverter_and_wallbox_history_without_changing_raw_faults(self):
        self.faults = [{'sysSn': 'INV-A', 'errorCode': '100007', 'errorTitle': 'Insulation_fault'},
                       {'sysSn': 'BOX-A', 'errorCode': '200014', 'errorTitle': 'Relay abnormal'}]
        original = copy.deepcopy(self.faults)
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults'], original)
        self.assertEqual(self.faults, original)
        self.assertEqual(len(site['fault_history']), 2)
        for event in site['fault_history']:
            self.assertEqual(event['code_interpretation']['mapping'], 'app_code_title_match')
        self.assertEqual(self.observer.inverter_context('BOX-A', 'INV-A')['count'], 1)

    async def test_failed_details_rotate_instead_of_starving_the_rest(self):
        self.faults = [{'sysSn': 'INV-A', 'errorCode': str(n)} for n in range(6)]
        async def broken(path, **kwargs):
            if path.endswith('/fault'):
                raise PortalConnectionError(503)
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = broken
        for _ in range(2):
            await self.observer.async_sample()
            self.now += 300
        codes = [call.kwargs['params']['errorCode'] for call in self.api._async_get.call_args_list
                 if call.args[0].endswith('/fault')]
        self.assertEqual(len(codes), 6)
        self.assertEqual(set(codes), {str(n) for n in range(6)})

    async def test_detail_budget_is_fair_across_sites(self):
        self.observer.bindings = lambda: {'BOX-A': 'INV-A', 'BOX-B': 'INV-B'}
        async def reply(path, **kwargs):
            if path.endswith('/sites'):
                return [{'id': 'site-A'}, {'id': 'site-B'}]
            if path.endswith('/devices'):
                return inventory('INV-B', ('BOX-B',)) if 'site-B' in path else inventory()
            if path.endswith('/faults'):
                sn = 'INV-B' if 'site-B' in path else 'INV-A'
                return [{'sysSn': sn, 'errorCode': str(n)} for n in range(4)]
            if path.endswith('/fault'):
                raise PortalConnectionError(503)
            return {}
        self.api._async_get.side_effect = reply
        for _ in range(3):
            await self.observer.async_sample()
            self.now += 300
        calls = [call for call in self.api._async_get.call_args_list if call.args[0].endswith('/fault')]
        self.assertEqual(len(calls), 9)
        self.assertEqual(len({(call.args[0], call.kwargs['params']['errorCode']) for call in calls}), 8)

    async def test_history_is_bounded_and_expires_and_new_occurrences_are_separate(self):
        self.faults = [{'sysSn': 'INV-A', 'errorCode': '100000', 'ts': str(n)} for n in range(40)]
        await self.observer.async_sample()
        self.assertEqual(len(self.observer.snapshot()['optional_reads']['sites'][0]['fault_history']), 32)
        self.faults = []
        self.now += 86401
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['fault_history'], [])

    async def test_malformed_list_cannot_clear_history_or_report_all_clear(self):
        await self.observer.async_sample()
        self.faults = [None]
        self.now += 300
        await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults_result'], 'unexpected_schema')
        self.assertEqual(len(site['fault_history']), 2)  # unrelated device excluded

    async def test_partial_timeout_keeps_received_list_and_interrupts_pending_detail(self):
        async def blocked(path, **kwargs):
            if path.endswith('/fault'):
                await asyncio.Event().wait()
            return await self.reply(path, **kwargs)
        self.api._async_get.side_effect = blocked
        original_timeout = asyncio.timeout
        with patch.object(asyncio, 'timeout', side_effect=lambda seconds: original_timeout(0.01)):
            await self.observer.async_sample()
        [site] = self.observer.snapshot()['optional_reads']['sites']
        self.assertEqual(site['faults'], self.faults)
        self.assertEqual(len(site['fault_history']), 2)
        self.assertEqual(site['fault_details'][0]['result'], 'interrupted')
        self.assertEqual(self.observer.snapshot()['optional_reads']['result'], 'request_failed')

    async def test_success_and_failure_notify_entities_and_changed_binding_is_not_fresh(self):
        notify = Mock()
        self.observer._on_change = notify
        await self.observer.async_sample()
        self.assertTrue(self.observer.inverter_context('BOX-A', 'INV-A')['fresh'])
        self.observer.bindings = lambda: {}
        self.assertFalse(self.observer.inverter_context('BOX-A', 'INV-A')['fresh'])
        self.now += 300
        self.api._async_get.side_effect = PortalConnectionError(503)
        await self.observer.async_sample()
        self.assertEqual(notify.call_count, 2)

    async def test_no_concurrent_sampler_and_inflight_reads_cancel_on_unload(self):
        entered = asyncio.Event()
        async def blocked(*args, **kwargs):
            entered.set()
            await asyncio.Event().wait()
        self.api._async_get.side_effect = blocked
        task = asyncio.create_task(self.observer.async_sample())
        await entered.wait()
        await self.observer.async_sample()
        self.assertEqual(self.api._async_get.await_count, 1)
        self.observer.stop()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIsNone(self.observer._running)


class ObservationPrivacyTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = history_tests.ApiHistoryTests.asyncSetUp
    history = history_tests.ApiHistoryTests.history

    async def test_direct_energy_records_pseudonymous_wallbox_relation_and_unmapped_fields(self):
        history = self.history()
        payload = {'ts': ['2026-12-26'], 'evCharger': [0, None, 12.78], 'futureFormat': {'raw': False}}
        api, _ = make_api([(200, payload)])
        api.history = history
        api._token, api._expires_at = 'test', float('inf')
        await api._async_get('/internal/v1/ev-charger/PRIVATE-SERIAL/energy',
            params={'dimension': 'DAY', 'startDate': '2026-12-20', 'endDate': '2026-12-26'},
            step='diagnostic wallbox energy', supplemental=True)
        with await history.async_export({}, {}) as output, ZipFile(output) as archive:
            events = list(map(json.loads, archive.read('api-verlauf.jsonl').splitlines()))
            self.assertEqual(events[0]['endpoint'], '/internal/v1/ev-charger/[wallbox]/energy')
            self.assertTrue(events[0]['wallbox_serial'].startswith('id-'))
            self.assertNotIn(b'PRIVATE-SERIAL', archive.read('api-verlauf.jsonl'))
            [response] = map(json.loads, archive.read('api-antworten.jsonl').splitlines())
            self.assertEqual(response['response'], payload)

    async def test_new_fault_sources_and_archive_remove_names_addresses_and_ids(self):
        history = self.history()
        history.add_private_context({'name': 'Private Home', 'address': 'Private Street 42',
                                     'devices': [{'nickName': 'Private Garage', 'sysSn': 'PRIVATE-CHARGER'}]})
        payload = {'errorContent': 'Private Garage at Private Street 42: check PRIVATE-CHARGER',
                   'deviceName': 'Private Garage', 'sysSn': 'PRIVATE-CHARGER', 'installerId': 987654,
                   'installAddress': {'detailAddress': 'Private Street 42', 'city': 'Private City'},
                   'errorCode': 'NEW-MANUFACTURER-CODE', 'errorLevel': 'FAULT',
                   'futureMetric': {'newValue': [1, None, {'parsedValue': 0}]}}
        api, _ = make_api([(200, payload)])
        api.history = history
        api._token, api._expires_at = 'test', float('inf')
        result = await api._async_get('/internal/v1/sites/PRIVATE-SITE/fault',
            params={'sysSn': 'PRIVATE-CHARGER', 'errorCode': 'NEW-MANUFACTURER-CODE'},
            step='diagnostic fault detail', supplemental=True)
        self.assertEqual(result, payload)  # Filtering never alters the application data.
        summary = {'portal_observations': {'revision': 1, 'sample': payload}}
        with await history.async_export(summary, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            for private in (b'Private Garage', b'Private Street', b'Private City', b'PRIVATE-CHARGER',
                            b'PRIVATE-SITE', b'987654'):
                self.assertNotIn(private, raw)
            observations = json.loads(archive.read('portal-beobachtungen.json'))
            self.assertEqual(observations['sample']['errorCode'], 'NEW-MANUFACTURER-CODE')
            self.assertEqual(observations['sample']['futureMetric'], payload['futureMetric'])
            self.assertEqual(json.loads(archive.read('diagnose.json'))['portal_observations'],
                             {'file': 'portal-beobachtungen.json', 'revision': 1})

    async def test_retained_fault_history_and_later_details_use_the_same_archive_sanitizer(self):
        history = self.history()
        fault = {'sysSn': 'PRIVATE-INVERTER', 'deviceName': 'Private Device',
                 'installAddress': 'Private Street 42', 'installerId': 987654,
                 'errorCode': '200018', 'errorTitle': 'Comm failure',
                 'errorContent': 'Private Device at Private Street 42', 'futureFaultMetric': [0, None]}
        summary = {'portal_observations': {'revision': 3, 'optional_reads': {'sites': [{
            'faults': [], 'fault_history': [{'fault': fault, 'detail': {'response': fault}}]}]}}}
        with await history.async_export(summary, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            for private in (b'PRIVATE-INVERTER', b'Private Device', b'Private Street', b'987654'):
                self.assertNotIn(private, raw)
            observations = json.loads(archive.read('portal-beobachtungen.json'))
            event = observations['optional_reads']['sites'][0]['fault_history'][0]
            self.assertEqual(event['fault']['errorCode'], '200018')
            self.assertEqual(event['detail']['response']['futureFaultMetric'], [0, None])

    async def test_portal_name_and_research_observations_remain_private_in_the_archive(self):
        history = self.history()
        payload = {'portal_name': 'Private Carport', 'message': 'Private Carport: offline',
                   'pending_test_observations': {'PRIVATE-CHARGER': {'observation': {
                       'energy_candidates': [{'field': 'chargingAmount', 'state': 'received', 'value': 0}],
                       'pending_tests': {'portal_rename': 'write_readback_not_verified_no_write_exposed'}}}}}
        history.add_identifier('PRIVATE-CHARGER')
        with await history.async_export({'portal_observations': payload}, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            self.assertNotIn(b'Private Carport', raw)
            self.assertNotIn(b'PRIVATE-CHARGER', raw)
            self.assertIn(b'write_readback_not_verified_no_write_exposed', raw)

    async def test_legacy_rows_are_scrubbed_and_model_names_remain_usable(self):
        history = self.history()
        payload = {'nickName': 'Private Garage', 'errorContent': 'Private Garage: offline',
                   'devices': [{'nickName': 'SMILE-G3-EVCT11/S', 'model': 'SMILE-G3-EVCT11/S'}],
                   'g1T': {'enableObcSet': True}, 'novelFlag': False}
        history._write([(self.now, 'api', {'response': payload})], self.now - 86400)
        with await history.async_export({}, {}) as output, ZipFile(output) as archive:
            raw = archive.read('api-antworten.jsonl')
            self.assertNotIn(b'Private Garage', raw)
            body = json.loads(raw.splitlines()[0])['response']
            self.assertEqual(body['devices'][0]['model'], 'SMILE-G3-EVCT11/S')
            self.assertEqual(body['g1T']['enableObcSet'], True)
            self.assertFalse(body['novelFlag'])
