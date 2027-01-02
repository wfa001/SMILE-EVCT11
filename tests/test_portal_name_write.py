"""Exercise the explicit basic-info write, verification, privacy and HA state."""
import ast
import asyncio
from functools import wraps
from pathlib import Path
import re
from types import SimpleNamespace
import time
from typing import Any
import unittest
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/alphaess_portal_bridge'
tree = ast.parse((ROOT / 'api.py').read_text())
api_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'AlphaESSPortalApi')
methods = {'async_rename_wallbox', '_record_portal_name_result', '_async_authenticated_put'}
selected = [n for n in tree.body if (isinstance(n, ast.ClassDef)
            and n.name in {'AuthenticationError', 'PortalConnectionError', 'PortalNameUnconfirmed'})
            or isinstance(n, ast.FunctionDef) and n.name == '_serialize_settings_write']
selected.append(ast.ClassDef(name='API', bases=[], keywords=[], decorator_list=[],
    body=[n for n in api_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in methods]))
ns = {'Any': Any, 'asyncio': asyncio, 'wraps': wraps, 're': re, 'time': time,
      'PORTAL_HEADERS': {'Tenant': 'alphaess'},
      'aiohttp': SimpleNamespace(ClientError=ConnectionError, ClientTimeout=lambda **kw: kw)}
exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])), str(ROOT/'api.py'), 'exec'), ns)


class Portal(ns['API']):
    def __init__(self):
        self._settings_write_lock = asyncio.Lock()
        self._wallbox_serial, self._system_serial = 'BOX_A', 'INV_A'
        self.history = SimpleNamespace(enabled=True, record=Mock(), add_private_context=Mock())
        self.details = {'sn': 'BOX_A', 'sysSn': 'INV_A', 'model': 'SMILE-G3-EVCT11/S', 'nickName': 'Garage'}
        self._async_get = AsyncMock(side_effect=lambda *a, **kw: dict(self.details))
        async def put(*args, **kwargs):
            self.details['nickName'] = args[1]['nickName']
            await asyncio.sleep(0)
        self._async_authenticated_put = AsyncMock(side_effect=put)


class RenameTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_wallbox_target_minimal_payload_and_fresh_readback_for_both_models(self):
        for model in ('SMILE-G3-EVCT11/S', 'SMILE-EVCT11'):
            api = Portal(); api.details['model'] = model
            self.assertEqual(await api.async_rename_wallbox('  Carport  '), 'Carport')
            api._async_authenticated_put.assert_awaited_once_with('/internal/v1/device/BOX_A/basic-info',
                {'nickName': 'Carport', 'platform': 'chargingPile'}, step='wallbox portal name')
            self.assertEqual(api._async_get.await_count, 2)
            self.assertEqual(api.portal_name_result, {'state': 'Im Portal bestätigt', 'accepted': True, 'verified': True})
            api.history.add_private_context.assert_called_once_with({'nickName': 'Carport'})
            self.assertNotIn('Carport', str(api.history.record.call_args_list))

    async def test_invalid_names_and_ambiguous_binding_never_write(self):
        for value in ('', ' ', 'x'*33, 'Name\n', '\ud800', '😀'*17, None):
            api = Portal()
            with self.assertRaises(ValueError):
                await api.async_rename_wallbox(value)
            api._async_get.assert_not_awaited(); api._async_authenticated_put.assert_not_awaited()
        for field, value in (('_binding_missing', True), ('_wallbox_serial', None), ('_wallbox_serial', '../INV')):
            api = Portal(); setattr(api, field, value)
            with self.assertRaises(ValueError): await api.async_rename_wallbox('Carport')
            api._async_authenticated_put.assert_not_awaited()

    async def test_wrong_device_or_inverter_is_not_renamed(self):
        for field, value in (('sn','BOX_B'), ('sysSn','INV_B'), ('model','SMILE-S6-HV')):
            api = Portal(); api.details[field] = value
            with self.assertRaises(ValueError): await api.async_rename_wallbox('Carport')
            api._async_authenticated_put.assert_not_awaited()

    async def test_unchanged_name_is_verified_without_a_write(self):
        api = Portal(); self.assertEqual(await api.async_rename_wallbox('Garage'), 'Garage')
        api._async_authenticated_put.assert_not_awaited()
        self.assertEqual(api.portal_name_result['state'], 'Bereits im Portal gesetzt')

    async def test_accepted_write_with_old_or_missing_readback_is_not_success(self):
        for after in ({}, {'sn':'BOX_A','model':'SMILE-G3-EVCT11/S','nickName':'Garage'},
                      {'sn':'BOX_B','model':'SMILE-G3-EVCT11/S','nickName':'Carport'}):
            api = Portal(); api._async_get.side_effect = [dict(api.details), after]
            with self.assertRaises(ns['PortalNameUnconfirmed']): await api.async_rename_wallbox('Carport')
            self.assertTrue(api.portal_name_result['accepted']); self.assertFalse(api.portal_name_result['verified'])
            self.assertEqual(api._async_authenticated_put.await_count, 1)

    async def test_failed_or_uncertain_write_is_never_retried(self):
        for status in (409, 500, None):
            api = Portal(); api._async_authenticated_put.side_effect = ns['PortalConnectionError'](status)
            with self.assertRaises(ns['PortalConnectionError']): await api.async_rename_wallbox('Carport')
            self.assertEqual(api._async_authenticated_put.await_count, 1)
            self.assertEqual(api._async_get.await_count, 1)
            self.assertFalse(api.portal_name_result['verified'])
            self.assertEqual(api.portal_name_result['accepted'], False if status == 409 else None)

    async def test_queued_renames_are_serialized_and_revision_closes_after_each(self):
        api = Portal()
        await asyncio.gather(api.async_rename_wallbox('First'), api.async_rename_wallbox('Second'))
        self.assertEqual(api.details['nickName'], 'Second')
        self.assertEqual(api._portal_name_write_revision, 4)


