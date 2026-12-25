"""Authenticated diagnostic ZIP downloads."""
from __future__ import annotations

from datetime import datetime
import logging
import time
from zoneinfo import ZoneInfo

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.const import KEY_HASS_USER

from .const import DIAGNOSTICS_ARCHIVE_PATH, DIAGNOSTICS_DOWNLOAD_PATH, DOMAIN
from .diagnostics import async_get_config_entry_diagnostics

_LOGGER = logging.getLogger(__name__)


class DiagnosticsArchiveView(HomeAssistantView):
    """Download an archive from an explicitly released, loaded Bridge entry."""

    url = DIAGNOSTICS_ARCHIVE_PATH + "/{entry_id}"
    name = f"api:{DOMAIN}:diagnostics-archive"
    requires_auth = True
    requires_grant = True
    tracks_progress = False

    def __init__(self, hass):
        self.hass = hass
        self._active: dict[str, dict[str, int]] = {}

    async def get(self, request, entry_id: str):
        if not request[KEY_HASS_USER].is_admin:
            raise web.HTTPForbidden()
        entry = self.hass.config_entries.async_get_entry(entry_id)
        coordinator = self.hass.data.get(DOMAIN, {}).get(entry_id)
        if entry is None or coordinator is None:
            raise web.HTTPNotFound()
        if self.tracks_progress and request.headers.get("X-AlphaESS-Diagnostics-Progress") == "1":
            return web.json_response(self._active.get(entry_id, {"percent": 0}),
                                     headers={"Cache-Control": "no-store"})
        if entry_id in self._active:
            raise web.HTTPConflict(text="Ein Diagnose-Export läuft bereits.")
        grant = None
        grant_coordinator = max(list(getattr(coordinator, 'account_coordinators', {}).values()) or [coordinator],
                                key=lambda child: child._advanced_diagnostics_until)
        if self.requires_grant:
            grant = grant_coordinator._advanced_diagnostics_until
            if grant <= time.monotonic():
                raise web.HTTPForbidden(text="Erweiterte API-Diagnose erneut freigeben.")
            grant_coordinator._advanced_diagnostics_until = 0.0

        progress = self._active[entry_id] = {"percent": 0}
        try:
            return await self._download(request, entry, coordinator, progress)
        except web.HTTPServiceUnavailable:
            if grant is not None and grant_coordinator._advanced_diagnostics_until == 0.0 and grant > time.monotonic():
                grant_coordinator._advanced_diagnostics_until = grant
            raise
        finally:
            del self._active[entry_id]

    async def _download(self, request, entry, coordinator, progress):
        def report(percent: int) -> None:
            progress["percent"] = percent

        stamp = datetime.now(ZoneInfo(self.hass.config.time_zone)).strftime("%Y-%m-%d_%H-%M-%S")
        try:
            summary = await async_get_config_entry_diagnostics(
                self.hass, entry, include_archive_link=False
            )
            summary["home_assistant_version"] = self.hass.config.as_dict().get("version")
            summary["time_zone"] = self.hass.config.time_zone
            if observer := getattr(coordinator, "portal_observer", None):
                # Export cached observations; no extra fault requests during ZIP creation.
                summary["portal_observations"] = observer.snapshot()
            children = list(getattr(coordinator, 'account_coordinators', {}).values()) or [coordinator]
            snapshots = []
            for index, child in enumerate(children):
                data = child.data or {}
                wallbox = child.api._find_wallbox_data(
                    data.get("configuration") or {}, data.get("wallbox_serial"))
                metadata = {key: wallbox.get(key) for key in
                            ("model", "softwareVersion", "hardwareVersion")}
                energy = None
                if wallbox_serial := data.get("wallbox_serial"):
                    energy = await child.api.async_get_site_energy_diagnostics(wallbox_serial)
                snapshots.append({"system": data.get("system"),
                    "configuration": data.get("configuration"),
                    "live_status": data.get("wallbox_status"),
                    "latest_charge_report": data.get("latest_report"),
                    "wallbox_serial": data.get("wallbox_serial"),
                    "wallbox": metadata, "site_energy_seven_days": energy})
                report(3 + int(5 * (index + 1) / len(children)))
            if len(children) == 1:
                summary['wallbox'] = snapshots[0]['wallbox']
                summary['site_energy_seven_days'] = snapshots[0]['site_energy_seven_days']
            snapshot = snapshots[0] if len(children) == 1 else {'wallboxes': snapshots}
            archive = await coordinator.api.history.async_export(summary, snapshot,
                progress=report if self.tracks_progress else None)
        except Exception:
            _LOGGER.warning("Could not prepare the AlphaESS diagnostics archive")
            raise web.HTTPServiceUnavailable() from None

        response = web.StreamResponse(headers={
            "Content-Type": "application/zip",
            "Content-Disposition": f'attachment; filename="alphaess-wallbox-diagnose_{stamp}.zip"',
            "Cache-Control": "no-store",
        })
        try:
            await response.prepare(request)
            while chunk := await self.hass.async_add_executor_job(archive.read, 128 * 1024):
                await response.write(chunk)
            await response.write_eof()
        finally:
            await self.hass.async_add_executor_job(archive.close)
        return response


class DiagnosticsDownloadView(DiagnosticsArchiveView):
    """Dashboard downloads are authorized by the current HA administrator."""

    url = DIAGNOSTICS_DOWNLOAD_PATH + "/{entry_id}"
    name = f"api:{DOMAIN}:diagnostics-download"
    requires_grant = False
    tracks_progress = True
