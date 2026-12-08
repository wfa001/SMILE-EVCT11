"""Exercise real API/coordinator/flow methods with no network or HA install."""
from __future__ import annotations

import ast
import asyncio
import copy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import time
import runpy
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "alphaess_portal_bridge"


def extract(filename, class_name, methods, namespace, *, include=()):
    """Use production bodies (as the repository's other standalone tests do)."""
    source = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
    classes = {node.name: node for node in source.body if isinstance(node, ast.ClassDef)}
    cls = classes[class_name]
    cls.bases = []
    cls.keywords = []
    cls.body = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods]
    assert {node.name for node in cls.body} == set(methods)
    module = ast.fix_missing_locations(ast.Module(body=[*(classes[name] for name in include), cls], type_ignores=[]))
    exec(compile(module, str(ROOT / filename), "exec"), namespace)
    return namespace[class_name]


class Response:
    def __init__(self, status, data):
        self.status, self.data = status, data

    async def __aenter__(self):
        # Yield so multiple calls genuinely wait for the shared token lock.
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *args):
        pass

    async def json(self, **kwargs):
        return self.data


class Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.logins = []
        self.gets = []

    def post(self, url, **kwargs):
        self.logins.append((url, kwargs["json"]))
        return Response(*self.responses.pop(0))

    def get(self, url, **kwargs):
        self.gets.append(url)
        if url.endswith("/region"):
            return Response(200, {"endPoint": "https://example.invalid/api"})
        return Response(*self.responses.pop(0))


API_NS = {
    "ChargeCommandFeedback": runpy.run_path(str(ROOT / "command_feedback.py"))["ChargeCommandFeedback"],
    'SettingsWriteFeedback': runpy.run_path(str(ROOT / 'write_feedback.py'))['SettingsWriteFeedback'],
    "asyncio": asyncio, "copy": copy, "time": time, "API_URL": "https://example.invalid/api",
    "PORTAL_HEADERS": {}, "CONF_USERNAME": "username", "CONF_PASSWORD": "password",
    "CONF_SYSTEM_SERIAL": "system_serial", "CONF_WALLBOX_SERIAL": "wallbox_serial",
    "CONF_AUTHENTICATION_PAUSED": "authentication_paused",
    "async_get_clientsession": lambda hass: hass.session,
    "aiohttp": SimpleNamespace(ClientTimeout=lambda **kwargs: None, ClientError=ConnectionError),
    "control_reason": runpy.run_path(str(ROOT / "control_feedback.py"))["control_reason"],
}
API = extract("api.py", "AlphaESSPortalApi", {
    "__init__", "_async_token", "_async_create_token", "_reject_authentication",
    "_async_post", "_async_select_region", "_async_get", "_async_authenticated_post",
    "_history_response_body", "async_control_wallbox", "_async_execute_wallbox_control", "async_get_live_status",
}, API_NS, include=("AuthenticationError", "PortalConnectionError", "WallboxCommandUnconfirmed"))
AuthenticationError = API_NS["AuthenticationError"]
PortalConnectionError = API_NS["PortalConnectionError"]
WallboxCommandUnconfirmed = API_NS["WallboxCommandUnconfirmed"]
ControlButton = extract("button.py", "AlphaESSWallboxControlButton", {"async_press"}, {
    "AuthenticationError": AuthenticationError,
    "PortalConnectionError": PortalConnectionError,
    "WallboxCommandUnconfirmed": WallboxCommandUnconfirmed,
    "HomeAssistantError": RuntimeError,
})


def make_api(responses):
    session = Session(responses)
    api = API(SimpleNamespace(session=session), {
        "username": "example", "password": "new-password", "system_serial": "TEST",
    })
    api._encrypt_password = lambda: "encrypted-test-value"
    return api, session


