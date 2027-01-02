"""Set up AlphaESS Portal Bridge."""
# ---------------------------------------------------------------------------
# Community-Build fuer https://www.storion4you.de/
# G2T-Erweiterung fuer SMILE-G3-EVCT11/S: Kavino
# Basierend auf dem Ausgangsprojekt wfa001/SMILE-EVCT11.
# Details und Attribution: siehe README.md im Paket.
# ---------------------------------------------------------------------------
from __future__ import annotations

import asyncio
from pathlib import Path
import logging

from datetime import timedelta

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryNotReady
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.util import dt as dt_util

from .api import AlphaESSPortalApi, AuthenticationError, PortalConnectionError
from .account import BoundPortalApi
from .discovery import discover, merge_bindings, coordinators, resolve_assignments, exclude_owned
from .api_history import ApiHistory, diagnostic_build, purge_expired_archives, remove_archive
from .const import (
    CONF_PASSWORD,
    CONF_RECORD_API_HISTORY,
    CONF_SYSTEM_SERIAL,
    CONF_USERNAME,
    CONF_WALLBOX_SERIAL,
    CONF_UPDATE_INTERVAL,
    DEFAULT_G2T_UPDATE_INTERVAL_SECONDS,
    DEFAULT_UPDATE_INTERVAL_SECONDS,
    DOMAIN,
    UPDATE_INTERVAL_OPTIONS,
)
from .coordinator import AlphaESSWallboxCoordinator
from .diagnostics_archive import DiagnosticsArchiveView, DiagnosticsDownloadView
from .portal_observations import PortalObservations, SAMPLE_CHECK_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.TIME,
    Platform.TEXT,
]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate older config entries to the current integration version."""
    if entry.version > 3:
        return False

    if entry.version == 1:
        # Version 2 adds G2T support and an optional wallbox serial in the
        # config flow, but the persisted v1 data schema remains valid.
        # Therefore no user data has to be changed; only the entry version
        # needs to be advanced so Home Assistant can load it.
        hass.config_entries.async_update_entry(entry, version=2)

    if entry.version < 3:
        hass.config_entries.async_update_entry(entry, version=3)

    return True


async def async_setup(hass: HomeAssistant, config: dict[str, object]) -> bool:
    """Register profile images and the advanced diagnostics download."""
    hass.http.register_view(DiagnosticsArchiveView(hass))
    hass.http.register_view(DiagnosticsDownloadView(hass))

    async def prune_history(_now=None) -> None:
        await hass.async_add_executor_job(purge_expired_archives, hass.config.path(".storage"))

    await prune_history()
    async_track_time_interval(hass, prune_history, timedelta(hours=1))
    image_dir = Path(__file__).parent
    download_card_url = f"/api/{DOMAIN}/frontend/diagnostics-download.js"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                download_card_url, str(image_dir / "diagnostics-download.js"), cache_headers=False,
            ),
            StaticPathConfig(
                f"/api/{DOMAIN}/profiles/g1t.png",
                str(image_dir / "g1t.png"),
                cache_headers=True,
            ),
            StaticPathConfig(
                f"/api/{DOMAIN}/profiles/g2t.png",
                str(image_dir / "g2t.png"),
                cache_headers=True,
            ),
        ]
    )
    try:
        from .dashboard import DashboardExportView

        add_extra_js_url(hass, download_card_url)
        hass.http.register_view(DashboardExportView(hass))
    except Exception:
        _LOGGER.exception("Dashboard export unavailable; wallbox setup continues")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Discover the account before validating a possibly replaced inverter."""
    parent = AlphaESSPortalApi(hass, dict(entry.data))
    history = ApiHistory(
        hass, entry.entry_id, entry.options.get(CONF_RECORD_API_HISTORY, True),
        tuple(entry.data.get(k, "") for k in (CONF_SYSTEM_SERIAL, CONF_WALLBOX_SERIAL, CONF_USERNAME)),
        entry.data[CONF_PASSWORD], build=await hass.async_add_executor_job(diagnostic_build))
    parent.history = history
    history.record("bridge", event="recording_started")
    boxes = {}
    try:
        if entry.data.get("manual_setup"):
            found = {sn: {k: v for k, v in row.items() if k != "missing"}
                     for sn, row in entry.data.get("wallboxes", {}).items()}
            ambiguous = {}
        else:
            result = resolve_assignments(await discover(parent), entry.data.get('assignment_overrides', {}))
            found, ambiguous = result['found'], result['ambiguous']
        bindings = merge_bindings(entry.data, found)
        bindings = exclude_owned(bindings, hass.config_entries.async_entries(DOMAIN), entry.entry_id)
        if not bindings:
            raise ValueError('no_wallboxes')
        notification_id = f"{DOMAIN}_{entry.entry_id}_discovery"
        if ambiguous:
            persistent_notification.async_create(hass,
                "AlphaESS: Eine Wallbox-Zuordnung ist unklar. Bitte die Integration neu konfigurieren.",
                notification_id=notification_id)
        else:
            persistent_notification.async_dismiss(hass, notification_id)
        locks = {}
        for sn, binding in bindings.items():
            config = {**entry.data, CONF_SYSTEM_SERIAL: binding['system_serial'], CONF_WALLBOX_SERIAL: sn}
            history.add_identifier(sn)
            history.add_identifier(binding['system_serial'])
            history.record('bridge', event='wallbox_assignment', wallbox_serial=sn,
                           system_serial=binding['system_serial'], missing=binding.get('missing', False),
                           source='manual' if entry.data.get('manual_setup') else 'account_devices')
            api = BoundPortalApi(hass, config, parent, binding, history,
                                 locks.setdefault(binding['system_serial'], asyncio.Lock()))
            co = AlphaESSWallboxCoordinator(hass, api,
                update_interval_seconds=entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_SECONDS))
            co.identity_prefix = binding['identity']
            co.portal_name = binding.get('portal_name')
            co.portal_name_observed = 'portal_name' in binding
            co.device_name = ("AlphaESS Wallbox" if binding['identity'] != sn
                              else f"AlphaESS Wallbox {sn[-6:]}")
            boxes[sn] = co
            try:
                if binding.get('missing'):
                    raise ConfigEntryNotReady('Wallbox not currently discovered')
                await co.async_config_entry_first_refresh()
            except ConfigEntryNotReady:
                # Preserve entities/history during a temporary device outage.
                profile = binding.get('profile')
                box = {'sn': sn, 'model': binding.get('model', 'AlphaESS Wallbox')}
                if profile in ('g1T', 'g2T'):
                    box[profile] = {}
                co.data = {'wallbox_serial': sn, 'configuration': {'evCharger': [box]}}
                co.last_update_success = False
            profile = api.wallbox_generation(co.data) or binding.get('profile')
            co.entity_profile = profile
            if profile:
                binding['profile'] = profile
            _cleanup_old_entities(hass, entry, co.identity_prefix, profile)
        root = next(iter(boxes.values()))
        root.account_coordinators = boxes
        root.account_api = parent
        hass.config_entries.async_update_entry(entry,
            data={**entry.data, 'wallboxes': bindings}, title='AlphaESS Wallbox Bridge')
        hass.data.setdefault(DOMAIN, {})[entry.entry_id] = root
        def observations_changed():
            for co in boxes.values():
                co.async_update_listeners()

        observer = PortalObservations(parent, lambda: {
            sn: co.api._system_serial for sn, co in boxes.items() if not co.api._binding_missing},
            today=lambda: dt_util.now().date(), on_change=observations_changed)
        for co in boxes.values():
            co.portal_observer = observer
            if co.last_update_success:
                try:
                    observer.observe_wallbox(co.data or {}, co.api)
                except Exception:
                    history.record("bridge", event="portal_field_observation_failed")
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        for sn, co in boxes.items():
            if not bindings[sn].get('missing'):
                co.start_live_polling()
        entry.async_on_unload(async_track_time_interval(hass, history.async_flush, timedelta(seconds=10)))
        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, history.async_close))

        async def rediscover(_now):
            try:
                name_revisions = {sn: getattr(co.api, '_portal_name_write_revision', 0)
                                  for sn, co in boxes.items()}
                result = resolve_assignments(await discover(parent), entry.data.get('assignment_overrides', {}))
                new = exclude_owned(merge_bindings(entry.data, result['found']),
                                    hass.config_entries.async_entries(DOMAIN), entry.entry_id)
                for sn, co in boxes.items():
                    if sn in new and (profile := co.api.wallbox_generation(co.data)):
                        new[sn]['profile'] = profile
                    if sn in new and name_revisions[sn] != getattr(co.api, '_portal_name_write_revision', 0):
                        # A scan begun before/during an explicit rename must
                        # not overwrite the subsequently verified cloud name.
                        latest = entry.data.get('wallboxes', {}).get(sn, {})
                        new[sn].pop('portal_name', None)
                        if 'portal_name' in latest:
                            new[sn]['portal_name'] = latest['portal_name']
                # Preserve explicit resolutions unless the API contradicts them.
                for sn in result['ambiguous']:
                    if sn in new:
                        new[sn]['missing'] = True
                if new != entry.data.get('wallboxes'):
                    # Portal nicknames are metadata, not a new device identity.
                    old = entry.data.get('wallboxes', {})
                    structural = lambda rows: {sn: {key: value for key, value in row.items()
                        if key != 'portal_name'} for sn, row in rows.items()}
                    assignment_changed = structural(new) != structural(old)
                    hass.config_entries.async_update_entry(entry, data={**entry.data, 'wallboxes': new})
                    if assignment_changed:
                        await hass.config_entries.async_reload(entry.entry_id)
                    else:
                        for sn, co in boxes.items():
                            co.portal_name = new[sn].get('portal_name')
                            co.portal_name_observed = 'portal_name' in new[sn]
                            co.async_update_listeners()
                if result['ambiguous']:
                    persistent_notification.async_create(hass,
                        "AlphaESS: Zuordnung unklar. Bitte neu konfigurieren.",
                        notification_id=notification_id)
                else:
                    persistent_notification.async_dismiss(hass, notification_id)
            except (AuthenticationError, PortalConnectionError, ValueError):
                # A failed/partial inventory must never delete or reassign a box.
                history.record('bridge', event='account_discovery_failed')
        if not entry.data.get('manual_setup'):
            entry.async_on_unload(async_track_time_interval(hass, rediscover, timedelta(minutes=5)))
        try:
            from .dashboard import async_setup_dashboard
            await async_setup_dashboard(hass, entry, root)
        except Exception:
            _LOGGER.exception("Managed dashboard unavailable; wallbox integration remains active")
        entry.async_on_unload(observer.stop)
        entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, lambda _event: observer.stop()))
        entry.async_on_unload(async_call_later(hass, 15, observer.async_sample))
        entry.async_on_unload(async_track_time_interval(
            hass, observer.async_sample, timedelta(seconds=SAMPLE_CHECK_INTERVAL_SECONDS)))
        return True
    except Exception as err:
        for co in boxes.values():
            co.stop_followup_refresh()
            co.stop_live_polling()
        await history.async_close()
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if isinstance(err, AuthenticationError):
            raise ConfigEntryAuthFailed("AlphaESS-Anmeldung abgelehnt; Zugangsdaten prüfen.") from err
        if isinstance(err, (PortalConnectionError, ValueError)):
            raise ConfigEntryNotReady("AlphaESS-Gerätezuordnung nicht verfügbar; bei Unklarheiten neu konfigurieren.") from err
        raise


