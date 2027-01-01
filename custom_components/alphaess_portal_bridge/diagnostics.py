"""Privacy-first diagnostics for G1T and G2T portal profiles.

Standard downloads exclude raw portal content. During an active grant they
can provide a private, signed link to the separate advanced ZIP download.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
import re
import time
from typing import Any

from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import AlphaESSPortalApi
from .schedule import g1t_schedule_schema_matches, strategy_supported
from .const import DIAGNOSTICS_ARCHIVE_PATH, DOMAIN
from .wallbox_diagnosis import coordinator_diagnosis, public_diagnosis, public_write_feedback

# Exact known schema fields only. Unknown fields are never exported.
_WALLBOX_FIELDS = (
    "houseHoldCurrent", "allowInstallersControl", "phase",
    "softwareVersion", "hardwareVersion", "startUpPower",
)
_COMMON_SETTINGS = ("chargeMode", "chargeCurrent")
_SCHEDULE_SETTINGS = ("chargeStrategy", "timePeriods")
_G2T_SETTINGS = (
    "obcPhase", "smartMode",
    "isSupportGunLineSelfLock", "gunLineSelfLockEnable",
)
_LIVE_FIELDS = (
    "status", "chargingStatus", "state", "power", "chargingPower",
    "currentPower", "realPower", "chargingAmount",
    "lastChargingAmount", "sessionChargingAmount", "gunIsLock", "voltage", "current",
    "phase", "faultCode",
)
_REPORT_FIELDS = ("beginDate", "endDate", "chargingCapacity", "chargingWorkModel")



# Discover diagnostic-looking keys without exporting arbitrary API data.
_DIAGNOSTIC_KEY = re.compile(
    r"(?i)(?:status|fault|error|alarm|online|offline|connect|communicat|rs485|warning|health|reachable)"
)
_SAFE_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,63}$")
_SENSITIVE_KEY = re.compile(
    r"(?i)(?:token|secret|password|credential|session|email|username|userId|serial|phone|address|auth|cookie)"
)


def _diagnostic_field_names(document: Any) -> list[str]:
    """Return only filtered API field names, never their values."""
    if not isinstance(document, dict):
        return []
    return sorted(
        key for key in document
        if isinstance(key, str)
        and _SAFE_KEY.fullmatch(key)
        and _DIAGNOSTIC_KEY.search(key)
        and not _SENSITIVE_KEY.search(key)
    )[:40]


def _present_fields(document: Any, allowed: tuple[str, ...]) -> list[str]:
    """Reveal only the presence of predefined public schema names."""
    if not isinstance(document, dict):
        return []
    return [key for key in allowed if key in document]


def _bool_capability(document: Any, key: str) -> str:
    """Report type/presence, not the user's actual settings."""
    if not isinstance(document, dict) or key not in document:
        return "not_reported"
    if not isinstance(document[key], bool):
        return "unexpected_type"
    return "supported" if document[key] else "not_supported"


def _period_schema(settings: Any) -> dict[str, Any]:
    periods = settings.get("timePeriods") if isinstance(settings, dict) else None
    if not isinstance(periods, list):
        return {"available": False}
    return {
        "available": True,
        "count": min(len(periods), 100),
        "fields": sorted({
            field for period in periods if isinstance(period, dict)
            for field in ("startTime", "endTime", "chargeMode", "chargeCurrent", "isEnable")
            if field in period
        }),
        # Keep each window separate: a union alone can hide missing fields
        # in one particular G1T period. Never export actual times or values.
        "periods": [
            {
                "fields": [
                    key for key in ("startTime", "endTime", "chargeMode", "chargeCurrent", "isEnable")
                    if key in period
                ],
                "timing_fields_are_strings": (
                    isinstance(period.get("startTime"), str)
                    and isinstance(period.get("endTime"), str)
                ),
            } if isinstance(period, dict) else {
                "fields": [],
                "timing_fields_are_strings": False,
            }
            for period in periods[:3]
        ],
    }


def _polling_diagnostics(coordinator) -> dict:
    stopped = getattr(coordinator, "_stopped", False)
    supported = coordinator._live_status_supported
    running = getattr(coordinator, "_live_refresh_running", False)
    scheduled = coordinator._live_refresh_cancel is not None
    delay = getattr(coordinator, "_live_scheduled_delay", None)
    state = ("stopped" if stopped else "unsupported" if supported is False
             else "running" if running else "backoff" if scheduled and delay and delay > 5
             else "waiting" if scheduled else "idle")
    return {"live_interval_seconds": 5 if not stopped and supported is not False
            and (running or scheduled) else None,
            "live_poll_state": state, "live_request_running": running,
            "live_scheduled_delay_seconds": delay if scheduled else None}