class APITests(unittest.IsolatedAsyncioTestCase):
    async def test_command_errors_report_stage_and_keep_live_guards(self):
        for case, expected, posts in (
            ("manual", "Manuell", 0),
            ("vehicle", "Fahrzeug anschließen", 0),
            ("auth", "Sitzung", 0),
            ("preflight", "wurde nicht gesendet", 0),
            ("rejected", "HTTP 409", 1),
            ("gateway", "nicht bestätigt", 1),
            ("timeout", "nicht bestätigt", 1),
        ):
            with self.subTest(case=case):
                api, session = make_api([(409 if case == "rejected" else 503, {})])
                api._wallbox_serial = "wallbox"
                api._find_wallbox_data = Mock(return_value={})
                api._settings_from_wallbox = Mock(return_value=(
                    "g2T", {"chargeStrategy": 1 if case == "manual" else 0},
                ))
                api._async_get = AsyncMock(side_effect=[
                    {}, {"status": "NotInsertedGun" if case == "vehicle" else "PendingStart"},
                ])
                api._async_token = AsyncMock()
                if case == "auth":
                    api._async_get.side_effect = AuthenticationError("login", status=401)
                elif case == "preflight":
                    api._async_token.side_effect = PortalConnectionError()
                elif case == "timeout":
                    session.post = Mock(side_effect=TimeoutError)
                button = ControlButton()
                button._control = "START"
                refresh = AsyncMock()
                button.coordinator = SimpleNamespace(api=api, async_request_refresh=refresh)
                with self.assertRaisesRegex(RuntimeError, expected):
                    await button.async_press()
                sent = session.post.call_count if case == "timeout" else len(session.logins)
                self.assertEqual(sent, posts)
                refresh.assert_not_awaited()

    async def test_only_distinct_successful_live_replies_confirm_missing_status(self):
        api, _ = make_api([])
        api._async_get = AsyncMock(side_effect=[
            {}, {"chargingAmount": 2.11}, {"status": "Charging"}, {},
            PortalConnectionError(503), {},
        ])
        clock = Mock()
        with patch.dict(API_NS, {"time": SimpleNamespace(monotonic=clock)}):
            for at, expected in ((100, 1), (101, 1), (105, 2), (110, 0), (115, 1)):
                clock.return_value = at
                await api.async_get_live_status("wallbox")
                self.assertEqual(api.missing_live_status_replies, expected)
            clock.return_value = 120
            with self.assertRaises(PortalConnectionError):
                await api.async_get_live_status("wallbox")
            self.assertEqual(api.missing_live_status_replies, 0)
            clock.return_value = 125
            await api.async_get_live_status("wallbox")
            self.assertEqual(api.missing_live_status_replies, 1)
        self.assertEqual(api._async_get.await_count, 6)

    async def test_optional_site_request_denial_preserves_session_and_omits_private_path(self):
        api, session = make_api([(403, {"private": "test"})])
        api._async_token = AsyncMock()
        api._token = "existing-token"
        api.history = Mock(enabled=True)
        with self.assertRaises(PortalConnectionError):
            await api._async_get(
                "/internal/v1/sites/private-id/devices",
                step="energy site devices", supplemental=True,
            )
        self.assertEqual(len(session.gets), 1)
        self.assertEqual(api._token, "existing-token")
        self.assertIsNone(api._authentication_error)
        record = api.history.record.call_args.kwargs
        self.assertEqual(record["http_status"], 403)
        self.assertNotIn("endpoint", record)
        self.assertNotIn("response", record)

    async def test_saved_pause_prevents_login_after_restart(self):
        session = Session([])
        api = API(SimpleNamespace(session=session), {
            "username": "example", "password": "old-password", "system_serial": "TEST",
            "authentication_paused": True,
        })
        with self.assertRaises(AuthenticationError):
            await api._async_token()
        self.assertEqual(session.logins, [])
        self.assertEqual(session.gets, [])

    async def test_rejected_login_stops_concurrent_and_later_attempts(self):
        for status in (400, 401, 403, 409, 429):
            with self.subTest(status=status):
                api, session = make_api([(status, {})])
                results = await asyncio.gather(*(api._async_token() for _ in range(5)), return_exceptions=True)
                self.assertTrue(all(isinstance(result, AuthenticationError) for result in results))
                self.assertTrue(all(result.status == status for result in results))
                with self.assertRaises(AuthenticationError):
                    await api._async_token()
                self.assertEqual(len(session.logins), 1)
                self.assertEqual(len(session.gets), 1)

    async def test_concurrent_success_uses_one_session(self):
        api, session = make_api([(201, {"token": "test-token"})])
        results = await asyncio.gather(*(api._async_token() for _ in range(5)))
        self.assertEqual(results, ["Bearer test-token"] * 5)
        self.assertEqual(len(session.logins), 1)

    async def test_rejected_refresh_does_not_fall_back_to_password(self):
        api, session = make_api([(409, {})])
        api._refresh_token = "expired-test-token"
        for _ in range(2):
            with self.assertRaises(AuthenticationError):
                await api._async_token()
        self.assertEqual(len(session.logins), 1)
        self.assertTrue(session.logins[0][0].endswith("/refresh"))
        self.assertEqual(session.gets, [])

    async def test_missing_token_is_also_paused(self):
        api, session = make_api([(200, {"data": {}})])
        for _ in range(2):
            with self.assertRaises(AuthenticationError):
                await api._async_token()
        self.assertEqual(len(session.logins), 1)

    async def test_server_failure_remains_retryable(self):
        api, session = make_api([(503, {}), (201, {"token": "test-token"})])
        with self.assertRaises(PortalConnectionError):
            await api._async_token()
        self.assertEqual(await api._async_token(), "Bearer test-token")
        self.assertEqual(len(session.logins), 2)

    async def test_live_409_is_not_a_login_failure(self):
        api, session = make_api([(409, {})])
        api._token, api._expires_at = "Bearer test-token", time.monotonic() + 300
        with self.assertRaises(PortalConnectionError):
            await api._async_get("/real-status", step="wallbox status")
        self.assertEqual(await api._async_token(), "Bearer test-token")
        self.assertEqual(session.logins, [])

    async def test_session_revocation_stops_subsequent_network_requests(self):
        api, session = make_api([(401, {})])
        api._token, api._expires_at = "Bearer test-token", time.monotonic() + 300
        for _ in range(2):
            with self.assertRaises(AuthenticationError):
                await api._async_get("/system", step="system check")
        self.assertEqual(len(session.gets), 1)
        self.assertEqual(session.logins, [])