class Response:
    def __init__(self, status): self.status = status
    async def __aenter__(self): return self
    async def __aexit__(self, *args): pass


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_transport_timeout_is_recorded_once_and_not_retried(self):
        api = Portal(); api._api_url = 'https://portal.example'; api._token = 'SESSION'
        api._async_token = AsyncMock()
        api._session = SimpleNamespace(put=Mock(side_effect=TimeoutError()))
        with self.assertRaises(ns['PortalConnectionError']):
            await ns['API']._async_authenticated_put(api, '/target', {'nickName':'Carport'}, step='rename')
        self.assertEqual(api._session.put.call_count, 1)
        self.assertEqual(api.history.record.call_args.kwargs['error'], 'TimeoutError')

    async def test_put_uses_session_auth_and_preserves_http_rejection(self):
        for status in (200, 201, 204, 401, 403, 409, 500):
            api = Portal(); api._api_url = 'https://portal.example'; api._token = 'SESSION'
            api._async_token = AsyncMock(); api._history_response_body = AsyncMock(return_value={})
            api._session = SimpleNamespace(put=Mock(return_value=Response(status)))
            api._reject_authentication = Mock(return_value=ns['AuthenticationError'](status=status))
            method = ns['API']._async_authenticated_put
            if status < 300: await method(api, '/target', {'nickName':'Carport'}, step='rename')
            else:
                with self.assertRaises((ns['AuthenticationError'],ns['PortalConnectionError'])):
                    await method(api, '/target', {'nickName':'Carport'}, step='rename')
            self.assertEqual(api._session.put.call_count, 1)
            self.assertEqual(api._session.put.call_args.kwargs['headers']['Authorization'], 'SESSION')
            self.assertEqual(api._reject_authentication.call_count, int(status in (401,403)))


class Base:
    def __init__(self, co, entry, key): self.coordinator, self.key = co, key
    @property
    def available(self): return True
    @property
    def settings_generation(self): return 'g2T'


def text_class():
    t = ast.parse((ROOT/'text.py').read_text())
    n = {'AlphaESSWallboxEntity':Base,'TextEntity':type('TextEntity',(),{}),
         'TextMode':SimpleNamespace(TEXT='text'),'EntityCategory':SimpleNamespace(CONFIG='config'),
         'HomeAssistantError':RuntimeError, **{k:ns[k] for k in ('AuthenticationError','PortalConnectionError')}}
    exec(compile(ast.Module(body=[x for x in t.body if isinstance(x,ast.ClassDef)],type_ignores=[]), str(ROOT/'text.py'), 'exec'), n)
    return n['AlphaESSPortalNameText']


class TextTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_verified_name_updates_metadata_without_changing_identity(self):
        api = Portal()
        co = SimpleNamespace(api=api, portal_name='Garage', device_name='My HA name', async_update_listeners=Mock())
        entry = SimpleNamespace(data={'wallboxes':{'BOX_A':{'identity':'KEEP','portal_name':'Garage'}}})
        entity = text_class()(co,entry); update=Mock(); entity.hass=SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
        await entity.async_set_value('Carport')
        self.assertEqual(entity.native_value, 'Carport'); self.assertEqual(co.device_name,'My HA name')
        self.assertEqual(update.call_args.kwargs['data']['wallboxes']['BOX_A']['identity'],'KEEP')
        api._async_get.side_effect=[dict(api.details),dict(api.details)]
        with self.assertRaises(RuntimeError): await entity.async_set_value('Another')
        self.assertEqual(entity.native_value,'Carport'); self.assertEqual(update.call_count,1)

    async def test_unexpected_reported_names_cannot_break_ha_text_state_limits(self):
        co=SimpleNamespace(api=Portal(),portal_name=None)
        entity=text_class()(co,None)
        for value in (None,'','x'*33,'bad\nname','😀'*17):
            co.portal_name=value; self.assertIsNone(entity.native_value)
        co.portal_name='Garage'; self.assertEqual(entity.native_value,'Garage')
