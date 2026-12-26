"""Read-only research observations; never grant a new control capability."""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone
import re
import time

SAMPLE_INTERVAL_SECONDS = 300
_MAX_SITES = 4
_MAX_DETAILS = 3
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
        "interpretation": "reported_fields_only_not_control_permission",
    }


def _serial(value):
    return value.strip().upper() if isinstance(value, str) else None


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

    def __init__(self, api, bindings, *, clock=time.monotonic, today=None):
        self.api, self.bindings, self._clock = api, bindings, clock
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._running = None
        self._stopped = False
        self._next_sample = 0.0
        self._unsupported_until = {}
        self._wallboxes = {}
        self._sample = {"result": "not_sampled"}

    def stop(self):
        self._stopped = True
        if self._running is not None:
            self._running.cancel()

    def snapshot(self):
        return copy.deepcopy({"revision": 2, "sampling_interval_seconds": SAMPLE_INTERVAL_SECONDS,
                              "optional_reads": self._sample, "wallboxes": self._wallboxes,
                              "legacy_app_sources": "not_probed_session_not_verified",
                              "firmware_sources": "generic_service_found_wallbox_target_not_verified_not_probed",
                              "wallbox_reset": "not_verified_no_control_exposed"})

    def observe_wallbox(self, data, api):
        history = self.api.history
        if self._stopped or not history.enabled or not data.get("configuration_read_ok", True):
            return
        if not isinstance(data.get("configuration"), (dict, list)) or not data["configuration"]:
            return
        sn = data.get("wallbox_serial")
        wallbox = api._find_wallbox_data(data.get("configuration"), sn)
        if not sn or not wallbox:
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
        if (self._stopped or not history.enabled or self._running is not None
                or self._clock() < self._next_sample):
            return
        # A diagnostic timer must not restart a rejected authentication flow.
        if getattr(self.api, "_authentication_error", None) is not None:
            self._sample = {**self._sample, "result": "authentication_paused"}
            return
        self._running = asyncio.current_task()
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
            history.record("bridge", event="portal_observation_sample", result="request_failed",
                           error_type=type(err).__name__, http_status=getattr(err, "status", None))
        finally:
            self._running = None
            for row in self._sample.get("wallbox_readbacks", []):
                for source in row["sources"].values():
                    if source.get("result") == "collecting":
                        source["result"] = "interrupted"
                        self._sample["wallbox_reads_result"] = "interrupted"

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
        rows, detail_budget = [], _MAX_DETAILS
        for site_id, scope in scopes.items():
            row = {**previous.get(site_id, {}), **scope, "site_id": site_id,
                   "devices": inventories[site_id], "devices_observed_at": _stamp()}
            rows.append(row)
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
            if not isinstance(faults, list):
                row["faults_result"] = "unexpected_schema"
                continue  # Raw payload is in API history; do not clear a previous fault list.
            row.update(faults=faults, faults_observed_at=_stamp(), faults_result="received",
                       fault_details=[], faults_http_status=200)
            related = {_serial(device["sn"]) for device in scope["wallboxes"] + scope["inverters"]}
            seen = set()
            for fault in faults:
                if not isinstance(fault, dict) or detail_budget == 0:
                    continue
                sn, code = fault.get("sysSn"), fault.get("errorCode")
                if (_serial(sn) not in related or type(code) not in (str, int)
                        or not str(code) or (sn, code) in seen):
                    continue
                seen.add((sn, code))
                detail_budget -= 1
                detail = {"sysSn": sn, "errorCode": code, "attempted_at": _stamp()}
                try:
                    detail["response"] = await self.api._async_get(f"/internal/v1/sites/{site_id}/fault",
                        params={"sysSn": sn, "errorCode": code}, step="diagnostic fault detail", supplemental=True)
                    detail["result"] = "received"
                except Exception as err:
                    detail.update(result="request_failed", http_status=getattr(err, "status", None))
                    if detail["http_status"] == 429:
                        raise
                row["fault_details"].append(detail)
        self._sample = {"attempted_at": attempt, "completed_at": _stamp(),
                        "result": ("received" if all(row.get("faults_result") == "received" for row in rows)
                                   else "partial") if scopes else "no_unique_site",
                        "sites": rows, "interpretation": "site_fault_context_not_wallbox_status",
                        "wallbox_readbacks": self._sample.get("wallbox_readbacks", [])}
        self.api.history.record("bridge", event="portal_observation_sample", result=self._sample["result"],
                                matched_sites=len(scopes), detail_requests=_MAX_DETAILS - detail_budget)

    async def _sample_wallboxes(self):
        """Read the charger's H5-backed resources; do not activate any settings."""
        bindings = self.bindings()
        if len(bindings) > _MAX_WALLBOXES:
            self._sample["wallbox_reads_result"] = "too_many_wallboxes"
            return
        previous = {row["sn"]: row for row in self._sample.get("wallbox_readbacks", [])}
        rows = self._sample["wallbox_readbacks"] = []
        end = self._today()
        energy_params = {"startDate": (end - timedelta(days=6)).isoformat(),
                         "endDate": end.isoformat(), "dimension": "DAY"}
        sources = (
            ("details", "", None, "diagnostic wallbox details"),
            ("charge_strategy", "/charge-strategy", None, "diagnostic wallbox charge strategy"),
            ("advanced_strategy", "/advanced-strategy", None, "diagnostic wallbox advanced strategy"),
            ("energy_seven_days", "/energy", energy_params, "diagnostic wallbox energy"),
        )
        for sn in sorted(bindings):
            if not isinstance(sn, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", sn):
                self._sample["wallbox_reads_result"] = "invalid_wallbox_identifier"
                return
            old_sources = previous.get(sn, {}).get("sources", {})
            row = {"sn": sn, "sources": copy.deepcopy(old_sources)}
            rows.append(row)
            for key, suffix, params, step in sources:
                observation = row["sources"].setdefault(key, {})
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
