"""Shared entities and helpers for AlphaESS Wallbox Bridge."""
# ---------------------------------------------------------------------------
# Community-Build fuer https://www.storion4you.de/
# G2T-Erweiterung fuer SMILE-G3-EVCT11/S: Kavino
# Basierend auf dem Ausgangsprojekt wfa001/SMILE-EVCT11.
# Details und Attribution: siehe NOTICE.md im Paket.
# ---------------------------------------------------------------------------
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SYSTEM_SERIAL, DOMAIN
from .schedule import schedule_supported, strategy_supported
from .coordinator import AlphaESSWallboxCoordinator

G1_MODES = {
    "Langsamladung": 1,
    "Schonladung / Standardleistung": 2,
    "Schnellladung": 3,
    "Kundenspezifische Ladeleistung": 4,
}
G2_MODES = {
    "Langsamladung": 1,
    "Schonladung / Standardleistung": 2,
    "Schnellladung": 3,
    "Kundenspezifische Ladeleistung": 4,
}
STRATEGIES = {
    "Manuell": 0,
    "Zeitgesteuertes Aufladen": 1,
    "Plug and Play": 2,
}
PHASES = {"1-phasig": 1, "2-phasig": 2, "3-phasig": 3}

STATUS_NAMES = {
    "NotInsertedGun": "Nicht angeschlossen",
    "PendingStart": "Bereit",
    "Charging": "Lädt",
    "ChargingStopped": "Laden gestoppt",
    "CharingStopped": "Laden gestoppt",
    "InsufficientPower": "Unzureichende Leistung",
    "WaitingForChargingPile": "Warten auf Antwort des E-Autos",
    "Disconnected": "Verbindung getrennt",
    "Error": "Allgemeiner Fehler",
    "Fault": "Störung",
    "Upgrading": "Softwareaktualisierung läuft",
}


def wallbox_object(coordinator: AlphaESSWallboxCoordinator) -> dict[str, Any]:
    data = coordinator.data or {}
    configuration = data.get("configuration") or {}
    serial = data.get("wallbox_serial")
    return coordinator.api._find_wallbox_data(configuration, serial)


def settings_object(coordinator: AlphaESSWallboxCoordinator) -> tuple[str | None, dict[str, Any]]:
    wallbox = wallbox_object(coordinator)
    if isinstance(wallbox.get("g2T"), dict):
        return "g2T", wallbox["g2T"]
    if isinstance(wallbox.get("g1T"), dict):
        return "g1T", wallbox["g1T"]
    return None, {}


def wallbox_communication_missing(coordinator: AlphaESSWallboxCoordinator) -> bool:
    """Match the portal's shared G1T/G2T missing-status indication.

    A real_status source denotes a successfully received live response. Never
    infer this from a failed request, an unsupported endpoint, system fallback
    or power=0. Require two fresh responses to filter brief status gaps.
    """
    data = coordinator.data or {}
    status = data.get("wallbox_status")
    generation, _settings = settings_object(coordinator)
    return (
        generation in ("g1T", "g2T")
        and data.get("wallbox_status_source") == "real_status"
        and isinstance(status, dict)
        and status.get("status") in (None, "")
        and coordinator.api.missing_live_status_replies >= 2
    )


def time_period(coordinator: AlphaESSWallboxCoordinator, index: int) -> dict[str, Any]:
    generation, settings = settings_object(coordinator)
    if not schedule_supported(generation, settings):
        return {}
    periods = settings.get("timePeriods")
    if not isinstance(periods, list) or index < 0 or index >= len(periods):
        return {}
    period = periods[index]
    if not isinstance(period, dict):
        return {}
    # G1T exposes only the two observed time periods. Never manufacture fields.
    if generation == "g1T" and not all(
        isinstance(period.get(key), str) for key in ("startTime", "endTime")
    ):
        return {}
    return period

def scheduled_charging_selected(coordinator: AlphaESSWallboxCoordinator) -> bool:
    """Whether either generation explicitly reports schedule strategy 1.

    Missing G1T chargeStrategy is *unknown*, never inferred from UI similarity.
    This only reports portal configuration, not physical timer execution.
    """
    generation, settings = settings_object(coordinator)
    return schedule_supported(generation, settings) and settings.get("chargeStrategy") == 1


def time_period_selected(coordinator: AlphaESSWallboxCoordinator, index: int) -> bool | None:
    """Whether a configured time period is enabled in scheduled mode.

    Other strategies retain the saved periods so switching back to scheduled
    charging does not destroy the user's previous time configuration.
    """
    generation, settings = settings_object(coordinator)
    if not schedule_supported(generation, settings):
        return None
    if generation == "g1T" and not strategy_supported(generation, settings):
        return None
    return (
        settings.get("chargeStrategy") == 1
        and time_period(coordinator, index).get("isEnable") is True
    )


def time_period_status(coordinator: AlphaESSWallboxCoordinator, index: int) -> str:
    """Describe stored schedule activation without claiming physical execution."""
    generation, settings = settings_object(coordinator)
    if generation not in {"g1T", "g2T"}:
        return "Nicht verfügbar"

    period = time_period(coordinator, index)
    if not period:
        return "Nicht verfügbar"
    enabled = period.get("isEnable")
    if not isinstance(enabled, bool):
        return "Unbekannt (Aktivierungsstatus fehlt)"

    if not enabled:
        return "Deaktiviert (Zeiten bleiben gespeichert)"

    strategy = settings.get("chargeStrategy")
    if generation == "g1T" and strategy not in {0, 1, 2}:
        return "G1T: Zeitfenster vorhanden, Aktivierungsstrategie unbekannt"
    if strategy == 1:
        return "Im Zeitplan aktiviert (laut Portal)"
    if strategy in {0, 2}:
        return "Gespeichert, aber Zeitsteuerung nicht ausgewählt"
    return "Unbekannt (Ladeeinstellung fehlt)"


class AlphaESSWallboxEntity(CoordinatorEntity[AlphaESSWallboxCoordinator]):
    """Base entity for the AlphaESS wallbox."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AlphaESSWallboxCoordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        system_serial = getattr(coordinator, "identity_prefix", None) or entry.data[CONF_SYSTEM_SERIAL]
        self._attr_unique_id = f"{system_serial}_{key}"
        self._system_serial = system_serial

    @property
    def device_info(self) -> DeviceInfo:
        """Use the model reported by the portal, retaining the device identity."""
        wallbox = self.wallbox
        model = wallbox.get("model")
        if not isinstance(model, str) or not model.strip():
            model = "AlphaESS Wallbox"
        info = DeviceInfo(
            identifiers={(DOMAIN, self._system_serial)},
            name=getattr(self.coordinator, "device_name", "AlphaESS Wallbox"),
            manufacturer="AlphaESS",
            model=model.strip(),
        )
        for source, target in (("softwareVersion", "sw_version"), ("hardwareVersion", "hw_version")):
            value = wallbox.get(source)
            if isinstance(value, str) and value.strip():
                info[target] = value.strip()
        return info

    @property
    def wallbox(self) -> dict[str, Any]:
        return wallbox_object(self.coordinator)

    @property
    def settings_generation(self) -> str | None:
        return settings_object(self.coordinator)[0]

    @property
    def settings(self) -> dict[str, Any]:
        return settings_object(self.coordinator)[1]

