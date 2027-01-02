"""Explicit portal nickname control; HA device names and identities stay local."""
from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from .api import AuthenticationError, PortalConnectionError
from .const import DOMAIN
from .discovery import coordinators
from .entity import AlphaESSWallboxEntity


async def async_setup_entry(hass, entry, async_add_entities):
    for coordinator in coordinators(hass.data[DOMAIN][entry.entry_id]):
        async_add_entities([AlphaESSPortalNameText(coordinator, entry)])


class AlphaESSPortalNameText(AlphaESSWallboxEntity, TextEntity):
    """Set the shared AlphaESS name only after an explicit text.set_value call."""

    _attr_name = 'Portalname ändern'
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = 'mdi:rename-outline'
    _attr_mode = TextMode.TEXT
    _attr_native_min = 1
    _attr_native_max = 32

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, 'portal_name_edit')
        self._portal_name_entry = entry

    @property
    def available(self):
        return (super().available and self.settings_generation in {'g1T', 'g2T'}
                and not getattr(self.coordinator.api, '_binding_missing', False))

    @property
    def native_value(self):
        value = getattr(self.coordinator, 'portal_name', None)
        # HA validates the reported text state against the same length limits.
        # Never let unexpected legacy portal metadata break state publication.
        if (isinstance(value, str) and 1 <= len(value) <= 32
                and all(c.isprintable() for c in value) and len(value.encode('utf-16-le')) <= 64):
            return value
        return None

    @property
    def extra_state_attributes(self):
        result = getattr(self.coordinator.api, 'portal_name_result', {})
        return {'Übertragung': result.get('state', 'Keine Umbenennung erfasst'),
                'Vom Portal angenommen': result.get('accepted'),
                'Name zurückgelesen': result.get('verified', False),
                'Hinweis': 'Ändert den Namen im AlphaESS-Portal. Lokale HA-Gerätenamen und Entitäts-IDs bleiben erhalten.'}

    async def async_set_value(self, value):
        try:
            confirmed = await self.coordinator.api.async_rename_wallbox(value)
        except (AuthenticationError, PortalConnectionError, ValueError) as err:
            self.coordinator.async_update_listeners()
            result = getattr(self.coordinator.api, 'portal_name_result', {})
            message = ('Das Portal hat die Umbenennung angenommen, der neue Name ist noch nicht bestätigt'
                       if result.get('accepted') else 'Der Portalname wurde nicht bestätigt')
            raise HomeAssistantError(message) from err
        self.coordinator.portal_name = confirmed
        self.coordinator.portal_name_observed = True
        entry = self._portal_name_entry
        serial = self.coordinator.api._wallbox_serial
        boxes = entry.data.get('wallboxes', {})
        if serial in boxes:
            self.hass.config_entries.async_update_entry(entry, data={**entry.data,
                'wallboxes': {**boxes, serial: {**boxes[serial], 'portal_name': confirmed}}})
        self.coordinator.async_update_listeners()
