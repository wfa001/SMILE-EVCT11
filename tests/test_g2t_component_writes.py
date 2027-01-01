"""G2T component PATCH boundaries from a captured portal save; synthetic data only."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from test_settings_write_lock import FakePortal, PortalConnectionError, sample_configuration
from test_write_feedback import Portal as FeedbackPortal


class ComponentPortal(FakePortal):
    def __init__(self):
        super().__init__()
        self.configuration.update({
            "inverter": {"setting": 7}, "battery": {"reserve": 20},
            "wifi": {"configured": True}, "futureEssField": {"enabled": True},
        })
        self.wallbox["futureWallboxField"] = {"limit": 17}
        self.settings["futureG2TField"] = False
        self.history = SimpleNamespace(record=Mock())
        self.attempts = []

    async def _async_authenticated_patch(self, path, payload, *, step):
        self.attempts.append(copy.deepcopy(payload))
        if self.fail_next_patch:
            self.fail_next_patch = False
            raise PortalConnectionError(503, step)
        # Model component PATCH semantics. Unsent ESS components stay on the server.
        self.configuration.update(copy.deepcopy(payload))
        self.patches.append((step, copy.deepcopy(payload)))


class ComponentWriteTests(unittest.IsolatedAsyncioTestCase):
    async def test_time_window_write_sends_only_wallbox_and_preserves_every_other_field(self):
        p = ComponentPortal()
        before = copy.deepcopy(p.configuration)
        await p.async_update_time_period(0, enabled=False)
        self.assertEqual(set(p.attempts[0]), {"evCharger"})
        expected = copy.deepcopy(before["evCharger"])
        expected[0]["g2T"]["timePeriods"][0]["isEnable"] = False
        self.assertEqual(p.attempts[0]["evCharger"], expected)
        for key in before.keys() - {"evCharger"}:
            self.assertEqual(p.configuration[key], before[key])
        event = p.history.record.call_args.kwargs
        self.assertEqual(event["scope"], "wallbox_component")
        self.assertEqual(event["reason"], "verified_single_g2t")

    async def test_supported_global_settings_use_same_component_boundary(self):
        for kwargs in ({"charge_mode": 2}, {"charge_current": 10}, {"charge_strategy": 2},
                       {"obc_phase": 3}, {"smart_mode": True}, {"household_current": 40},
                       {"installer_control_allowed": True}, {"gun_line_self_lock_enabled": True}):
            with self.subTest(kwargs=kwargs):
                p = ComponentPortal()
                if kwargs.get("smart_mode"):
                    p.settings.update(obcPhase=3, chargeMode=2)
                before = copy.deepcopy(p.configuration)
                await p.async_update_wallbox_settings(**kwargs)
                self.assertEqual(set(p.attempts[0]), {"evCharger"})
                self.assertEqual(p.wallbox["futureWallboxField"], {"limit": 17})
                self.assertIs(p.settings["futureG2TField"], False)
                self.assertEqual(p.configuration["inverter"], before["inverter"])

    async def test_inactive_current_is_neither_deleted_nor_invented(self):
        for present in (False, True):
            with self.subTest(present=present):
                p = ComponentPortal()
                period = p.settings["timePeriods"][0]
                if not present:
                    period.pop("chargeCurrent")
                await p.async_update_time_period(0, enabled=False)
                actual = p.attempts[0]["evCharger"][0]["g2T"]["timePeriods"]
                self.assertEqual("chargeCurrent" in actual[0], present)
                self.assertEqual(actual[2]["chargeCurrent"], 16)
                if present:
                    self.assertEqual(actual[0]["chargeCurrent"], 6)

    async def test_noop_does_not_send_or_record_a_new_write_scope(self):
        p = ComponentPortal()
        await p.async_update_time_period(0, enabled=True)
        await p.async_update_wallbox_settings(charge_current=6)
        self.assertEqual(p.attempts, [])
        p.history.record.assert_not_called()

    async def test_g1t_keeps_existing_complete_write_document(self):
        p = ComponentPortal()
        p.wallbox["g1T"] = p.wallbox.pop("g2T")
        p.wallbox["model"] = "SMILE-EVCT11"
        p.wallbox["g1T"]["timePeriods"] = p.wallbox["g1T"]["timePeriods"][:2]
        before = copy.deepcopy(p.configuration)
        await p.async_update_time_period(0, enabled=False)
        expected = copy.deepcopy(before)
        expected["evCharger"][0]["g1T"]["timePeriods"][0]["isEnable"] = False
        self.assertEqual(p.attempts, [expected])

    async def test_multiple_wallboxes_keep_existing_scope_and_other_box_unchanged(self):
        for selected_second in (False, True):
            with self.subTest(selected_second=selected_second):
                p = ComponentPortal()
                other = copy.deepcopy(sample_configuration()["evCharger"][0])
                other["sn"] = "ALP_OTHER"
                if selected_second:
                    p.configuration["evCharger"].insert(0, other)
                else:
                    p.configuration["evCharger"].append(other)
                before = copy.deepcopy(p.configuration)
                await p.async_update_time_period(0, enabled=False)
                expected = copy.deepcopy(before)
                target = next(b for b in expected["evCharger"] if b["sn"] == "ALP_TEST")
                target["g2T"]["timePeriods"][0]["isEnable"] = False
                self.assertEqual(p.attempts, [expected])
                self.assertEqual(p.history.record.call_args.kwargs["reason"], "multiple_wallboxes_not_verified")

    async def test_unverified_model_and_nested_schema_keep_existing_scope(self):
        for change, reason in (("model", "model_not_verified"), ("nested", "schema_not_verified")):
            with self.subTest(change=change):
                p = ComponentPortal()
                if change == "model":
                    p.wallbox["model"] = "FUTURE-G2T"
                else:
                    p.configuration["wrapper"] = {"evCharger": p.configuration.pop("evCharger")}
                before = copy.deepcopy(p.configuration)
                await p.async_update_time_period(0, enabled=False)
                expected = copy.deepcopy(before)
                boxes = expected["evCharger"] if change == "model" else expected["wrapper"]["evCharger"]
                boxes[0]["g2T"]["timePeriods"][0]["isEnable"] = False
                self.assertEqual(p.attempts, [expected])
                self.assertEqual(p.history.record.call_args.kwargs["reason"], reason)

    async def test_uncertain_component_write_is_not_retried_with_broader_payload(self):
        p = ComponentPortal()
        before = copy.deepcopy(p.configuration)
        p.fail_next_patch = True
        with self.assertRaises(PortalConnectionError):
            await p.async_update_time_period(0, enabled=False)
        self.assertEqual(len(p.attempts), 1)
        self.assertEqual(set(p.attempts[0]), {"evCharger"})
        self.assertEqual(p.configuration, before)
        self.assertFalse(p._settings_write_lock.locked())

    async def test_component_payload_keeps_requested_field_readback_separate_from_acceptance(self):
        p = FeedbackPortal()
        p.configuration["inverter"] = {"setting": 7}
        await p.async_update_time_period(0, enabled=False)
        self.assertEqual(p.settings_feedback.state, "Bestätigung ausstehend")
        self.assertEqual(set(p.configuration), {"evCharger"})  # transport fixture keeps just the actual sent JSON
        p.settings_feedback.observe(p.wallbox, p.settings_feedback.revision)
        self.assertEqual(p.settings_feedback.state, "Im Portal bestätigt")
        self.assertEqual(p.settings_feedback.field_results(), [{
            "Einstellung": "Zeitfenster 1: Freigabe", "Soll": False, "Ist": False,
            "Im Portal bestätigt": True,
        }])


if __name__ == "__main__":
    unittest.main()
