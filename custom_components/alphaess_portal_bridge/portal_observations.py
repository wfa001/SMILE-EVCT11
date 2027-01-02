"""Read-only research observations; never grant a new control capability."""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re
import time

from .device_fault_codes import describe_site_fault, device_code_candidate, SITE_FAULT_SOURCE
from .research_diagnostics import research_observation
from .portal_energy import daily_energy_series, energy_window, model_catalog_shape

SAMPLE_INTERVAL_SECONDS = 300
# Check eligibility more often than we read. The separate 15-second startup
# read must not make a fixed 300-second tick miss its deadline and wait 600s.
SAMPLE_CHECK_INTERVAL_SECONDS = 30
_MAX_SITES = 4
_MAX_DETAILS = 3
_MAX_FAULT_HISTORY = 32
_MAX_DISPLAY_FAULTS = 8
_FAULT_RETENTION_SECONDS = 86400
_MAX_WALLBOXES = 4
_CAPABILITY = re.compile(
    r"support|availability|(?:^|\.)(?:can[A-Z]|enable)|parallel|powerShare|threeUnbalance|"
    r"limit|controlOpen|whetherToVerify|hasLineLock", re.I)
_SESSION_FIELD = re.compile(r"chgenergy_real$|session.*(?:energy|amount)|lastChargingAmount", re.I)


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _leaves(document, prefix=""):
    if isinstance(document, dict):
        if not document:
            yield prefix, document
        for key, value in document.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield from _leaves(value, path)
    elif isinstance(document, list):
        if not document:
            yield prefix, document
        for index, value in enumerate(document):
            yield from _leaves(value, f"{prefix}[{index}]")
    else:
        yield prefix, document


def wallbox_observation(wallbox, system, selected_status, *, status_source=None):
    """Describe received fields, not settings that the hardware supports."""
    leaves = dict(_leaves(wallbox))
    return {
        "profile": next((key for key in ("g1T", "g2T")
                         if isinstance(wallbox.get(key), dict)), None),
        # Field names are metadata here, not dictionary keys containing private values.
        "configuration_schema": [{"path": path, "type": type(value).__name__}
                                 for path, value in leaves.items()],
        "reported_capabilities": {path: value for path, value in leaves.items()
                                  if _CAPABILITY.search(path)},
        "session_candidate_fields": {
            source: sorted(path for path, _ in _leaves(document) if _SESSION_FIELD.search(path))
            for source, document in (("system", system), ("selected_status", selected_status))
        },
        "selected_status_source": status_source,
        "live_fault_catalog_candidate": (
            {"field": "wallbox_status.faultCode", "candidate": candidate}
            if status_source == "real_status" and isinstance(selected_status, dict)
            and (candidate := device_code_candidate(selected_status.get("faultCode"))) else None),
        "interpretation": "reported_fields_only_not_control_permission",
    }


def _serial(value):
    return value.strip().upper() if isinstance(value, str) else None


def _fault_key(fault):
    """Keep distinct reported events separate; never infer an event timestamp."""
    return (_serial(fault.get("sysSn")), str(fault.get("errorCode")),
            str(fault.get("ts", "")), str(fault.get("createDatetime", "")))


def _public_fault(fault):
    """A small presentation projection; no address, serial or arbitrary details."""
    code = str(fault.get("errorCode", ""))[:64]
    title = fault.get("errorTitle")
    title = title[:160] if isinstance(title, str) else None
    return {"code": code, "title": title,
            **describe_site_fault(fault.get("errorCode"), title, source=SITE_FAULT_SOURCE),
            "reported_at_raw": fault["ts"][:64] if isinstance(fault.get("ts"), str) else None}


