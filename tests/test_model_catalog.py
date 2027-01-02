"""Explicit APK-backed catalog reads cannot grant control or install devices."""
import asyncio
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from zipfile import ZipFile

from bridge_pure_modules import load_pure_module
import test_api_history as history_tests
from test_authentication_recovery import make_api, PortalConnectionError

O = load_pure_module('portal_observations')
ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'alphaess_portal_bridge'


class ModelCatalogTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 0
        self.bindings = {'BOX-A': 'INV-A'}
        self.api = SimpleNamespace(history=SimpleNamespace(enabled=True, record=Mock()),
            _authentication_error=None, _async_get=AsyncMock(return_value=[
                {'id': 'CONFIG-A', 'model': 'MODEL-X', 'version': 'variant', 'future': [0, None]}]),
            _async_authenticated_post=AsyncMock(), _async_authenticated_put=AsyncMock())
        self.notify = Mock()
        self.observer = O['PortalObservations'](self.api, lambda: self.bindings,
                                               clock=lambda: self.now, on_change=self.notify)

    async def test_exact_single_get_can_run_between_regular_samples_but_is_never_a_periodic_probe(self):
        self.observer._next_sample = 300
        result = await self.observer.async_check_models('BOX-A', 'INV-A')
        self.assertEqual(result, 'received')
        self.api._async_get.assert_awaited_once_with('/support-hub/charging/pile/match',
            params={'sysSn': 'INV-A', 'chargingPileSn': 'BOX-A'},
            step='diagnostic wallbox model catalog', supplemental=True)
        row = self.observer.snapshot()['model_catalog_checks']['BOX-A']
        self.assertEqual(row['response'][0]['future'], [0, None])
        self.assertIn('not_control_permission', row['validation']['interpretation'])
        self.api._async_authenticated_post.assert_not_awaited()
        self.api._async_authenticated_put.assert_not_awaited()
        self.assertEqual(self.notify.call_count, 1)
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'hourly_limit')
        self.assertEqual(self.api._async_get.await_count, 1)
        self.now = 3600
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'received')

    async def test_empty_list_is_received_catalog_not_hardware_incompatibility(self):
        self.api._async_get.return_value = []
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'received')
        row = self.observer.snapshot()['model_catalog_checks']['BOX-A']
        self.assertEqual(row['validation']['candidate_count'], 0)
        self.assertNotIn('compatible', row)

    async def test_unknown_schema_remains_raw_without_fallback_or_retry(self):
        self.api._async_get.return_value = {'futureEnvelope': [{'model': 'MODEL-X'}]}
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'unexpected_schema')
        row = self.observer.snapshot()['model_catalog_checks']['BOX-A']
        self.assertEqual(row['response'], self.api._async_get.return_value)
        self.assertIsNone(row['validation']['candidate_count'])
        self.assertEqual(self.api._async_get.await_count, 1)

    async def test_mapping_invalid_paths_recording_and_authentication_are_checked_before_get(self):
        for sn, inverter in (('BOX-A', 'OTHER'), ('UNKNOWN', 'INV-A'), ('../invalid', 'INV-A')):
            self.assertEqual(await self.observer.async_check_models(sn, inverter), 'invalid_binding')
        self.api.history.enabled = False
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'paused')
        self.api.history.enabled = True
        self.api._authentication_error = 'paused'
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'paused')
        self.api._async_get.assert_not_awaited()

    async def test_optional_poll_and_another_manual_probe_cannot_overlap(self):
        entered = asyncio.Event()
        async def blocked(*args, **kwargs):
            entered.set()
            await asyncio.Event().wait()
        self.api._async_get.side_effect = blocked
        task = asyncio.create_task(self.observer.async_check_models('BOX-A', 'INV-A'))
        await entered.wait()
        await self.observer.async_sample()
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'wait_for_diagnostic_pause')
        self.assertEqual(self.api._async_get.await_count, 1)
        self.observer.stop()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIsNone(self.observer._model_probe)
        self.assertEqual(self.observer.snapshot()['model_catalog_checks']['BOX-A']['result'], 'interrupted')

    async def test_reassignment_during_get_cannot_confirm_the_previous_pair(self):
        async def changed(*args, **kwargs):
            self.bindings['BOX-A'] = 'INV-B'
            return []
        self.api._async_get.side_effect = changed
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'binding_changed')
        self.assertNotIn('response', self.observer.snapshot()['model_catalog_checks']['BOX-A'])

    async def test_failure_does_not_retry_or_mark_a_model_unsupported_and_429_pauses_all_optional_reads(self):
        self.api._async_get.side_effect = PortalConnectionError(429)
        self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'request_failed')
        self.bindings['BOX-B'] = 'INV-B'
        self.now = 899
        self.assertEqual(await self.observer.async_check_models('BOX-B', 'INV-B'), 'wait_for_diagnostic_pause')
        await self.observer.async_sample()
        self.assertEqual(self.api._async_get.await_count, 1)
        self.assertIsNone(self.api._authentication_error)
        self.now = 900
        self.api._async_get.side_effect = None
        self.assertEqual(await self.observer.async_check_models('BOX-B', 'INV-B'), 'received')

    async def test_probe_timeout_is_bounded_and_records_no_private_error_text(self):
        async def blocked(*args, **kwargs): await asyncio.Event().wait()
        self.api._async_get.side_effect = blocked
        original_timeout = asyncio.timeout
        with patch.object(asyncio, 'timeout', side_effect=lambda seconds: original_timeout(0.001)) as timeout:
            self.assertEqual(await self.observer.async_check_models('BOX-A', 'INV-A'), 'request_failed')
        timeout.assert_called_once_with(10)
        self.assertIsNone(self.observer._model_probe)
        self.assertEqual(self.api._async_get.await_count, 1)

    async def test_button_invokes_only_the_explicit_probe_and_never_grants_a_control(self):
        tree = ast.parse((ROOT / 'button.py').read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlphaESSModelCatalogButton')
        class Base:
            def __init__(self, co, entry, key): self.coordinator, self.key, self.hass = co, key, object()
        notify = Mock()
        ns = {'AlphaESSWallboxEntity': Base, 'ButtonEntity': type('ButtonEntity', (), {}),
              'EntityCategory': SimpleNamespace(DIAGNOSTIC='diagnostic'), 'HomeAssistantError': ValueError,
              'persistent_notification': SimpleNamespace(async_create=notify), 'DOMAIN': 'bridge'}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(ROOT / 'button.py'), 'exec'), ns)
        co = SimpleNamespace(portal_observer=self.observer,
                             api=SimpleNamespace(_wallbox_serial='BOX-A', _system_serial='INV-A'))
        button = ns[cls.name](co, None)
        await button.async_press()
        self.assertTrue(notify.called)
        with self.assertRaises(ValueError):
            await button.async_press()
        self.assertEqual(self.api._async_get.await_count, 1)


class ModelCatalogPrivacyTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = history_tests.ApiHistoryTests.asyncSetUp
    history = history_tests.ApiHistoryTests.history

    async def test_query_identifiers_response_ids_and_private_values_are_scrubbed_in_the_zip(self):
        payload = [{'id': 'PRIVATE-CONFIG', 'model': 'MODEL-X', 'version': 'variant',
                    'future': [None, 0], 'note': 'PRIVATE-CHARGER / PRIVATE-INVERTER'}]
        api, _ = make_api([(200, payload)])
        api.history = self.history()
        api.history.add_identifier('PRIVATE-CHARGER')
        api.history.add_identifier('PRIVATE-INVERTER')
        api._token, api._expires_at = 'test', float('inf')
        await api._async_get('/support-hub/charging/pile/match',
            params={'sysSn': 'PRIVATE-INVERTER', 'chargingPileSn': 'PRIVATE-CHARGER'},
            step='diagnostic wallbox model catalog', supplemental=True)
        with await api.history.async_export({}, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            for value in (b'PRIVATE-CHARGER', b'PRIVATE-INVERTER', b'PRIVATE-CONFIG'):
                self.assertNotIn(value, raw)
            [event] = map(json.loads, archive.read('api-verlauf.jsonl').splitlines())
            self.assertEqual(event['endpoint'], '/support-hub/charging/pile/match')
            self.assertTrue(event['wallbox_serial'].startswith('id-'))
            [response] = map(json.loads, archive.read('api-antworten.jsonl').splitlines())
            self.assertEqual(response['response'][0]['future'], [None, 0])
