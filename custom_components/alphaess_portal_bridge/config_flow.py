"""Config flow for AlphaESS Portal Bridge."""
# ---------------------------------------------------------------------------
# Community-Build fuer https://www.storion4you.de/
# G2T-Erweiterung fuer SMILE-G3-EVCT11/S: Kavino
# Basierend auf dem Ausgangsprojekt wfa001/SMILE-EVCT11.
# Details und Attribution: siehe NOTICE.md im Paket.
# ---------------------------------------------------------------------------
from __future__ import annotations

from typing import Any
import hashlib

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .api import AlphaESSPortalApi, AuthenticationError, PortalConnectionError
from .discovery import discover, merge_bindings, resolve_assignments, exclude_owned, serial
from .const import (
    CONF_AUTHENTICATION_PAUSED,
    CONF_PASSWORD,
    CONF_RECORD_API_HISTORY,
    CONF_SHOW_DASHBOARD,
    CONF_SYSTEM_SERIAL,
    CONF_UPDATE_INTERVAL,
    CONF_USERNAME,
    CONF_WALLBOX_SERIAL,
    DEFAULT_G2T_UPDATE_INTERVAL_SECONDS,
    DEFAULT_UPDATE_INTERVAL_SECONDS,
    DOMAIN,
    UPDATE_INTERVAL_OPTIONS,
    UPDATE_INTERVAL_STEP_SECONDS,
)


class AlphaESSPortalBridgeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up the bridge through the current AlphaESS portal session API."""

    VERSION = 3

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> AlphaESSPortalBridgeOptionsFlow:
        """Return the editable integration options."""
        return AlphaESSPortalBridgeOptionsFlow()

    async def async_step_user(self, user_input=None):
        self._mode, self._target = 'user', None
        return await self._credentials('user', user_input)

    async def async_step_reconfigure(self, user_input=None):
        self._mode, self._target = 'reconfigure', self._get_reconfigure_entry()
        return await self._credentials('reconfigure', user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        self._mode, self._target = 'reauth', self._get_reauth_entry()
        return await self._credentials('reauth_confirm', user_input)

    async def _credentials(self, step, user_input):
        errors = {}
        target = self._target
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            if target is None and any(e.entry_id != getattr(target, 'entry_id', None)
                   and e.data.get(CONF_USERNAME, '').strip().casefold() == username.casefold()
                   for e in self._async_current_entries()):
                return self.async_abort(reason='already_configured')
            self._pending = {**(dict(target.data) if target else {}),
                             CONF_USERNAME: username, CONF_PASSWORD: user_input[CONF_PASSWORD],
                             CONF_AUTHENTICATION_PAUSED: False,
                             'manual_setup': user_input.get('manual_setup', False)}
            if self._pending['manual_setup']:
                return await self.async_step_manual()
            try:
                api = AlphaESSPortalApi(self.hass, self._pending)
                self._inventory = await discover(api)
                self._overrides = dict(self._pending.get('assignment_overrides', {}))
                return await self._assign_or_finish()
            except AuthenticationError as err:
                errors['base'] = 'login_paused' if err.status in (409, 429) else 'invalid_auth'
            except PortalConnectionError:
                errors['base'] = 'cannot_connect'
            except ValueError:
                errors['base'] = 'discovery_failed'
        fields = {
            vol.Required(CONF_USERNAME, **({'default': target.data[CONF_USERNAME]} if target else {})): str,
            vol.Required(CONF_PASSWORD): str,
            vol.Optional('manual_setup', default=False): BooleanSelector(),
        }
        return self.async_show_form(step_id=step, data_schema=vol.Schema(fields), errors=errors)

    async def _assign_or_finish(self):
        result = resolve_assignments(self._inventory, self._overrides)
        if result['ambiguous']:
            self._choosing = next(iter(result['ambiguous']))
            self._choices = result['ambiguous'][self._choosing]
            return await self.async_step_assignment()
        self._found = result['found']
        if not self._found:
            raise ValueError('no_wallboxes')
        try:
            bindings = merge_bindings(self._pending, self._found)
        except ValueError as err:
            if str(err) == 'legacy_choice_required':
                return await self.async_step_legacy_wallbox()
            raise
        return await self._finish(bindings)

    async def async_step_assignment(self, user_input=None):
        if user_input is not None:
            choice = user_input[CONF_SYSTEM_SERIAL]
            if choice in self._choices:
                self._overrides[self._choosing] = choice
                return await self._assign_or_finish()
        # No possible inverter: let the user return and use the explicit manual fallback.
        if not self._choices:
            return self.async_abort(reason='assignment_unavailable')
        return self.async_show_form(step_id='assignment',
            data_schema=vol.Schema({vol.Required(CONF_SYSTEM_SERIAL): vol.In(self._choices)}),
            description_placeholders={'wallbox': self._choosing})

    async def async_step_legacy_wallbox(self, user_input=None):
        if user_input is not None and user_input[CONF_WALLBOX_SERIAL] in self._found:
            return await self._finish(merge_bindings(self._pending, self._found,
                legacy_choice=user_input[CONF_WALLBOX_SERIAL]))
        return self.async_show_form(step_id='legacy_wallbox', data_schema=vol.Schema({
            vol.Required(CONF_WALLBOX_SERIAL): vol.In(sorted(self._found))}))

    async def async_step_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            inverter, box = serial(user_input[CONF_SYSTEM_SERIAL]), serial(user_input[CONF_WALLBOX_SERIAL])
            if not inverter or not box:
                errors['base'] = 'discovery_failed'
            else:
                candidate = {**self._pending, CONF_SYSTEM_SERIAL: inverter, CONF_WALLBOX_SERIAL: box}
                try:
                    api = AlphaESSPortalApi(self.hass, candidate)
                    document = await api._async_get(f'/internal/v1/ess/{inverter}', step='manual assignment')
                    wallbox = api._find_wallbox_data(document, box)
                    if wallbox.get('sn') != box:
                        raise ValueError('wallbox_not_found')
                    self._pending = candidate
                    self._overrides = {}
                    return await self._finish(merge_bindings(candidate if self._target else {}, {
                        box: {'system_serial': inverter, 'model': wallbox.get('model', 'AlphaESS Wallbox')}}))
                except AuthenticationError as err:
                    errors['base'] = 'login_paused' if err.status in (409, 429) else 'invalid_auth'
                except PortalConnectionError:
                    errors['base'] = 'cannot_connect'
                except ValueError:
                    errors['base'] = 'discovery_failed'
        return self.async_show_form(step_id='manual', errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_SYSTEM_SERIAL): str, vol.Required(CONF_WALLBOX_SERIAL): str}))

    async def _finish(self, bindings):
        target = self._target
        bindings = exclude_owned(bindings, self._async_current_entries(), getattr(target, 'entry_id', None))
        if not bindings:
            return self.async_abort(reason='already_configured')
        updates = {**self._pending, 'wallboxes': bindings,
                   'assignment_overrides': self._overrides}
        if target:
            # Entry id and legacy identity prefixes stay unchanged, even after inverter replacement.
            self.hass.config_entries.async_update_entry(target, data=updates, title='AlphaESS Wallbox Bridge')
            await self.hass.config_entries.async_reload(target.entry_id)
            return self.async_abort(reason='reauth_successful' if self._mode == 'reauth' else 'reconfigure_successful')
        account_id = hashlib.sha256(updates[CONF_USERNAME].casefold().encode()).hexdigest()
        await self.async_set_unique_id(account_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title='AlphaESS Wallbox Bridge', data=updates)


def _default_update_interval(hass: Any, entry: config_entries.ConfigEntry) -> int:
    """Choose the model-specific default when no interval has been saved."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    generation = AlphaESSPortalApi.wallbox_generation(
        getattr(coordinator, "data", None)
    )
    return DEFAULT_UPDATE_INTERVAL_SECONDS


class AlphaESSPortalBridgeOptionsFlow(config_entries.OptionsFlowWithReload):
    """Configure the refresh interval and dashboard visibility."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_interval = self.config_entry.options.get(CONF_UPDATE_INTERVAL)
        if current_interval not in UPDATE_INTERVAL_OPTIONS:
            current_interval = _default_update_interval(self.hass, self.config_entry)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_UPDATE_INTERVAL,
                        default=current_interval,
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=min(UPDATE_INTERVAL_OPTIONS),
                            max=max(UPDATE_INTERVAL_OPTIONS),
                            step=UPDATE_INTERVAL_STEP_SECONDS,
                            unit_of_measurement="s",
                            mode=NumberSelectorMode.BOX,
                        )
                    ),
                    vol.Required(
                        CONF_SHOW_DASHBOARD,
                        default=self.config_entry.options.get(CONF_SHOW_DASHBOARD, True),
                    ): BooleanSelector(),
                    vol.Required(
                        CONF_RECORD_API_HISTORY,
                        default=self.config_entry.options.get(CONF_RECORD_API_HISTORY, True),
                    ): BooleanSelector(),
                }
            ),
        )