class ConfigEntryAuthFailed(Exception):
    pass


COORD_NS = {
    "CONF_AUTHENTICATION_PAUSED": "authentication_paused",
    "AuthenticationError": AuthenticationError, "PortalConnectionError": PortalConnectionError,
    "ConfigEntryAuthFailed": ConfigEntryAuthFailed, "UpdateFailed": RuntimeError,
    "time": time, "datetime": datetime, "timezone": timezone,
    "_G2T_LIVE_INTERVAL_SECONDS": 5, "_LOGGER": Mock(),
}
Coordinator = extract("coordinator.py", "AlphaESSWallboxCoordinator", {
    "_async_update_data", "_async_live_refresh", "_authentication_failed",
    "stop_live_polling", "stop_followup_refresh", "_set_live_mode",
}, COORD_NS)


def make_coordinator(api):
    obj = Coordinator()
    obj.api = api
    obj.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=Mock()))
    obj.data = {"wallbox_serial": "TEST"}
    obj._stopped = False
    obj._live_revision = 0
    obj._full_failure_count = obj._full_consecutive_errors = obj._live_failure_count = 0
    obj._cancel_followup_refresh, obj._live_refresh_cancel = Mock(), Mock()
    obj.config_entry = SimpleNamespace(async_start_reauth=Mock(), data={"password": "old-password"})
    obj.async_set_update_error = Mock()
    obj._schedule_live_refresh = Mock()
    return obj


class CoordinatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_refresh_raises_auth_failed_instead_of_retryable_failure(self):
        api = SimpleNamespace(async_get_wallbox_data=AsyncMock(side_effect=AuthenticationError(status=409)), set_settings_written_callback=Mock())
        coordinator = make_coordinator(api)
        followup, live = coordinator._cancel_followup_refresh, coordinator._live_refresh_cancel
        with self.assertRaises(ConfigEntryAuthFailed):
            await coordinator._async_update_data()
        followup.assert_called_once()
        live.assert_called_once()
        self.assertTrue(coordinator._stopped)
        coordinator.hass.config_entries.async_update_entry.assert_called_once_with(
            coordinator.config_entry, data={"password": "old-password", "authentication_paused": True},
        )

    async def test_live_failure_stops_timers_and_starts_reauth(self):
        api = SimpleNamespace(async_get_live_status=AsyncMock(side_effect=AuthenticationError(status=409)), set_settings_written_callback=Mock())
        coordinator = make_coordinator(api)
        followup = coordinator._cancel_followup_refresh
        await coordinator._async_live_refresh(None)
        followup.assert_called_once()
        self.assertTrue(coordinator._stopped)
        coordinator._schedule_live_refresh.assert_not_called()
        coordinator.config_entry.async_start_reauth.assert_called_once_with(coordinator.hass)
        self.assertIsInstance(coordinator.async_set_update_error.call_args.args[0], ConfigEntryAuthFailed)


DISCOVERY = runpy.run_path(str(ROOT / 'discovery.py'))
FLOW_NS = {
    "CONF_AUTHENTICATION_PAUSED": "authentication_paused",
    "AuthenticationError": AuthenticationError, "PortalConnectionError": PortalConnectionError,
    "CONF_USERNAME": "username", "CONF_PASSWORD": "password",
    "CONF_SYSTEM_SERIAL": "system_serial", "CONF_WALLBOX_SERIAL": "wallbox_serial",
    "vol": SimpleNamespace(Schema=lambda data: data, Required=lambda key, **kwargs: key,
                           Optional=lambda key, **kwargs: key, In=lambda options: options),
    "BooleanSelector": lambda: bool,
    **{key: DISCOVERY[key] for key in ('merge_bindings', 'resolve_assignments', 'exclude_owned', 'serial')},
}
Flow = extract("config_flow.py", "AlphaESSPortalBridgeConfigFlow", {
    "async_step_user", "async_step_reconfigure", "async_step_reauth", "async_step_reauth_confirm",
    "_credentials", "_assign_or_finish", "async_step_assignment", "async_step_manual",
    "async_step_legacy_wallbox", "_finish",
}, FLOW_NS)


class FlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(data={"username": "example", "password": "old-password", "system_serial": "TEST", "wallbox_serial": "WALLBOX", "authentication_paused": True}, entry_id="same-entry")
        self.flow = Flow()
        self.manager = SimpleNamespace(async_update_entry=Mock(), async_reload=AsyncMock())
        self.flow.hass = SimpleNamespace(config_entries=self.manager)
        self.flow._get_reauth_entry = self.flow._get_reconfigure_entry = lambda: self.entry
        self.flow._async_current_entries = lambda: [self.entry]
        self.flow.async_show_form = lambda **kwargs: kwargs
        self.flow.async_abort = lambda **kwargs: kwargs
        self.api = SimpleNamespace(_async_get=AsyncMock(), _find_wallbox_data=Mock())
        self.factory = Mock(return_value=self.api)
        FLOW_NS["AlphaESSPortalApi"] = self.factory
        self.inventory = {'found': {'WALLBOX': {'system_serial': 'REPLACEMENT', 'model': 'G2T'}},
                          'ambiguous': {}, 'models': {}}
        self.discover = AsyncMock(return_value=self.inventory)
        FLOW_NS['discover'] = self.discover

    async def test_opening_reauth_does_not_attempt_login(self):
        result = await self.flow.async_step_reauth(self.entry.data)
        self.assertEqual(result["step_id"], "reauth_confirm")
        self.factory.assert_not_called()
        self.assertNotIn("old-password", repr(result))

    async def test_success_updates_credentials_and_inverter_on_same_identity(self):
        result = await self.flow.async_step_reauth_confirm({"username": "example", "password": "new-password"})
        self.assertEqual(result["reason"], "reauth_successful")
        self.discover.assert_awaited_once_with(self.api)
        self.api._async_get.assert_not_awaited()  # never validate the obsolete inverter
        updated = self.manager.async_update_entry.call_args.kwargs['data']
        self.assertEqual(updated['wallboxes']['WALLBOX']['system_serial'], 'REPLACEMENT')
        self.assertEqual(updated['wallboxes']['WALLBOX']['identity'], 'TEST')
        self.assertEqual(updated['password'], 'new-password')
        self.assertFalse(updated['authentication_paused'])
        self.manager.async_reload.assert_awaited_once_with('same-entry')
        self.assertIs(self.manager.async_update_entry.call_args.args[0], self.entry)

    async def test_rejected_submission_stays_on_form_without_saving_or_retrying(self):
        for status in (401, 409, 429):
            with self.subTest(status=status):
                self.discover.reset_mock()
                self.discover.side_effect = AuthenticationError(status=status)
                result = await self.flow.async_step_reauth_confirm({"username": "example", "password": "wrong-password"})
                self.assertEqual(result["errors"]["base"], "invalid_auth" if status == 401 else "login_paused")
                self.discover.assert_awaited_once()
                self.manager.async_update_entry.assert_not_called()
                self.assertEqual(self.entry.data["password"], "old-password")
                self.assertTrue(self.entry.data["authentication_paused"])

    async def test_network_failure_does_not_save_credentials(self):
        self.discover.side_effect = PortalConnectionError()
        result = await self.flow.async_step_reauth_confirm({"username": "example", "password": "new-password"})
        self.assertEqual(result["errors"]["base"], "cannot_connect")
        self.manager.async_update_entry.assert_not_called()

    async def test_normal_setup_only_credentials_and_optional_manual(self):
        result = await self.flow.async_step_user()
        self.assertEqual(set(result['data_schema']), {'username', 'password', 'manual_setup'})
        self.factory.assert_not_called()

    async def test_reconfigure_discovers_instead_of_checking_old_serial(self):
        result = await self.flow.async_step_reconfigure({'username': 'example', 'password': 'current'})
        self.assertEqual(result['reason'], 'reconfigure_successful')
        self.discover.assert_awaited_once()
        self.api._async_get.assert_not_awaited()

    async def test_ambiguity_requires_choice_and_preserves_identity(self):
        self.discover.return_value = {'found': {}, 'ambiguous': {'WALLBOX': ['INV-A', 'INV-B']}, 'models': {}}
        result = await self.flow.async_step_reconfigure({'username': 'example', 'password': 'current'})
        self.assertEqual(result['step_id'], 'assignment')
        self.manager.async_update_entry.assert_not_called()
        result = await self.flow.async_step_assignment({'system_serial': 'INV-B'})
        self.assertEqual(result['reason'], 'reconfigure_successful')
        data = self.manager.async_update_entry.call_args.kwargs['data']
        self.assertEqual(data['wallboxes']['WALLBOX']['system_serial'], 'INV-B')
        self.assertEqual(data['wallboxes']['WALLBOX']['identity'], 'TEST')

    async def test_optional_manual_cannot_save_wrong_box(self):
        result = await self.flow.async_step_reconfigure({'username': 'example', 'password': 'current', 'manual_setup': True})
        self.assertEqual(result['step_id'], 'manual')
        self.discover.assert_not_awaited()
        self.api._find_wallbox_data.return_value = {}
        result = await self.flow.async_step_manual({'system_serial': 'INV-A', 'wallbox_serial': 'WALLBOX'})
        self.assertEqual(result['errors'], {'base': 'discovery_failed'})
        self.manager.async_update_entry.assert_not_called()

    async def test_legacy_without_box_requires_choice_if_several_after_swap(self):
        self.entry.data.pop('wallbox_serial')
        self.discover.return_value = {'found': {sn: {'system_serial': 'NEW'} for sn in ('BOX-A', 'BOX-B')}, 'ambiguous': {}, 'models': {}}
        result = await self.flow.async_step_reconfigure({'username': 'example', 'password': 'current'})
        self.assertEqual(result['step_id'], 'legacy_wallbox')
        self.manager.async_update_entry.assert_not_called()
        await self.flow.async_step_legacy_wallbox({'wallbox_serial': 'BOX-B'})
        data = self.manager.async_update_entry.call_args.kwargs['data']['wallboxes']
        self.assertEqual(data['BOX-B']['identity'], 'TEST')
        self.assertEqual(data['BOX-A']['identity'], 'BOX-A')


if __name__ == "__main__":
    unittest.main()