def _device_timestamp_age(status) -> int | None:
    if not isinstance(status, dict) or not isinstance(status.get("statusTs"), str):
        return None
    try:
        stamp = datetime.fromisoformat(status["statusTs"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        age = (datetime.now(timezone.utc) - stamp).total_seconds()
        return min(int(age), 315360000) if age >= 0 else None
    except (ValueError, OverflowError):
        return None


def _session_energy_diagnostics(generation, status, source):
    """Describe source availability without exposing energy or personal values."""
    if generation != "g2T":
        return {"current_source": None, "result": "not_provided_for_profile"}
    if source != "real_status" or not isinstance(status, dict):
        return {"current_source": None, "result": "no_live_status"}
    key = "sessionChargingAmount" if "sessionChargingAmount" in status else "lastChargingAmount"
    raw = status.get(key)
    try:
        value = float(raw) if type(raw) in (int, float, str) else None
    except (ValueError, OverflowError):
        value = None
    result = ("missing" if key not in status else "invalid" if value is None
              or not isfinite(value) or value < 0 else "reported_zero" if value == 0
              else "reported_positive")
    return {"current_source": key, "result": result,
            "legacy_fallback": key == "lastChargingAmount"}


def _report_diagnostics(items, today) -> dict:
    matching = [item for item in items if isinstance(item, dict)
                and isinstance(item.get("beginDate"), str)
                and item["beginDate"][:10] == today] if isinstance(items, list) else []
    values = []
    for item in matching:
        raw = item.get("chargingCapacity")
        if isinstance(raw, bool):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError):
            continue
        if isfinite(value) and value >= 0:
            values.append(value)
    state = ("no_report_for_day" if not matching else "invalid_values" if not values
             else "incomplete_values" if len(values) != len(matching)
             else "reported_positive" if any(values) else "reported_zero")
    return {"daily_report_value_available": bool(values), "day": today,
            "today_report_state": state, "today_matching_report_count": len(matching),
            "today_valid_energy_count": len(values)}


def _report_retrieval_diagnostics(api, today) -> dict:
    """Describe local cache/requests; report absence is not zero consumption."""
    now = time.monotonic()

    def age(attribute):
        stamp = getattr(api, attribute, None)
        if type(stamp) not in (int, float) or not isfinite(stamp) or stamp > now:
            return None
        return round(max(0, now - stamp), 1)

    state = getattr(api, "_report_fetch_state", "not_requested")
    until = getattr(api, "_report_cache_until", 0)
    remaining = (max(0, until - now) if type(until) in (int, float) and isfinite(until)
                 and getattr(api, "_report_cache_date", None) == today else 0)
    return {
        "last_request_result": state if state in (
            "not_requested", "pending", "received", "unexpected_shape", "request_failed", "cancelled"
        ) else "unknown",
        "last_attempt_age_seconds": age("_report_last_attempt_monotonic"),
        "last_success_age_seconds": age("_report_last_success_monotonic"),
        "cached_response_age_seconds": age("_report_cache_fetched_monotonic"),
        "cache_reuse_remaining_seconds": round(remaining, 1),
        "interpretation": "report_absence_does_not_prove_zero_energy_or_no_charge",
    }


def _inverter_fault_summary(coordinator):
    """Standard diagnostics expose availability/counts, never raw fault text."""
    observer = getattr(coordinator, 'portal_observer', None)
    if observer is None:
        return {'observed': False, 'fresh': False, 'reported_count': None}
    context = observer.inverter_context(getattr(coordinator.api, '_wallbox_serial', None),
                                        getattr(coordinator.api, '_system_serial', None))
    count = context.get('count')
    return {'observed': bool(context.get('observed_at')), 'fresh': context.get('fresh') is True,
            'reported_count': min(count, 100000) if type(count) is int and count >= 0 else None}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry, *, include_archive_link: bool = True, _coordinator=None
) -> dict[str, Any]:
    """Produce a useful, deterministic, read-only, allowlisted diagnosis."""
    root = hass.data[DOMAIN][entry.entry_id]
    children = list(getattr(root, 'account_coordinators', {}).values())
    if _coordinator is None and len(children) > 1:
        return {'diagnostics_schema': 5, 'wallbox_count': len(children), 'wallboxes': [
            await async_get_config_entry_diagnostics(hass, entry,
                include_archive_link=include_archive_link, _coordinator=child) for child in children]}
    coordinator = _coordinator or root
    data = coordinator.data or {}
    today = dt_util.now().date().isoformat()
    configuration = data.get("configuration")
    serial = data.get("wallbox_serial")
    wallbox = coordinator.api._find_wallbox_data(configuration or {}, serial)
    generation, settings = AlphaESSPortalApi._settings_from_wallbox(wallbox)
    status = data.get("wallbox_status")
    report = data.get("latest_report")
    health = public_diagnosis(coordinator_diagnosis(coordinator, wallbox))
    result = {
        "diagnostics_schema": 4,
        "assignment": {"missing": bool(getattr(coordinator.api, "_binding_missing", False)),
                       "source": "manual" if entry.data.get("manual_setup") else "account_devices"},
        "privacy": {
            "mode": "allowlist_values_and_filtered_diagnostic_keys",
            "contains_raw_api_responses": False,
            "contains_identifiers_or_credentials": False,
            "contains_charge_history_values": False,
        },
        "portal_profile": generation if generation in ("g1T", "g2T") else "unknown",
        "health_summary": health,
        "inverter_fault_context": _inverter_fault_summary(coordinator),
        "settings_transfer_status": public_write_feedback(coordinator.api),
        "integration": {
            "configuration_interval_seconds": int(coordinator.update_interval.total_seconds())
            if coordinator.update_interval else None,
            **_polling_diagnostics(coordinator),
            "counters_scope": "since_coordinator_start",
            "recording_started_at": getattr(getattr(coordinator.api, "history", None),
                                            "recording_context", {}).get("started_at"),
            "live_polling_supported": coordinator._live_status_supported,
            "live_consecutive_errors": min(coordinator._live_refresh_errors, 100000),
            "data_available": bool(data),
            "last_update_success": bool(coordinator.last_update_success),
            "live_success_count": min(coordinator._live_success_count, 1000000),
            "live_failure_count": min(coordinator._live_failure_count, 1000000),
            "full_success_count": min(coordinator._full_success_count, 1000000),
            "full_failure_count": min(coordinator._full_failure_count, 1000000),
            "live_last_cycle_duration_ms": coordinator._live_last_duration_ms,
            "full_last_cycle_duration_ms": coordinator._full_last_duration_ms,
            "live_last_http_status": coordinator._live_last_http_status,
        },
        "wallbox_schema": {
            "fields": _present_fields(wallbox, _WALLBOX_FIELDS),
            "settings_fields": _present_fields(
                settings, _COMMON_SETTINGS + _SCHEDULE_SETTINGS + (_G2T_SETTINGS if generation == "g2T" else ())
            ),
            "automatic_cable_lock": _bool_capability(settings, "isSupportGunLineSelfLock"),
            "time_periods": _period_schema(settings),
            "diagnostic_field_names": _diagnostic_field_names(wallbox),
            "settings_diagnostic_field_names": _diagnostic_field_names(settings),
            "g1t_time_period_schema_matches": (
                g1t_schedule_schema_matches(settings) if generation == "g1T" else None
            ),
            "g1t_schedule_strategy_supported": (
                strategy_supported(generation, settings) if generation == "g1T" else None
            ),
        },
        "live_data": {
            "source": "real_status" if data.get("wallbox_status_source") == "real_status" else "system_or_unknown",
            "device_timestamp_age_seconds": _device_timestamp_age(status),
            "http_response_age_seconds": health["status_age_seconds"],
            "available_fields": _present_fields(status, _LIVE_FIELDS),
            "diagnostic_field_names": _diagnostic_field_names(status),
        },
        "session_energy": _session_energy_diagnostics(
            generation, status, data.get("wallbox_status_source")),
        "charge_report": {
            "available_fields": _present_fields(report, _REPORT_FIELDS),
            **_report_diagnostics(getattr(coordinator.api, "_report_items_cache", []),
                                  today),
            "retrieval": _report_retrieval_diagnostics(coordinator.api, today),
        },
    }
    if include_archive_link and (remaining := coordinator._advanced_diagnostics_until - time.monotonic()) >= 1:
        result["advanced_archive_download"] = async_sign_path(
            hass, f"{DIAGNOSTICS_ARCHIVE_PATH}/{entry.entry_id}",
            timedelta(seconds=remaining),
        )
    return result
