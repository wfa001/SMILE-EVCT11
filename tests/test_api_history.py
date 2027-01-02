"""Verify retention, restart, privacy and export of the rolling API archive."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "alphaess_portal_bridge"
storage = runpy.run_path(str(ROOT / "api_history.py"))
History = storage["ApiHistory"]


class ApiHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / ".storage").mkdir()
        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=lambda *parts: str(self.root.joinpath(*parts))),
            async_add_executor_job=asyncio.to_thread,
        )
        self.clock = SimpleNamespace(time=lambda: self.now)
        clock_patch = patch.dict(History.record.__globals__, {"time": self.clock})
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.now = 1_800_000_000

    def history(self, enabled=True):
        return History(self.hass, "test-entry", enabled, ("PRIVATE-SERIAL",), "PRIVATE-PASSWORD")

    async def test_explicit_name_write_scrubs_request_and_echoed_error_text(self):
        history = self.history()
        history.add_private_context({'nickName': 'PRIVATE-PORTAL-NAME'})
        history.record('control', method='PUT', endpoint='/internal/v1/device/PRIVATE-SERIAL/basic-info',
            request={'nickName':'PRIVATE-PORTAL-NAME','platform':'chargingPile'},
            response={'message':'Name PRIVATE-PORTAL-NAME already exists'}, http_status=409)
        with await history.async_export({}, {}) as output, ZipFile(output) as archive:
            raw = b'\n'.join(archive.read(name) for name in archive.namelist())
            self.assertNotIn(b'PRIVATE-PORTAL-NAME', raw)
            self.assertNotIn(b'PRIVATE-SERIAL', raw)
            self.assertIn(b'chargingPile', raw)
            self.assertIn(b'PUT', raw)

    async def test_complete_operational_data_expires_and_survives_restart(self):
        recorded = self.history()
        recorded.record("api", response={"expired": True})
        await recorded.async_flush()
        self.now += 24 * 60 * 60
        with await recorded.async_export({}, {}) as output, ZipFile(output) as archive:
            self.assertIn(b'"expired":true', archive.read("api-antworten.jsonl"))
        self.now += 1
        items = list(range(45))
        payload = {
            "chargingAmount": 0, "lastChargingAmount": None, "items": items,
            "account": {"accessToken": "PRIVATE-TOKEN", "sn": "PRIVATE-SERIAL"},
            "echo": "PRIVATE-PASSWORD",
        }
        recorded.record("api", response=payload, http_status=200)
        self.now += 5
        recorded.record("api", response=payload, http_status=200)
        recorded.record("api", response={**payload, "chargingAmount": "0", "newField": [True, None]})
        recorded.record("api", response=None, http_status=200)
        recorded.record("api", error="timeout")
        recorded.record("bridge", input="missing", sensor_kwh=35.73)
        recorded.record("control", method="PATCH", http_status=204)
        # Mutating the application payload must not change the captured response.
        items.append(999)
        await recorded.async_close()

        with await self.history().async_export({}, {}) as output, ZipFile(output) as archive:
            self.assertEqual(set(archive.namelist()), {
                "api-verlauf.jsonl", "bridge-verlauf.jsonl", "steuerung.jsonl", "diagnose.json",
                "api-antworten.jsonl", "api-uebersicht.json",
            })
            raw = archive.read("api-antworten.jsonl")
            for private in (b"PRIVATE-TOKEN", b"PRIVATE-SERIAL", b"PRIVATE-PASSWORD", b"expired"):
                self.assertNotIn(private, raw)
            events = [json.loads(line) for line in archive.read("api-verlauf.jsonl").splitlines()]
            responses = dict((row["id"], row["response"]) for row in map(json.loads, raw.splitlines()))
            self.assertEqual(len(events), 5)
            self.assertEqual(len(responses), 3)
            self.assertNotEqual(events[0]["at"], events[1]["at"])
            self.assertEqual(events[0]["response_id"], events[1]["response_id"])
            self.assertNotEqual(events[0]["response_id"], events[2]["response_id"])
            self.assertEqual(events[0]["http_status"], 200)
            original = responses[events[0]["response_id"]]
            self.assertEqual(original["items"], list(range(45)))
            self.assertEqual(original["chargingAmount"], 0)
            self.assertIsNone(original["lastChargingAmount"])
            self.assertEqual(original["account"]["accessToken"], "[redacted]")
            changed = responses[events[2]["response_id"]]
            self.assertEqual(changed["chargingAmount"], "0")
            self.assertEqual(changed["newField"], [True, None])
            self.assertIsNone(responses[events[3]["response_id"]])
            self.assertNotIn("response_id", events[4])
            summary = json.loads(archive.read("diagnose.json"))
            self.assertEqual(summary["api_history"]["archive_format"], 2)
            self.assertEqual(summary["api_history"]["retention_hours"], 24)
            self.assertEqual(summary["api_history"]["unique_api_responses"], 3)
            self.assertEqual(summary["api_history"]["records"], {"api": 5, "bridge": 2, "control": 1})
            self.assertIsNotNone(summary["api_history"]["from"])
            self.assertIsNotNone(summary["api_history"]["to"])

    async def test_export_masks_sensitive_values_already_saved_in_the_history(self):
        recorded = self.history()
        legacy = {
            "basic": {
                "checkCode": "PRIVATE-CODE", "linkman": "PRIVATE-CONTACT",
                "userCity": "PRIVATE-CITY", "deviceCountryName": "PRIVATE-COUNTRY",
                "deviceStateName": "PRIVATE-STATE", "installerDescription": "PRIVATE-NAME",
                "installerCompany": "PRIVATE-COMPANY", "installerId": "PRIVATE-ID",
                "installerLicense": "PRIVATE-LICENSE", "installRecordId": "PRIVATE-INSTALL", "userAddress": "PRIVATE-ADDRESS",
            },
            "wifi": {"lanIP": "192.168.10.20", "wifi_pwd": "PRIVATE-WIFI"},
            "site_id": "PRIVATE-SITE",
            "power": 7250,
            "sysSn": "id-0123456789abcdef",
            "newPortalField": {"version": 3},
        }
        await asyncio.to_thread(recorded._write, [
            (self.now, "api", {"response": legacy}),
            (self.now, "control", {"request": {"configuration": legacy}}),
        ], self.now)
        recorded.record("api", method="GET", step="wallbox configuration", http_status=200,
                        response=legacy)
        progress = []
        with await recorded.async_export({}, {}, progress.append) as output, ZipFile(output) as archive:
            self.assertEqual(progress[0], 10)
            self.assertEqual(progress[-1], 99)
            self.assertEqual(progress, sorted(set(progress)))
            self.assertIn(95, progress)
            overview = json.loads(archive.read("api-uebersicht.json"))
            self.assertNotIn(b"PRIVATE-INSTALL", archive.read("api-uebersicht.json"))
            [row] = map(json.loads, archive.read("api-antworten.jsonl").splitlines())
            [control] = map(json.loads, archive.read("steuerung.jsonl").splitlines())
            sanitized = {
                "basic": {"checkCode": "[redacted]", "linkman": "[redacted]"},
                "wifi": {},
                "power": 7250,
                "sysSn": "id-0123456789abcdef",
                "newPortalField": {"version": 3},
            }
            self.assertEqual(row["response"], sanitized)
            self.assertEqual(overview["endpoints"][0]["last_response"]["response"], sanitized)
            self.assertEqual(control["request"]["configuration"], sanitized)

    async def test_overview_keeps_latest_response_and_previous_error(self):
        recorded = self.history()
        recorded.record("api", method="GET", step="wallbox status",
                        http_status=503, response={"message": "Unavailable"})
        recorded.record("control", method="POST", step="wallbox control",
                        http_status=401, stage="login", error="AuthenticationError")
        self.now += 1
        recorded.record("api", method="GET", step="wallbox status",
                        http_status=200, response={"power": 7300, "token": "PRIVATE-TOKEN"})
        recorded.record("api", method="GET", step="site daily energy", http_status=200)
        self.now += 1
        recorded.record("control", method="POST", step="wallbox control",
                        http_status=204, request={"control": "STOP"})
        recorded.record("control", method="POST", step="wallbox control", error="TimeoutError")
        with await recorded.async_export({}, {}) as output, ZipFile(output) as archive:
            raw = archive.read("api-uebersicht.json")
            endpoints = {entry["step"]: entry for entry in json.loads(raw)["endpoints"]}
            status = endpoints["wallbox status"]
            self.assertEqual(status["last_response"]["response"], {"power": 7300, "token": "[redacted]"})
            self.assertEqual(status["last_error"]["http_status"], 503)
            self.assertLess(status["last_error"]["at"], status["last_response"]["at"])
            post = endpoints["wallbox control"]
            self.assertEqual(post["last_response"]["http_status"], 204)
            self.assertEqual(post["last_error"]["error"], "TimeoutError")
            supplemental = endpoints["site daily energy"]
            self.assertNotIn("endpoint", supplemental["last_response"])
            self.assertNotIn("response", supplemental["last_response"])
            self.assertNotIn(b"PRIVATE-TOKEN", raw)
            self.assertNotIn(b'"request"', raw)

    async def test_disabled_archive_exports_only_the_cached_fallback(self):
        recorder = self.history(enabled=False)
        recorder.record("api", response={"not_recorded": True})
        snapshot = {"status": "Charging", "newField": list(range(45)), "checkCode": "PRIVATE-CODE"}
        with await recorder.async_export({}, snapshot) as output, ZipFile(output) as archive:
            self.assertEqual(archive.read("api-verlauf.jsonl"), b"")
            overview = json.loads(archive.read("api-uebersicht.json"))
            self.assertEqual(overview["endpoints"], [])
            self.assertFalse(overview["history_enabled"])
            self.assertEqual(archive.read("api-antworten.jsonl"), b"")
            self.assertEqual(
                json.loads(archive.read("api-momentaufnahme.json")),
                {**snapshot, "checkCode": "[redacted]"},
            )
        self.assertFalse(recorder.path.exists())


class ArchiveDownloadTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import ast
        from io import BytesIO

        class HttpError(Exception):
            def __init__(self, text=None):
                super().__init__(text)

        class Response:
            def __init__(self, headers):
                self.headers = headers
                self.data = b""

            async def prepare(self, request):
                pass

            async def write(self, chunk):
                self.data += chunk

            async def write_eof(self):
                pass

        async def summary(*args, **kwargs):
            return {}

        module = ast.parse((ROOT / "diagnostics_archive.py").read_text())
        nodes = [node for node in module.body if isinstance(node, ast.ClassDef)]
        export_time = datetime(2026, 11, 10, 7, 36, 25, tzinfo=timezone.utc)
        ns = {
            "HomeAssistantView": object,
            "KEY_HASS_USER": "user",
            "DOMAIN": "bridge",
            "DIAGNOSTICS_ARCHIVE_PATH": "/api/bridge/archive",
            "DIAGNOSTICS_DOWNLOAD_PATH": "/api/bridge/download",
            "web": SimpleNamespace(
                HTTPForbidden=HttpError, HTTPNotFound=HttpError, HTTPConflict=HttpError,
                HTTPServiceUnavailable=HttpError, StreamResponse=Response,
                json_response=lambda data, **kwargs: data,
            ),
            "time": SimpleNamespace(monotonic=lambda: self.now),
            "datetime": SimpleNamespace(now=export_time.astimezone),
            "ZoneInfo": ZoneInfo,
            "async_get_config_entry_diagnostics": summary,
        }
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<archive view>", "exec"), ns)

        async def export(*args, progress=None):
            if progress:
                progress(47)
                if self.progress_callback:
                    await self.progress_callback()
            return BytesIO(b"zip")

        self.progress_callback = None

        self.now = 100
        self.coordinator = SimpleNamespace(
            _advanced_diagnostics_until=200,
            data={},
            api=SimpleNamespace(
                history=SimpleNamespace(async_export=export),
                _find_wallbox_data=lambda *args: {},
            ),
        )
        hass = SimpleNamespace(
            data={"bridge": {"entry": self.coordinator}},
            config_entries=SimpleNamespace(async_get_entry=lambda entry_id: object()),
            config=SimpleNamespace(time_zone="Europe/Berlin", as_dict=lambda: {"version": "test"}),
            async_add_executor_job=asyncio.to_thread,
        )
        self.view = ns["DiagnosticsArchiveView"](hass)
        self.direct_view = ns["DiagnosticsDownloadView"](hass)
        self.HttpError = HttpError

    async def test_requires_admin_and_uses_the_grant_once(self):
        with self.assertRaises(self.HttpError):
            await self.view.get({"user": SimpleNamespace(is_admin=False)}, "entry")
        self.assertEqual(self.coordinator._advanced_diagnostics_until, 200)
        admin = {"user": SimpleNamespace(is_admin=True)}
        result = await self.view.get(admin, "entry")
        self.assertEqual(result.headers["Content-Type"], "application/zip")
        self.assertEqual(result.data, b"zip")
        with self.assertRaises(self.HttpError):
            await self.view.get(admin, "entry")
        self.coordinator._advanced_diagnostics_until = 200
        self.now = 201
        with self.assertRaises(self.HttpError):
            await self.view.get(admin, "entry")

    async def test_dashboard_download_needs_admin_but_no_grant_and_dates_the_zip(self):
        self.coordinator._advanced_diagnostics_until = 0
        with self.assertRaises(self.HttpError):
            await self.direct_view.get({"user": SimpleNamespace(is_admin=False)}, "entry")
        class Request(dict):
            headers = {}

        admin = Request(user=SimpleNamespace(is_admin=True))
        polling = Request(admin)
        polling.headers = {"X-AlphaESS-Diagnostics-Progress": "1"}
        unauthorized = Request(user=SimpleNamespace(is_admin=False))
        unauthorized.headers = polling.headers
        with self.assertRaises(self.HttpError):
            await self.direct_view.get(unauthorized, "entry")
        self.assertEqual(await self.direct_view.get(polling, "entry"), {"percent": 0})

        async def check_progress():
            self.assertEqual(await self.direct_view.get(polling, "entry"), {"percent": 47})
            with self.assertRaises(self.HttpError):
                await self.direct_view.get(admin, "entry")

        self.progress_callback = check_progress
        result = await self.direct_view.get(admin, "entry")
        self.assertEqual(await self.direct_view.get(polling, "entry"), {"percent": 0})
        self.assertEqual(
            result.headers["Content-Disposition"],
            'attachment; filename="alphaess-wallbox-diagnose_2026-11-10_08-36-25.zip"',
        )
        self.assertEqual(result.data, b"zip")
        self.assertEqual(self.coordinator._advanced_diagnostics_until, 0)