def inverter_fault_context(sample, wallbox_sn, inverter_sn, *, enabled=True, stopped=False, now=None):
    """Describe a cloud observation, never claim a physical fault was cleared."""
    now = now or datetime.now(timezone.utc)
    result = {"summary": "Noch nicht abgefragt", "fresh": False, "count": None,
              "observed_at": None, "current": [], "recent": [],
              "note": "Portal-Fehlerliste, Abfrage alle fünf Minuten. Eine leere Liste bestätigt keine physische Fehlerbehebung. Angezeigt werden höchstens acht Einträge je Liste; vollständige Beobachtungen stehen in der erweiterten Diagnose."}
    sites = [row for row in sample.get("sites", [])
             if _serial(wallbox_sn) and _serial(inverter_sn)
             if any(_serial(box.get("sn")) == _serial(wallbox_sn) for box in row.get("wallboxes", []))
             and any(_serial(inv.get("sn")) == _serial(inverter_sn) for inv in row.get("inverters", []))]
    if len(sites) == 1:
        site = sites[0]
        result["observed_at"] = site.get("faults_observed_at")
        for event in site.get("fault_history", []):
            if _serial(event["fault"].get("sysSn")) == _serial(inverter_sn):
                result["recent"].append({**_public_fault(event["fault"]),
                    "first_observed_at": event["first_observed_at"],
                    "last_observed_at": event["last_observed_at"]})
        try:
            observed = datetime.fromisoformat(result["observed_at"])
            age = (now - observed).total_seconds()
            result["fresh"] = (0 <= age <= SAMPLE_INTERVAL_SECONDS + 30
                               and site.get("faults_result") == "received"
                               and sample.get("result") in ("received", "partial"))
        except (TypeError, ValueError):
            pass
        if result["fresh"]:
            faults = [fault for fault in site.get("faults", [])
                      if _serial(fault.get("sysSn")) == _serial(inverter_sn)]
            result["current"] = [_public_fault(fault) for fault in faults[:_MAX_DISPLAY_FAULTS]]
            result["count"] = len(faults)
            result["summary"] = (f"{result['count']} Wechselrichtermeldung(en) im Portal"
                                 if result["count"] else "Keine Meldung in letzter Portalabfrage")
        else:
            result["summary"] = "Fehlerabfrage nicht aktuell auswertbar"
    elif sample.get("result") != "not_sampled":
        result["summary"] = "Wechselrichterzuordnung nicht eindeutig"
    if not enabled or stopped:
        result.update(summary="Diagnoseaufzeichnung deaktiviert" if not enabled else "Abfrage angehalten",
                      fresh=False, count=None, current=[])
    result["recent"] = result["recent"][:_MAX_DISPLAY_FAULTS]
    return result


def matched_sites(inventories, bindings):
    """Only a unique nested inverter/charger relation identifies a fault scope."""
    matches = {box: [] for box in bindings}
    for site_id, document in inventories.items():
        for system in document.get("ess", []):
            if not isinstance(system, dict):
                continue
            inverter = _serial(system.get("sysSn"))
            chargers = system.get("evChargers", [])
            if not isinstance(chargers, list):
                continue
            for charger in chargers:
                box = _serial(charger.get("sysSn")) if isinstance(charger, dict) else None
                if box in bindings and inverter == _serial(bindings[box]):
                    matches[box].append(site_id)
    scopes = {}
    for box, candidates in matches.items():
        unique = set(candidates)
        if len(unique) == 1:
            scope = scopes.setdefault(next(iter(unique)), {"wallboxes": [], "inverters": []})
            scope["wallboxes"].append({"sn": box})
            inverter = {"sn": bindings[box]}
            if inverter not in scope["inverters"]:
                scope["inverters"].append(inverter)
    return scopes


