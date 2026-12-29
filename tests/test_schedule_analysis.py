"""Stored schedule hints must not modify or create remote windows."""
import copy
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'custom_components/alphaess_portal_bridge'
analyze = runpy.run_path(str(ROOT / 'schedule.py'))['schedule_analysis']


def window(start, end, enabled=True):
    return {'isEnable': enabled, 'startTime': start, 'endTime': end}


class ScheduleAnalysisTests(unittest.TestCase):
    def test_midnight_overlap_is_reported_but_disabled_windows_are_ignored(self):
        settings = {'chargeStrategy': 1, 'timePeriods': [window('23:00', '02:00'),
                    window('01:00', '03:00'), window('00:00', '04:00', False)]}
        before = copy.deepcopy(settings)
        result = analyze('g2T', settings)
        self.assertEqual(result['overlaps'], [[1, 2]])
        self.assertTrue(result['app_would_reject'])
        self.assertEqual(settings, before)

    def test_adjacent_windows_and_end_midnight_have_no_overlap(self):
        result = analyze('g2T', {'chargeStrategy': 1, 'timePeriods': [
            window('20:00', '00:00'), window('00:00', '04:00'), window('04:00', '08:00')]})
        self.assertEqual(result['overlaps'], [])
        self.assertFalse(result['app_would_reject'])

    def test_equal_start_end_uses_the_app_full_day_interpretation(self):
        result = analyze('g1T', {'timePeriods': [window('05:00', '05:00'), window('07:00', '08:00')]})
        self.assertEqual(result['overlaps'], [[1, 2]])
        self.assertTrue(result['app_would_reject'])

    def test_no_enabled_window_is_only_a_g2_timed_mode_warning(self):
        periods = [window('00:00', '00:00', False)] * 3
        self.assertTrue(analyze('g2T', {'chargeStrategy': 1, 'timePeriods': periods})['app_would_reject'])
        self.assertFalse(analyze('g2T', {'chargeStrategy': 0, 'timePeriods': periods})['app_would_reject'])
        self.assertFalse(analyze('g1T', {'timePeriods': periods[:2]})['app_would_reject'])

    def test_partial_received_list_is_described_not_padded(self):
        periods = [window('01:00', '03:00')]
        result = analyze('g2T', {'chargeStrategy': 1, 'timePeriods': periods})
        self.assertTrue(result['partial_schema'])
        self.assertEqual(result['received_count'], 1)
        self.assertIsNone(result['app_would_reject'])
        self.assertEqual(len(periods), 1)

    def test_invalid_inputs_are_not_reported_as_healthy(self):
        for periods in (None, [{}], [window('25:00', '01:00')], [{'isEnable': 1}]):
            result = analyze('g2T', {'timePeriods': periods})
            self.assertIsNone(result['active_count'])
            self.assertIsNone(result['app_would_reject'])
            self.assertEqual(result['summary'], 'Zeitfenster nicht auswertbar')