def _cleanup_old_entities(hass, entry, system_serial, generation):
    # 0.5.3 changes the two user-facing yes/no values from generic binary
    # sensors (rendered as Ein/Aus) to normal sensors (Ja/Nein). Remove the
    # obsolete registry entries so Home Assistant does not leave unavailable
    # duplicates behind after the upgrade.
    entity_registry = er.async_get(hass)
    for unique_id in (
        f"{system_serial}_vehicle_connected",
        f"{system_serial}_gun_locked",
    ):
        old_entity_id = entity_registry.async_get_entity_id(
            Platform.BINARY_SENSOR, DOMAIN, unique_id
        )
        if old_entity_id:
            entity_registry.async_remove(old_entity_id)

    # 0.5.4 promotes Hausstrom-Einstellung from a read-only sensor to a
    # writable number entity. Remove the former sensor registry entry first.
    old_household_entity_id = entity_registry.async_get_entity_id(
        Platform.SENSOR, DOMAIN, f"{system_serial}_household_current"
    )
    if old_household_entity_id:
        entity_registry.async_remove(old_household_entity_id)

    # 0.5.11 promotes the two app-only diagnostic flags to writable switches.
    # Remove their former binary-sensor registry entries so Home Assistant
    # does not keep unavailable duplicates after the upgrade.
    for unique_id in (
        f"{system_serial}_installer_control_allowed",
        f"{system_serial}_gun_line_self_lock_enabled",
    ):
        old_entity_id = entity_registry.async_get_entity_id(
            Platform.BINARY_SENSOR, DOMAIN, unique_id
        )
        if old_entity_id:
            entity_registry.async_remove(old_entity_id)

    # 0.5.5 hides the portal's Power Share diagnostics for this G2T model.
    # The EVCT11/S reports availability=HIDDEN_NOT_SUPPORTED and
    # powerShareRole=STANDALONE, so these values do not represent a usable
    # feature on the installed single-wallbox setup. Remove stale registry
    # entries from earlier test builds.
    for platform, unique_id in (
        (Platform.SENSOR, f"{system_serial}_power_share_role"),
        (Platform.BINARY_SENSOR, f"{system_serial}_power_share_enabled"),
    ):
        old_entity_id = entity_registry.async_get_entity_id(platform, DOMAIN, unique_id)
        if old_entity_id:
            entity_registry.async_remove(old_entity_id)

    # These report-backed sensors were removed because AlphaESS reports can
    # lag well behind live charging. Clear their registry entries so upgrades
    # do not leave permanently unavailable entities behind.
    for unique_id in (
        f"{system_serial}_today_report_energy",
        f"{system_serial}_latest_charge_report",
    ):
        old_entity_id = entity_registry.async_get_entity_id(
            Platform.SENSOR, DOMAIN, unique_id
        )
        if old_entity_id:
            entity_registry.async_remove(old_entity_id)

    if generation == "g1T":
        # The portal does not report session energy for this profile.
        for key in ("last_energy", "last_completed_energy"):
            old_entity_id = entity_registry.async_get_entity_id(
                Platform.SENSOR, DOMAIN, f"{system_serial}_{key}"
            )
            if old_entity_id and (row := entity_registry.async_get(old_entity_id)):
                if row.config_entry_id == entry.entry_id:
                    entity_registry.async_remove(old_entity_id)



async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the portal session."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        try:
            from .dashboard import async_unload_dashboard

            async_unload_dashboard(hass, entry.entry_id)
        except Exception:
            _LOGGER.exception("Managed dashboard cleanup failed")
        coordinator = hass.data[DOMAIN].pop(entry.entry_id, None)
        if coordinator is not None:
            for co in coordinators(coordinator):
                co.stop_followup_refresh()
                co.stop_live_polling()
            await coordinator.api.history.async_close()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove local diagnostics when the user deletes the Bridge entry."""
    try:
        await hass.async_add_executor_job(remove_archive, hass.config.path(".storage"), entry.entry_id)
    except OSError:
        _LOGGER.warning("Could not remove local AlphaESS API diagnostics history")