class PortalObservations:
    """Sample optional portal data separately from charging and live polling.

    Uses the existing regional portal session, GET only. Legacy app endpoints
    require a separately verified session and are deliberately not probed.
    """

    def __init__(self, api, bindings, *, clock=time.monotonic, today=None, now=None, on_change=None):
        self.api, self.bindings, self._clock = api, bindings, clock
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._energy_zones = {}
        self._model_checks = {}
        self._model_probe = None
        self._test_running = False
        self.automatic_checks = {}
        self._running = None
        self._stopped = False
        self._next_sample = 0.0
        self._optional_pause_until = 0.0
        self._unsupported_until = {}
        self._wallboxes = {}
        self._sample = {"result": "not_sampled"}
        self._on_change = on_change
        self._research = {}
        self._research_last = {}

    def stop(self):
        self._stopped = True
        if self._running is not None:
            self._running.cancel()
        if self._model_probe is not None:
            self._model_probe.cancel()

    def snapshot(self):
        return copy.deepcopy({"revision": 6, "sampling_interval_seconds": SAMPLE_INTERVAL_SECONDS,
                              "sampling_check_interval_seconds": SAMPLE_CHECK_INTERVAL_SECONDS,
                              "optional_reads": self._sample, "wallboxes": self._wallboxes,
                              "pending_test_observations": self._research,
                              "model_catalog_checks": self._model_checks,
                              "automatic_checks": self.automatic_checks,
                              "legacy_app_sources": "not_probed_session_not_verified",
                              "firmware_sources": "generic_service_found_wallbox_target_not_verified_not_probed",
                              "wallbox_reset": "not_verified_no_control_exposed"})

    def energy_date_context(self, sn):
        binding = self.bindings().get(sn)
        system, zone = self._energy_zones.get(sn, (None, None))
        if binding and _serial(binding) == system and zone:
            return {"request_params": energy_window(self._now().astimezone(ZoneInfo(zone)).date()),
                    "timezone": zone, "date_basis": "verified_ess_configuration"}
        return {"request_params": energy_window(self._today()), "timezone": None,
                "date_basis": "home_assistant_timezone_fallback"}

    def energy_context(self, sn, inverter):
        """A rolling period, not a cumulative meter or a session counter."""
        result = {"quality": "not_sampled", "value": None, "days": [], "observed_at": None,
                  **self.energy_date_context(sn)}
        if _serial(self.bindings().get(sn)) != _serial(inverter) or not inverter:
            return {**result, "quality": "binding_changed"}
        for row in self._sample.get("wallbox_readbacks", []):
            if row.get("sn") != sn or _serial(row.get("system_serial")) != _serial(inverter):
                continue
            source = row["sources"].get("energy_seven_days", {})
            result["observed_at"] = source.get("observed_at")
            if source.get("response_request_params") != result["request_params"]:
                return {**result, "quality": "period_changed"}
            result.update(daily_energy_series(source.get("response"), result["request_params"]))
            try:
                age = (self._now() - datetime.fromisoformat(result["observed_at"])).total_seconds()
                fresh = 0 <= age <= SAMPLE_INTERVAL_SECONDS + SAMPLE_CHECK_INTERVAL_SECONDS + 30
            except (TypeError, ValueError):
                fresh = False
            if source.get("result") != "received" or not fresh:
                result.update(quality="not_current", value=None)
            break
        if self._stopped or not self.api.history.enabled:
            result.update(quality="recording_disabled_or_stopped", value=None)
        return result

    async def async_check_models(self, sn, inverter):
        """One explicit, bounded catalog GET; never called by the timer."""
        if (self._stopped or not self.api.history.enabled
                or getattr(self.api, "_authentication_error", None) is not None):
            return "paused"
        if (self._running is not None or self._model_probe is not None or self._test_running
                or self._clock() < self._optional_pause_until):
            return "wait_for_diagnostic_pause"
        bindings = self.bindings()
        if (len(bindings) > _MAX_WALLBOXES or not inverter
                or any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value)
                       for value in (sn, inverter))
                or _serial(bindings.get(sn)) != _serial(inverter)):
            return "invalid_binding"
        previous = self._model_checks.get(sn, {})
        if (previous.get("system_serial") == inverter
                and self._clock() - previous.get("attempt_monotonic", float("-inf")) < 3600):
            return "hourly_limit"
        row = {"system_serial": inverter, "attempted_at": _stamp(),
               "attempt_monotonic": self._clock(), "result": "collecting"}
        # Retain only currently bound devices, bounded by the account limit.
        self._model_checks = {key: value for key, value in self._model_checks.items() if key in bindings}
        self._model_checks[sn] = row
        self._model_probe = asyncio.current_task()
        try:
            async with asyncio.timeout(10):
                payload = await self.api._async_get("/support-hub/charging/pile/match",
                    params={"sysSn": inverter, "chargingPileSn": sn},
                    step="diagnostic wallbox model catalog", supplemental=True)
            if _serial(self.bindings().get(sn)) != _serial(inverter):
                row["result"] = "binding_changed"
            else:
                shape = model_catalog_shape(payload)
                row.update(result="received" if shape["schema_matches_app"] else "unexpected_schema",
                           response=payload, validation=shape, observed_at=_stamp())
        except Exception as err:
            row.update(result="request_failed", http_status=getattr(err, "status", None),
                       error_type=type(err).__name__)
            if row["http_status"] == 429:
                self._next_sample = self._clock() + 900
                self._optional_pause_until = self._next_sample
        finally:
            if row["result"] == "collecting":
                row["result"] = "interrupted"
            self._model_probe = None
            if self._on_change is not None and not self._stopped:
                self._on_change()
        return row["result"]

    def inverter_context(self, wallbox_sn, inverter_sn):
        sample = self._sample
        if _serial(self.bindings().get(wallbox_sn)) != _serial(inverter_sn):
            sample = {"result": "no_unique_site"}
        return inverter_fault_context(sample, wallbox_sn, inverter_sn,
            enabled=self.api.history.enabled, stopped=self._stopped)

    def observe_wallbox(self, data, api, *, poll_context=None):
        history = self.api.history
        if self._stopped or not history.enabled:
            return
        sn = data.get("wallbox_serial")
        if not sn:
            return
        configuration = data.get('configuration')
        if isinstance(configuration, dict) and data.get('configuration_read_ok', True):
            basic = configuration.get('basic')
            basic = basic if isinstance(basic, dict) else {}
            self._energy_zones.pop(sn, None)
            zone = basic.get('timezone')
            if (_serial(basic.get('sysSn')) == _serial(self.bindings().get(sn))
                    and basic.get('sysSn') and isinstance(zone, str)):
                try:
                    ZoneInfo(zone)
                    self._energy_zones[sn] = (_serial(basic['sysSn']), zone)
                except (ValueError, ZoneInfoNotFoundError):
                    pass
        wallbox = api._find_wallbox_data(configuration, sn) if isinstance(configuration, (dict, list)) else {}
        wallbox = wallbox or {}
        status = data.get('wallbox_status')
        state = status.get('status') if isinstance(status, dict) else None
        profile = next((p for p in ('g2T', 'g1T') if isinstance(wallbox.get(p), dict)), None)
        settings = wallbox.get(profile, {})
        # Record short external setting changes even when status/schema stay
        # identical. Use only a bounded whitelist; never arbitrary names/IDs.
        scalar = lambda value: value if type(value) in (bool, int, float) else None
        clock_value = lambda value: value if isinstance(value, str) and re.fullmatch(r'\d{2}:\d{2}', value) else None
        periods = settings.get('timePeriods')
        setting_signature = (
            scalar(settings.get('chargeStrategy')), scalar(settings.get('obcPhase')),
            scalar(settings.get('chargeMode')), scalar(settings.get('chargeCurrent')),
            tuple(tuple(scalar(period.get(key)) for key in ('isEnable', 'chargeMode', 'chargeCurrent'))
                  + tuple(clock_value(period.get(key)) for key in ('startTime', 'endTime'))
                  for period in periods[:3] if isinstance(period, dict))
            if isinstance(periods, list) else None,
        )
        signature = (state, data.get('configuration_read_ok', True),
                     data.get('wallbox_status_source'), setting_signature)
        previous_time, previous_state = self._research_last.get(sn, (float('-inf'), None))
        if self._clock() - previous_time >= 60 or signature != previous_state:
            research = research_observation(wallbox, data.get('system'), status,
                source=data.get('wallbox_status_source'), configuration_ok=bool(wallbox) and data.get('configuration_read_ok', True),
                poll_context=poll_context)
            name_result = getattr(api, 'portal_name_result', {})
            if name_result.get('verified') is True:
                research['pending_tests']['portal_rename'] = (
                    'explicit_write_and_readback_verified' if name_result.get('accepted') is True
                    else 'readback_matches_no_write_needed')
            elif name_result.get('accepted') is True:
                research['pending_tests']['portal_rename'] = 'write_accepted_readback_not_confirmed'
            self._research[sn] = {'observed_at': _stamp(), 'observation': research}
            self._research_last[sn] = (self._clock(), signature)
            history.record('bridge', event='pending_test_observation', wallbox_serial=sn, observation=research)
        if not wallbox or not data.get('configuration_read_ok', True):
            return
        observation = wallbox_observation(wallbox, data.get("system"), data.get("wallbox_status"),
                                         status_source=data.get("wallbox_status_source"))
        previous = self._wallboxes.get(sn, {}).get("observation")
        if previous == observation:
            return
        old_schema = {row["path"]: row["type"] for row in previous["configuration_schema"]} if previous else {}
        schema = {row["path"]: row["type"] for row in observation["configuration_schema"]}
        self._wallboxes[sn] = {"observed_at": _stamp(), "wallbox_serial": sn,
                               "observation": copy.deepcopy(observation)}
        history.record("bridge", event="portal_field_observation", wallbox_serial=sn,
                       observation=observation, added_fields=sorted(schema.keys() - old_schema.keys()),
                       removed_fields=sorted(old_schema.keys() - schema.keys()),
                       changed_types=sorted(path for path in schema.keys() & old_schema.keys()
                                            if schema[path] != old_schema[path]))

    async def async_sample(self, _now=None):
        """Bound the optional reads; an error cannot abort a charging refresh."""
        history = self.api.history
        if (self._stopped or not history.enabled or self._running is not None or self._model_probe is not None or self._test_running
                or self._clock() < self._next_sample):
            return
        # A diagnostic timer must not restart a rejected authentication flow.
        if getattr(self.api, "_authentication_error", None) is not None:
            self._sample = {**self._sample, "result": "authentication_paused"}
            if self._on_change is not None:
                self._on_change()
            return
        self._running = asyncio.current_task()
        self._unsupported_until = {key: deadline for key, deadline in self._unsupported_until.items()
                                   if deadline > self._clock()}
        self._next_sample = self._clock() + SAMPLE_INTERVAL_SECONDS
        attempt = _stamp()
        try:
            async with asyncio.timeout(20):
                await self._sample_sites(attempt)
                await self._sample_wallboxes()
        except Exception as err:
            # Retain the last successful observation with its original timestamp.
            self._sample = {**self._sample, "attempted_at": attempt, "result": "request_failed",
                            "error_type": type(err).__name__, "http_status": getattr(err, "status", None)}
            if getattr(err, "status", None) == 429:
                self._next_sample = self._clock() + 900
                self._optional_pause_until = self._next_sample
            history.record("bridge", event="portal_observation_sample", result="request_failed",
                           error_type=type(err).__name__, http_status=getattr(err, "status", None))
        finally:
            self._running = None
            for site in self._sample.get("sites", []):
                for detail in site.get("fault_details", []):
                    if detail.get("result") == "collecting":
                        detail["result"] = "interrupted"
            for row in self._sample.get("wallbox_readbacks", []):
                for source in row["sources"].values():
                    if source.get("result") == "collecting":
                        source["result"] = "interrupted"
                        self._sample["wallbox_reads_result"] = "interrupted"
            if self._on_change is not None and not self._stopped:
                self._on_change()

    async def _sample_sites(self, attempt):
        sites = await self.api._async_get("/internal/v1/sites",
            params={"snTypes": "residential,commercial"}, step="diagnostic site list", supplemental=True)
        if not isinstance(sites, list):
            raise ValueError("invalid_sites")
        ids = {site.get("id") for site in sites if isinstance(site, dict)
               and isinstance(site.get("id"), str) and re.fullmatch(r"[A-Za-z0-9_-]+", site["id"])}
        if len(ids) != len(sites) or len(ids) > _MAX_SITES:
            # A partial inventory must never be treated as a unique assignment.
            self._sample = {**self._sample, "attempted_at": attempt, "result": "inventory_not_complete"}
            return
        inventories = {}
        for site_id in sorted(ids):
            document = await self.api._async_get(f"/internal/v1/sites/{site_id}/devices",
                step="diagnostic site devices", supplemental=True)
            if (not isinstance(document, dict) or not isinstance(document.get("ess"), list)
                    or not isinstance(document.get("others", []), list)):
                raise ValueError("invalid_devices")
            inventories[site_id] = document
        scopes = matched_sites(inventories, self.bindings())
        previous = {row["site_id"]: row for row in self._sample.get("sites", [])}
        rows = [{**copy.deepcopy(previous.get(site_id, {})), **scope, "site_id": site_id,
                 "devices": inventories[site_id], "devices_observed_at": _stamp(),
                 "faults_result": "collecting"} for site_id, scope in scopes.items()]
        # Publish partial progress before awaits so timeouts cannot erase a list
        # already received in this batch.
        self._sample = {**self._sample, "attempted_at": attempt, "result": "collecting", "sites": rows}
        for row in rows:
            site_id = row["site_id"]
            if self._unsupported_until.get(site_id, 0) > self._clock():
                row["faults_result"] = "unsupported_or_forbidden_cooldown"
                continue
            try:
                faults = await self.api._async_get(f"/internal/v1/sites/{site_id}/faults",
                    step="diagnostic site faults", supplemental=True)
            except Exception as err:
                row["faults_result"] = "request_failed"
                row["faults_http_status"] = getattr(err, "status", None)
                if row["faults_http_status"] in (403, 404):
                    self._unsupported_until[site_id] = self._clock() + 3600
                if row["faults_http_status"] == 429:
                    raise  # End this entire optional batch; retry after a longer pause.
                continue
            if (not isinstance(faults, list) or any(
                    not isinstance(fault, dict) or not _serial(fault.get("sysSn"))
                    or type(fault.get("errorCode")) not in (str, int)
                    or not str(fault["errorCode"]) for fault in faults)):
                row["faults_result"] = "unexpected_schema"
                continue  # Raw payload is in API history; do not clear a previous fault list.
            observed_at = _stamp()
            row.update(faults=faults, faults_observed_at=observed_at, faults_result="received",
                       fault_details=[], faults_http_status=200)
            related = {_serial(device["sn"]) for device in row["wallboxes"] + row["inverters"]}
            # Keep recent evidence even when the next valid list is empty.
            # Raw responses and private fields still use the archive sanitizer.
            events = {_fault_key(event["fault"]): copy.deepcopy(event)
                      for event in row.get("fault_history", [])
                      if self._clock() - event["last_seen_monotonic"] <= _FAULT_RETENTION_SECONDS}
            for fault in faults:
                if _serial(fault["sysSn"]) not in related:
                    continue
                key = _fault_key(fault)
                event = events.setdefault(key, {"first_observed_at": observed_at})
                event.update(fault=copy.deepcopy(fault), last_observed_at=observed_at,
                             last_seen_monotonic=self._clock(),
                             code_interpretation=describe_site_fault(
                                 fault["errorCode"], fault.get("errorTitle"), source=SITE_FAULT_SOURCE))
            row["fault_history"] = sorted(events.values(),
                key=lambda event: (event["last_observed_at"], event["first_observed_at"]),
                reverse=True)[:_MAX_FAULT_HISTORY]
        detail_requests = await self._sample_fault_details(rows)
        self._sample = {"attempted_at": attempt, "completed_at": _stamp(),
                        "result": ("received" if all(row.get("faults_result") == "received" for row in rows)
                                   else "partial") if scopes else "no_unique_site",
                        "sites": rows, "interpretation": "site_fault_context_not_wallbox_status",
                        "wallbox_readbacks": self._sample.get("wallbox_readbacks", [])}
        self.api.history.record("bridge", event="portal_observation_sample", result=self._sample["result"],
                                matched_sites=len(scopes), detail_requests=detail_requests)

    async def _sample_fault_details(self, rows):
        """Fair bounded queue, including brief faults absent from the next list.

        The detail API only takes serial/code. A later reply is a separate
        observation, not proof that its fields belong to the earlier event.
        """
        pending = []
        for row in rows:
            if row.get("faults_result") != "received":
                continue
            related = {_serial(device["sn"]) for device in row["wallboxes"] + row["inverters"]}
            for event in row.get("fault_history", []):
                if (self._clock() - event["last_seen_monotonic"] > _FAULT_RETENTION_SECONDS
                        or _serial(event["fault"]["sysSn"]) not in related
                        or event.get("detail", {}).get("result") == "received"):
                    continue
                pending.append((row, event))
        pending.sort(key=lambda pair: pair[1].get("detail_attempt_monotonic", float("-inf")))
        seen, requests = set(), 0
        for row, event in pending:
            fault, site_id = event["fault"], row["site_id"]
            sn, code = fault["sysSn"], fault["errorCode"]
            key = (site_id, _serial(sn), str(code))
            if key in seen or self._unsupported_until.get(("detail", *key), 0) > self._clock():
                continue
            seen.add(key)
            event["detail_attempt_monotonic"] = self._clock()
            detail = {"sysSn": sn, "errorCode": code, "attempted_at": _stamp(), "result": "collecting",
                      "interpretation": "separate_detail_observation_not_event_identity"}
            event["detail"] = detail
            row.setdefault("fault_details", []).append(detail)
            requests += 1
            try:
                detail["response"] = await self.api._async_get(f"/internal/v1/sites/{site_id}/fault",
                    params={"sysSn": sn, "errorCode": code}, step="diagnostic fault detail", supplemental=True)
                response = detail["response"]
                valid = (isinstance(response, dict) and _serial(response.get("sysSn")) == _serial(sn)
                         and str(response.get("errorCode")) == str(code))
                detail.update(result="received" if valid else "unexpected_schema", observed_at=_stamp())
            except Exception as err:
                detail.update(result="request_failed", http_status=getattr(err, "status", None))
                if detail["http_status"] in (403, 404):
                    self._unsupported_until[("detail", *key)] = self._clock() + 3600
                if detail["http_status"] == 429:
                    raise
            if requests == _MAX_DETAILS:
                break
        return requests

    async def _sample_wallboxes(self):
        """Read the charger's H5-backed resources; do not activate any settings."""
        bindings = self.bindings()
        if len(bindings) > _MAX_WALLBOXES:
            self._sample["wallbox_reads_result"] = "too_many_wallboxes"
            return
        previous = {row["sn"]: row for row in self._sample.get("wallbox_readbacks", [])}
        rows = self._sample["wallbox_readbacks"] = []
        sources = (
            ("details", "", None, "diagnostic wallbox details"),
            ("charge_strategy", "/charge-strategy", None, "diagnostic wallbox charge strategy"),
            ("advanced_strategy", "/advanced-strategy", None, "diagnostic wallbox advanced strategy"),
            ("energy_seven_days", "/energy", None, "diagnostic wallbox energy"),
        )
        for sn in sorted(bindings):
            if not isinstance(sn, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", sn):
                self._sample["wallbox_reads_result"] = "invalid_wallbox_identifier"
                return
            old_row = previous.get(sn, {})
            old_sources = (old_row.get("sources", {})
                           if _serial(old_row.get("system_serial")) == _serial(bindings[sn]) else {})
            row = {"sn": sn, "system_serial": bindings[sn], "sources": copy.deepcopy(old_sources)}
            rows.append(row)
            for key, suffix, params, step in sources:
                observation = row["sources"].setdefault(key, {})
                if key == "energy_seven_days":
                    date_context = self.energy_date_context(sn)
                    params = date_context["request_params"]
                    observation.update(date_context)
                observation["request_params"] = params
                cooldown_key = ("wallbox", sn, key)
                if self._unsupported_until.get(cooldown_key, 0) > self._clock():
                    observation["result"] = "unsupported_or_forbidden_cooldown"
                    continue
                observation.update(attempted_at=_stamp(), result="collecting")
                try:
                    payload = await self.api._async_get(f"/internal/v1/ev-charger/{sn}{suffix}",
                        params=params, step=step, supplemental=True)
                    observation.update(response=payload, observed_at=_stamp(), result="received", http_status=200)
                    if key == "energy_seven_days":
                        observation['response_request_params'] = copy.deepcopy(params)
                        observation['validation'] = daily_energy_series(payload, params)
                except Exception as err:
                    status = getattr(err, "status", None)
                    observation.update(result="request_failed", http_status=status, error_type=type(err).__name__)
                    if status in (403, 404):
                        self._unsupported_until[cooldown_key] = self._clock() + 3600
                    if status == 429:
                        raise
        self._sample["wallbox_reads_result"] = (
            "received" if all(source.get("result") == "received"
                              for row in rows for source in row["sources"].values()) else "partial")
        self._sample["completed_at"] = _stamp()
