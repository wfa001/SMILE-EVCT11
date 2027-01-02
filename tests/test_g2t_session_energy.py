"""Energy transitions observed in the November/December G2T recordings."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch, Mock
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from test_wallbox_communication import NS, coordinator_with
from test_diagnostics_privacy import load_helpers


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.co = coordinator_with({"status": "Charging"})
        self.current = NS["AlphaESSWallboxSessionEnergySensor"](self.co, None)
        self.last = NS["AlphaESSWallboxLastChargeSensor"](self.co, None)

    def read(self, **payload):
        self.co.data["wallbox_status"] = payload
        return self.current.native_value, self.last.native_value

    def test_december_fast_counter_stop_and_delayed_completion(self):
        self.assertEqual(self.read(status="ChargingStopped", lastChargingAmount=8.05,
                                   sessionChargingAmount=0), (0, 8.05))
        self.assertEqual(self.read(status="Charging", sessionChargingAmount=1.378), (1.378, 8.05))
        self.assertEqual(self.read(status="Charging", sessionChargingAmount=1.485,
                                   lastChargingAmount=.77), (1.485, 8.05))
        self.assertEqual(self.read(status="Charging", sessionChargingAmount=10.905,
                                   lastChargingAmount=9.61), (10.905, 8.05))
        self.assertEqual(self.read(status="ChargingStopped", sessionChargingAmount=0,
                                   lastChargingAmount=9.61), (0, 10.905))
        self.assertEqual(self.read(status="ChargingStopped", sessionChargingAmount=0,
                                   lastChargingAmount=10.91), (0, 10.91))
        self.assertEqual(self.read(status="NotInsertedGun", sessionChargingAmount=0), (0, 10.91))

    def test_second_charge_cannot_inherit_larger_previous_completion(self):
        self.read(status="ChargingStopped", lastChargingAmount=27.33)
        self.read(status="Charging", sessionChargingAmount=0, lastChargingAmount=27.33)
        self.read(status="Charging", sessionChargingAmount=2.325, lastChargingAmount=27.33)
        self.assertEqual(self.read(status="ChargingStopped", sessionChargingAmount=0,
                                   lastChargingAmount=27.33), (0, 2.325))
        self.assertEqual(self.read(status="ChargingStopped", sessionChargingAmount=0,
                                   lastChargingAmount=2.33), (0, 2.33))
        daily = NS["AlphaESSWallboxDailyEnergySensor"](self.co, None)
        self.co.data["wallbox_status"]["chargingAmount"] = 29.66
        self.assertEqual(daily.native_value, 29.66)

    def test_continuing_counter_through_phase_pause_keeps_previous_completion(self):
        self.read(status='ChargingStopped', sessionChargingAmount=0, lastChargingAmount=.12)
        self.read(status='Charging', sessionChargingAmount=2.346, lastChargingAmount=.12)
        self.assertEqual(self.read(status='InsufficientPower', sessionChargingAmount=2.346,
                                   lastChargingAmount=.12), (2.346, .12))
        self.assertEqual(self.read(status='Charging', sessionChargingAmount=2.347,
                                   lastChargingAmount=.12), (2.347, .12))
        self.read(status='Charging', sessionChargingAmount=2.416, lastChargingAmount=.96)
        self.assertEqual(self.read(status='ChargingStopped', sessionChargingAmount=0,
                                   lastChargingAmount=.96), (0, 2.416))
        self.assertEqual(self.read(status='InsufficientPower', sessionChargingAmount=0,
                                   lastChargingAmount=2.49), (0, 2.49))

    def test_first_noncharging_reply_can_contain_the_final_positive_reading(self):
        self.read(status='ChargingStopped', lastChargingAmount=8.05, sessionChargingAmount=0)
        self.read(status='Charging', sessionChargingAmount=.001)
        self.assertEqual(self.read(status='InsufficientPower', sessionChargingAmount=.022), (.022, 8.05))
        self.assertEqual(self.read(status='PendingStart', sessionChargingAmount=0), (0, .022))
        self.read(status='Charging', sessionChargingAmount=.030)
        self.assertEqual(self.read(status='ChargingStopped', sessionChargingAmount=.045), (.045, .045))

    def test_counter_reset_during_insufficient_power_still_completes(self):
        self.read(status='Charging', sessionChargingAmount=2.5)
        self.assertEqual(self.read(status='InsufficientPower', sessionChargingAmount=0), (0, 2.5))

    def test_zero_and_invalid_fast_values_do_not_erase_last(self):
        self.read(status="Charging", sessionChargingAmount=1.2)
        for raw in (0, None, -1, True, "nan", "inf", "invalid"):
            self.read(status="Charging", sessionChargingAmount=raw, lastChargingAmount=.7)
            self.assertEqual(self.last.extra_state_attributes["Aktuelle Ladung (kWh)"], 1.2)
        self.assertEqual(self.read(status="ChargingStopped", sessionChargingAmount=0), (0, 1.2))

    def test_explicit_invalid_fast_counter_is_unknown_without_legacy_substitution(self):
        for raw in (None, True, False, -1, "nan", "inf", "not-a-number"):
            with self.subTest(raw=raw):
                self.co.data["wallbox_status"] = {"status": "Charging",
                    "sessionChargingAmount": raw, "lastChargingAmount": .7}
                self.assertIsNone(self.current.native_value)
        self.co.data["wallbox_status"]["sessionChargingAmount"] = "1.25"
        self.assertEqual(self.current.native_value, 1.25)

    def test_older_g2t_without_fast_field_keeps_legacy_values_and_corrections(self):
        self.assertEqual(self.read(status="Charging", lastChargingAmount=12.50), (12.50, None))
        self.assertEqual(self.read(status="WaitingForChargingPile", lastChargingAmount=12.50), (12.50, 12.50))
        self.assertEqual(self.read(status="WaitingForChargingPile", lastChargingAmount=12.97), (12.97, 12.97))
        self.assertEqual(self.read(status="NotInsertedGun"), (0, 12.97))

    def test_new_legacy_charge_after_fast_charge_can_complete(self):
        self.read(status="Charging", sessionChargingAmount=10.905)
        self.read(status="ChargingStopped", sessionChargingAmount=0)
        self.assertEqual(self.read(status="Charging", lastChargingAmount=2), (2, 10.905))
        self.assertEqual(self.read(status="ChargingStopped", lastChargingAmount=2.33), (2.33, 2.33))

    def test_day_change_resets_daily_but_not_completed_energy(self):
        daily = NS["AlphaESSWallboxDailyEnergySensor"](self.co, None)
        with patch.object(NS["dt_util"], "now") as now:
            now.return_value = datetime(2026, 12, 19, 23, 59, tzinfo=timezone.utc)
            self.read(status="ChargingStopped", lastChargingAmount=8.05, chargingAmount=8.05)
            self.assertEqual(daily.native_value, 8.05)
            now.return_value = datetime(2026, 12, 20, tzinfo=timezone.utc)
            self.assertEqual(self.read(status="PendingStart", sessionChargingAmount=0), (0, 8.05))
            self.assertEqual(daily.native_value, 0)

    def test_year_rollover_missing_fields_and_late_night_completion(self):
        """Synthetic sequence: old day, missing fields, fast stop, late legacy value."""
        daily = NS["AlphaESSWallboxDailyEnergySensor"](self.co, None)
        zone = ZoneInfo("Europe/Berlin")
        with patch.object(NS["dt_util"], "now") as now:
            now.return_value = datetime(2026, 12, 31, 23, 59, tzinfo=zone)
            self.read(status="NotInsertedGun", sessionChargingAmount=0,
                      chargingAmount=15.25, lastChargingAmount=2.4)
            self.assertEqual(daily.native_value, 15.25)
            now.return_value = datetime(2027, 1, 1, tzinfo=zone)
            self.assertEqual(self.read(status="NotInsertedGun", sessionChargingAmount=0), (0, 2.4))
            self.assertEqual(daily.native_value, 0)
            self.assertEqual(self.read(status="Charging", sessionChargingAmount=6.765,
                                       chargingAmount=6.4, lastChargingAmount=6.4), (6.765, 2.4))
            self.assertEqual(daily.native_value, 6.4)
            self.assertEqual(self.read(status="WaitingForChargingPile", sessionChargingAmount=6.765,
                                       chargingAmount=6.4, lastChargingAmount=6.4), (6.765, 6.765))
            self.assertEqual(self.read(status="NotInsertedGun", sessionChargingAmount=0,
                                       chargingAmount=6.4, lastChargingAmount=6.4), (0, 6.765))
            self.assertEqual(self.read(status="WaitingForChargingPile", sessionChargingAmount=0,
                                       chargingAmount=6.77, lastChargingAmount=6.77), (0, 6.77))
            self.assertEqual(daily.native_value, 6.77)
            self.assertEqual(self.co.data["wallbox_status"]["status"], "WaitingForChargingPile")

    def test_api_errors_do_not_replace_saved_completed_value(self):
        self.read(status="ChargingStopped", lastChargingAmount=8.05)
        self.co.data["wallbox_status"] = None
        self.assertIsNone(self.current.native_value)
        self.assertEqual(self.last.native_value, 8.05)
        self.read(status="Fault", sessionChargingAmount=0)
        self.assertEqual(self.last.native_value, 8.05)

    def test_late_previous_day_reports_never_replace_live_energy(self):
        self.read(status="ChargingStopped", lastChargingAmount=2.4, sessionChargingAmount=0)
        self.co.data.update(latest_report={"beginDate": "2026-12-31", "chargingCapacity": 99.5},
                            today_report_energy=99.5)
        self.assertEqual(self.read(status="Charging", sessionChargingAmount=1.125,
                                   chargingAmount=1.1), (1.125, 2.4))
        daily = NS["AlphaESSWallboxDailyEnergySensor"](self.co, None)
        self.assertEqual(daily.native_value, 1.1)
        self.assertEqual(self.read(status="WaitingForChargingPile", sessionChargingAmount=1.125,
                                   chargingAmount=1.1), (1.125, 1.125))

    def test_trace_records_actual_selected_field(self):
        history = SimpleNamespace(enabled=True, record=Mock())
        self.co.api.history = history
        self.co.data["wallbox_status"] = {"status": "Charging", "sessionChargingAmount": 1.378}
        self.assertEqual(self.current.native_value, 1.378)
        event = history.record.call_args.kwargs
        self.assertEqual(event["value_field"], "sessionChargingAmount")
        self.assertEqual(event["input"], "number(1.378)")
        self.assertEqual(self.current.unique_key, "last_energy")

    def test_diagnostics_describes_g1t_missing_invalid_zero_and_positive(self):
        fn = load_helpers()["_session_energy_diagnostics"]
        self.assertEqual(fn("g1T", {}, "real_status")["result"], "not_provided_for_profile")
        for value, expected in ((None, "invalid"), (True, "invalid"), (-1, "invalid"),
                                ("nan", "invalid"), (0, "reported_zero"), (1.378, "reported_positive")):
            result = fn("g2T", {"sessionChargingAmount": value}, "real_status")
            self.assertEqual(result["result"], expected)
            self.assertNotIn("1.378", str(result))
            self.assertFalse(result["legacy_fallback"])
        self.assertTrue(fn("g2T", {}, "real_status")["legacy_fallback"])
        self.assertEqual(fn("g2T", {}, "system")["result"], "no_live_status")


class RestoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_restore_during_fast_charge_and_pending_completion(self):
        co = coordinator_with({"status": "Charging", "sessionChargingAmount": 10.905})
        cls = NS["AlphaESSWallboxLastChargeSensor"]
        original = cls(co, None)
        original.native_value
        restored = cls(co, None)
        restored.previous = original.extra_restore_state_data
        await restored.async_added_to_hass()
        co.data["wallbox_status"] = {"status": "ChargingStopped", "sessionChargingAmount": 0,
                                     "lastChargingAmount": 9.61}
        self.assertEqual(restored.native_value, 10.905)
        again = cls(co, None)
        again.previous = restored.extra_restore_state_data
        await again.async_added_to_hass()
        self.assertEqual(again.native_value, 10.905)
        co.data["wallbox_status"]["lastChargingAmount"] = 10.91
        self.assertEqual(again.native_value, 10.91)

    async def test_old_checkpoints_restore_without_new_fields(self):
        co = coordinator_with({"status": "NotInsertedGun"})
        last = NS["AlphaESSWallboxLastChargeSensor"](co, None)
        last.previous = SimpleNamespace(as_dict=lambda: {"last_kwh": 12.97, "session_kwh": None})
        await last.async_added_to_hass()
        self.assertEqual(last.native_value, 12.97)


if __name__ == "__main__":
    unittest.main()
