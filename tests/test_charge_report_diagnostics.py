"""Report availability/cache timing with synthetic data; no live portal access."""
import asyncio
from datetime import datetime
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

from test_authentication_recovery import API_NS, extract
from test_diagnostics_privacy import load_helpers


class ReportRetrievalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.clock = 100.0
        self.day = datetime(2026, 12, 31, 23, 59, tzinfo=ZoneInfo("Europe/Berlin"))
        self.namespace = {
            **API_NS, "time": SimpleNamespace(monotonic=lambda: self.clock),
            "dt_util": SimpleNamespace(now=lambda: self.day),
        }
        cls = extract("api.py", "AlphaESSPortalApi", {
            "__init__", "async_get_charge_report_items",
        }, self.namespace, include=("AuthenticationError", "PortalConnectionError"))
        self.api = cls(SimpleNamespace(session=None), {
            "username": "example", "password": "synthetic", "system_serial": "TEST-SYSTEM",
        })
        self.api._async_get = AsyncMock(return_value={"list": []})
        self.helpers = load_helpers()
        self.helpers["time"] = self.namespace["time"]

    def diagnostics(self):
        return self.helpers["_report_retrieval_diagnostics"](self.api, self.day.date().isoformat())

    async def test_unqueried_and_received_empty_list_are_distinct(self):
        initial = self.diagnostics()
        self.assertEqual(initial["last_request_result"], "not_requested")
        self.assertIsNone(initial["last_success_age_seconds"])
        self.assertEqual(await self.api.async_get_charge_report_items("TEST-WALLBOX"), [])
        self.assertEqual(self.diagnostics()["last_request_result"], "received")
        self.assertEqual(self.diagnostics()["last_success_age_seconds"], 0)
        missing = self.helpers["_report_diagnostics"]([], self.day.date().isoformat())
        self.assertEqual(missing["today_report_state"], "no_report_for_day")
        self.assertFalse(missing["daily_report_value_available"])

    async def test_cache_hit_keeps_real_fetch_age_and_does_not_send_request(self):
        await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.clock += 45
        self.api.history = SimpleNamespace(record=Mock())
        await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.api._async_get.assert_awaited_once()
        diag = self.diagnostics()
        self.assertEqual(diag["cached_response_age_seconds"], 45)
        self.assertEqual(diag["last_attempt_age_seconds"], 45)
        self.assertEqual(diag["cache_reuse_remaining_seconds"], 255)

    async def test_failed_refresh_keeps_old_cache_and_error_visible(self):
        old = [{"beginDate": "2026-12-30 04:00:00", "chargingCapacity": 3.25}]
        self.api._async_get.return_value = {"list": old}
        await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.clock += 301
        self.api._async_get.side_effect = self.namespace["PortalConnectionError"](409)
        with self.assertRaises(self.namespace["PortalConnectionError"]):
            await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.assertEqual(self.api._report_items_cache, old)
        diag = self.diagnostics()
        self.assertEqual(diag["last_request_result"], "request_failed")
        self.assertEqual(diag["last_attempt_age_seconds"], 0)
        self.assertEqual(diag["last_success_age_seconds"], 301)
        self.assertEqual(diag["cached_response_age_seconds"], 301)
        self.assertEqual(diag["cache_reuse_remaining_seconds"], 0)

    async def test_unexpected_payload_is_not_reported_as_successful_empty_list(self):
        for raw in ({}, {"list": None}, {"list": "PRIVATE-NAME"}, {"list": [None]}):
            with self.subTest(raw=raw):
                self.clock += 301
                self.api._async_get.return_value = raw
                await self.api.async_get_charge_report_items("TEST-WALLBOX")
                diag = self.diagnostics()
                self.assertEqual(diag["last_request_result"], "unexpected_shape")
                self.assertIsNone(diag["last_success_age_seconds"])
                self.assertNotIn("PRIVATE-NAME", json.dumps(diag))

    async def test_cancelled_refresh_does_not_leave_diagnosis_pending(self):
        self.api._async_get.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.assertEqual(self.diagnostics()["last_request_result"], "cancelled")
        self.assertIsNone(self.diagnostics()["cached_response_age_seconds"])

    async def test_year_change_invalidates_cache_and_late_reports_remain_previous_day(self):
        await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.clock += 10
        self.day = datetime(2027, 1, 1, 0, 0, tzinfo=ZoneInfo("Europe/Berlin"))
        self.assertEqual(self.diagnostics()["cache_reuse_remaining_seconds"], 0)
        late = [{"beginDate": "2026-12-31 13:00:00", "endDate": "2026-12-31 18:00:00",
                 "chargingCapacity": 3.25}]
        self.api._async_get.return_value = {"list": late}
        self.assertEqual(await self.api.async_get_charge_report_items("TEST-WALLBOX"), late)
        self.assertEqual(self.api._async_get.await_count, 2)
        self.assertEqual(self.helpers["_report_diagnostics"](late, "2027-01-01")["today_report_state"],
                         "no_report_for_day")
        self.assertEqual(self.helpers["_report_diagnostics"](late, "2026-12-31")["today_report_state"],
                         "reported_positive")

    async def test_later_page_error_cannot_commit_partial_new_cache(self):
        old = [{"beginDate": "2026-12-30", "chargingCapacity": 2.5}]
        self.api._async_get.return_value = {"list": old}
        await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.clock += 301
        page = [{"beginDate": "2026-12-31 10:00:00", "chargingCapacity": 1} for _ in range(10)]
        self.api._async_get.side_effect = [{"list": page}, self.namespace["PortalConnectionError"](503)]
        with self.assertRaises(self.namespace["PortalConnectionError"]):
            await self.api.async_get_charge_report_items("TEST-WALLBOX")
        self.assertEqual(self.api._report_items_cache, old)
        self.assertEqual(self.diagnostics()["last_success_age_seconds"], 301)


class ReportMetadataPrivacyTests(unittest.TestCase):
    def test_metadata_contains_no_report_values_or_unexpected_strings(self):
        helper = load_helpers()["_report_retrieval_diagnostics"]
        api = SimpleNamespace(_report_items_cache=[{"beginDate": "PRIVATE-TIME", "chargingCapacity": 37.123}],
                              _report_fetch_state="PRIVATE-TEXT", _report_cache_date="PRIVATE-DAY",
                              _report_cache_until="PRIVATE-STAMP", _report_last_success_monotonic=True)
        result = helper(api, "2027-01-01")
        self.assertEqual(result["last_request_result"], "unknown")
        self.assertIsNone(result["last_success_age_seconds"])
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertNotIn("37.123", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
