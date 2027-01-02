"""Guarded wallbox controls for AlphaESS Wallbox Bridge."""
# ---------------------------------------------------------------------------
# Community-Build fuer https://www.storion4you.de/
# G2T-Erweiterung fuer SMILE-G3-EVCT11/S: Kavino
# Basierend auf dem Ausgangsprojekt wfa001/SMILE-EVCT11.
# Details und Attribution: siehe NOTICE.md im Paket.
# ---------------------------------------------------------------------------
from __future__ import annotations

from datetime import timedelta
import time

from homeassistant.const import EntityCategory

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import AuthenticationError, PortalConnectionError, WallboxCommandUnconfirmed
from .discovery import coordinators
from .const import DOMAIN
from .coordinator import AlphaESSWallboxCoordinator
from .entity import AlphaESSWallboxEntity
from .control_feedback import control_reason


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    for coordinator in coordinators(hass.data[DOMAIN][entry.entry_id]):
        async_add_entities(
            [
                AlphaESSWallboxControlButton(coordinator, entry, "START"),
                AlphaESSWallboxControlButton(coordinator, entry, "STOP"),
                AlphaESSAdvancedDiagnosticsButton(coordinator, entry),
                AlphaESSModelCatalogButton(coordinator, entry),
            ]
        )

class AlphaESSWallboxControlButton(AlphaESSWallboxEntity, ButtonEntity):
    """Expose a wallbox control only when the live state permits it."""

    def __init__(
        self, coordinator: AlphaESSWallboxCoordinator, entry: ConfigEntry, control: str
    ) -> None:
        super().__init__(coordinator, entry, control.lower())
        self._control = control
        self._attr_name = "Laden starten" if control == "START" else "Laden stoppen"

    @property
    def extra_state_attributes(self):
        status = (self.coordinator.data or {}).get('wallbox_status')
        return {'Bedienhinweis': control_reason(
            self._control, self.settings_generation, self.settings,
            status.get('status') if isinstance(status, dict) else None,
            self.coordinator.last_update_success)}

    @property
    def available(self) -> bool:
        if not super().available or not self.coordinator.data:
            return False
        # G2T START/STOP is only effective in Manual mode.  Do not present
        # an actionable button in schedule or Plug-and-Play mode.
        if self.settings_generation == "g2T" and self.settings.get("chargeStrategy") != 0:
            return False
        status_data = self.coordinator.data.get("wallbox_status") or {}
        status = status_data.get("status") if isinstance(status_data, dict) else None
        allowed = (
            {"PendingStart", "ChargingStopped", "CharingStopped"}
            if self._control == "START"
            else {"Charging", "WaitingForChargingPile"}
        )
        return status in allowed

    async def async_press(self) -> None:
        try:
            await self.coordinator.api.async_control_wallbox(self._control)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        except AuthenticationError as err:
            raise HomeAssistantError(
                "Die Anmeldung oder Sitzung im AlphaESS-Portal wurde abgelehnt."
            ) from err
        except WallboxCommandUnconfirmed as err:
            raise HomeAssistantError(
                "Das AlphaESS-Portal hat den Wallbox-Befehl nicht bestätigt. "
                "Prüfe den aktuellen Ladestatus vor einem erneuten Versuch."
            ) from err
        except PortalConnectionError as err:
            if err.step == "wallbox control":
                raise HomeAssistantError(
                    f"Das AlphaESS-Portal hat den Wallbox-Befehl abgelehnt (HTTP {err.status})."
                ) from err
            raise HomeAssistantError(
                "Die Prüfung über das AlphaESS-Portal ist fehlgeschlagen. "
                "Der Wallbox-Befehl wurde nicht gesendet."
            ) from err
        await self.coordinator.async_request_refresh()


class AlphaESSModelCatalogButton(AlphaESSWallboxEntity, ButtonEntity):
    """Explicit diagnostic lookup, separate from discovery or installation."""

    _attr_name = 'Modellkompatibilität diagnostisch prüfen'
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = 'mdi:clipboard-search-outline'

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, 'model_catalog_check')

    async def async_press(self):
        observer = getattr(self.coordinator, 'portal_observer', None)
        if observer is None:
            raise HomeAssistantError('Die Hintergrunddiagnose ist noch nicht bereit.')
        result = await observer.async_check_models(self.coordinator.api._wallbox_serial,
                                                   self.coordinator.api._system_serial)
        if result != 'received':
            messages = {
                'paused': 'Die Diagnoseaufzeichnung muss aktiv und die Portal-Anmeldung verfügbar sein.',
                'wait_for_diagnostic_pause': 'Eine Diagnoseabfrage läuft oder das Portal hat eine Abfragepause angefordert. Bitte später erneut versuchen.',
                'hourly_limit': 'Die Modellprüfung wurde für diese Zuordnung bereits versucht. Frühestens nach einer Stunde erneut prüfen.',
                'invalid_binding': 'Die Wallbox-/Wechselrichterzuordnung ist nicht eindeutig prüfbar.',
            }
            raise HomeAssistantError(messages.get(result,
                'Die Modellprüfung konnte nicht bestätigt werden. Einzelheiten stehen in der erweiterten Diagnose.'))
        persistent_notification.async_create(self.hass,
            'Die Modellkatalog-Antwort wurde für die erweiterte Diagnose gespeichert. '
            'Sie ändert keine Zuordnung und gibt keine zusätzlichen Steuerfunktionen frei.',
            title='AlphaESS-Modellprüfung',
            notification_id=f'{DOMAIN}_model_catalog_{self.coordinator.api._wallbox_serial}')


class AlphaESSAdvancedDiagnosticsButton(AlphaESSWallboxEntity, ButtonEntity):
    """Temporarily allow a sanitized extended snapshot in HA diagnostics."""

    _attr_name = "Erweiterte API-Diagnose freigeben"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:file-search-outline"

    def __init__(self, coordinator: AlphaESSWallboxCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry, "advanced_diagnostics")
        self._notification_id = f"{DOMAIN}_advanced_diagnostics_{entry.entry_id}"

    async def async_press(self) -> None:
        self.coordinator._advanced_diagnostics_until = time.monotonic() + 300
        expires = dt_util.now() + timedelta(minutes=5)
        persistent_notification.async_create(
            self.hass,
            f"Einmaliger ZIP-Download bis **{expires:%H:%M:%S} Uhr**. Der normale Diagnosedownload "
            "enthält während der Freigabe den ZIP-Link im Feld `advanced_archive_download`.",
            title="Erweiterte API-Diagnose freigegeben",
            notification_id=self._notification_id,
        )
