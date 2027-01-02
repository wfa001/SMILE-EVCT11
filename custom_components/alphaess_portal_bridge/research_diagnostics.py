"""Bounded observations for pending tests; no new API calls or controls."""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import re

from .control_feedback import control_reason
from .schedule import schedule_analysis

_ENERGY = re.compile(r'^(?:ev\d+_chgenergy_real|sessionChargingAmount|chargingAmount|lastChargingAmount)$')


def _energy_value(value):
    result = {'state': 'invalid', 'value': None, 'raw_type': type(value).__name__}
    if value is None:
        return {**result, 'state': 'null'}
    if type(value) not in (int, float, str) or isinstance(value, str) and len(value) > 64:
        return result
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return result
    if not isfinite(number):
        return result
    return {**result, 'state': 'negative' if number < 0 else 'received', 'value': number}


def _energy_fields(document, source):
    if not isinstance(document, dict):
        return []
    return [{'source': source, 'field': key, 'device_assignment': (
                'not_verified' if source == 'system' else 'selected_status_only'), **_energy_value(value)}
            for key, value in document.items() if isinstance(key, str) and _ENERGY.fullmatch(key)][:16]


def control_comparison(profile, settings, status, usable):
    """Literal current H5 rules for comparison only, not a permission provider."""
    if not usable or profile not in ('g1T', 'g2T') or not isinstance(status, str):
        return {'result': 'not_comparable'}
    strategy = settings.get('chargeStrategy')
    if profile == 'g2T' and type(strategy) is not int:
        return {'result': 'not_comparable'}
    is_g1 = profile == 'g1T'
    app_start = status in ('PendingStart', 'CharingStopped') or is_g1 and status == 'InsufficientPower'
    stop_branch = status in ('Charging', 'InsufficientPower', 'WaitingForChargingPile') and not app_start
    reference = {'STOP': stop_branch and (strategy != 2 or is_g1),
                 'START': not stop_branch and (strategy == 0 or is_g1) and app_start}
    return {'result': 'comparison_only_not_control_permission', **{
        action: {'bridge_allowed': control_reason(action, profile, settings, status, True) is None,
                 'app_reference_allowed': bool(reference[action]),
                 'different': (control_reason(action, profile, settings, status, True) is None) != bool(reference[action])}
        for action in ('START', 'STOP')}}


def _status_stamp(status):
    value = status.get('statusTs')
    result = {'field': 'statusTs', 'state': 'missing', 'raw': None}
    if 'statusTs' not in status:
        return result
    if value is None:
        return {**result, 'state': 'null'}
    if type(value) in (int, float):
        try:
            if isfinite(value):
                return {**result, 'state': 'numeric_unit_not_confirmed', 'raw': value}
        except OverflowError:
            pass
        return {**result, 'state': 'invalid'}
    if not isinstance(value, str) or not re.fullmatch(r'[0-9T: .+Z-]{4,64}', value):
        return {**result, 'state': 'invalid'}
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return {**result, 'state': 'invalid'}
    if stamp.tzinfo is None:
        return {**result, 'state': 'timezone_not_confirmed', 'raw': value}
    age = (datetime.now(timezone.utc) - stamp).total_seconds()
    return {**result, 'state': 'future' if age < 0 else 'received', 'raw': value,
            'age_seconds': round(age, 1)}


def research_observation(wallbox, system, status, *, source, configuration_ok, poll_context=None):
    profile = next((p for p in ('g1T', 'g2T') if isinstance(wallbox.get(p), dict)), None)
    settings = wallbox.get(profile, {})
    status = status if isinstance(status, dict) else {}
    values = _energy_fields(system, 'system') + _energy_fields(status, 'selected_status')
    for field in ('chargingAmount', 'sessionChargingAmount', 'lastChargingAmount'):
        if field not in status:
            values.append({'source': 'selected_status', 'field': field, 'state': 'missing', 'value': None})
    usable = configuration_ok and source == 'real_status'
    return {'profile': profile, 'configuration_read_ok': configuration_ok,
            'status_source': source, 'status': status.get('status'),
            'reported_status_timestamp': _status_stamp(status),
            'energy_candidates': values,
            'schedule': schedule_analysis(profile, settings),
            'control_comparison': control_comparison(profile, settings, status.get('status'), usable),
            'poll_context': poll_context or {},
            'pending_tests': {
                'legacy_session_energy': 'not_probed_authentication_not_verified',
                'portal_rename': 'explicit_write_available_readback_required_live_validation_pending',
                'firmware_ev1_ev4': 'wallbox_target_not_verified_no_scan_or_update',
                'partial_schedule_write': 'existing_guards_preserved_no_slots_created',
                'wallbox_model_match': 'path_candidate_only_no_probe',
                'power_history': 'no_additional_request_without_format_verification',
                'shared_status_backoff': 'comparison_metadata_only_no_policy_change',
            },
            'interpretation': 'diagnostic_candidates_only_no_sensor_source_change'}
