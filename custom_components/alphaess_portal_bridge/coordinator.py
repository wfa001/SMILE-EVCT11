"""Data coordinator for AlphaESS Wallbox Bridge."""
# ---------------------------------------------------------------------------
# Community-Build fuer https://www.storion4you.de/
# G2T-Erweiterung fuer SMILE-G3-EVCT11/S: Kavino
# Basierend auf dem Ausgangsprojekt wfa001/SMILE-EVCT11.
# Details und Attribution: siehe NOTICE.md im Paket.
# ---------------------------------------------------------------------------
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AlphaESSPortalApi, AuthenticationError, PortalConnectionError
from .const import (
    CONF_AUTHENTICATION_PAUSED,
    DEFAULT_UPDATE_INTERVAL_SECONDS,
    DOMAIN,
    UPDATE_INTERVAL_OPTIONS,
)

_LOGGER = logging.getLogger(__name__)
_POST_WRITE_READBACK_SECONDS = 3
_G2T_LIVE_INTERVAL_SECONDS = 5
_G2T_LIVE_MAX_BACKOFF_SECONDS = 120


class AlphaESSWallboxCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch the current wallbox state from the AlphaESS customer portal."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: AlphaESSPortalApi,
        update_interval_seconds: int = DEFAULT_UPDATE_INTERVAL_SECONDS,
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=(
                    update_interval_seconds
                    if update_interval_seconds in UPDATE_INTERVAL_OPTIONS
                    else DEFAULT_UPDATE_INTERVAL_SECONDS
                )
            ),
        )
        self.api = api
        self._cancel_followup_refresh: Callable[[], None] | None = None
        self._stopped = False
        self._live_refresh_cancel: Callable[[], None] | None = None
        self._live_refresh_errors = 0
        self._live_refresh_running = False
        self._live_scheduled_delay = None
        self._live_mode = None
        self._live_status_supported: bool | None = None
        self._live_last_duration_ms: int | None = None
        self._full_last_duration_ms: int | None = None
        self._live_success_count = 0
        self._live_failure_count = 0
        self._full_success_count = 0
        self._full_failure_count = 0
        self._live_last_http_status: int | None = None
        self._last_live_success: datetime | None = None
        self._last_status_success: datetime | None = None
        self._last_full_success: datetime | None = None
        self._last_api_error: str | None = None
        self._advanced_diagnostics_until: float = 0.0
        self._full_consecutive_errors = 0
        self._live_revision = 0
        self._latest_live_status: dict[str, Any] | None = None
        if feedback := getattr(self.api, "command_feedback", None):
            feedback.set_listener(self._async_command_feedback_changed)
        self.api.set_settings_written_callback(self._schedule_followup_refresh)
        if feedback := getattr(self.api, 'settings_feedback', None):
            feedback.set_listener(self._async_settings_feedback_changed)

    def _async_command_feedback_changed(self) -> None:
        feedback = self.api.command_feedback
        if history := getattr(self.api, "history", None):
            history.record("control", event="charge_command_feedback",
                           result=feedback.state, **feedback.attributes())
        self.async_update_listeners()

    def _async_settings_feedback_changed(self) -> None:
        if history := getattr(self.api, "history", None):
            history.record("control", event="settings_read_back", **self.api.settings_feedback.attributes())
        self.async_update_listeners()

    def _record_selected_status(self, data: dict[str, Any], poll: str) -> None:
        if history := getattr(self.api, "history", None):
            status = data.get("wallbox_status")
            status = status if isinstance(status, dict) else {}
            history.record("bridge", event="selected_status", poll=poll,
                           source=data.get("wallbox_status_source"), status=status.get("status"),
                           power=status.get("power"), settings_read_ok=data.get("configuration_read_ok"))
            if poll == 'full' and (feedback := getattr(self.api, 'settings_feedback', None)):
                detail = {'result': feedback.state, 'fields': feedback.field_results()}
                if detail['fields'] and detail != getattr(self, '_last_settings_field_result', None):
                    self._last_settings_field_result = detail
                    history.record('control', event='settings_field_read_back', **detail)
            if observer := getattr(self, "portal_observer", None):
                try:
                    observer.observe_wallbox(data, self.api, poll_context={
                        'poll': poll, 'live_error_count': self._live_refresh_errors,
                        'live_scheduled_delay_seconds': self._live_scheduled_delay,
                        'regular_poll_with_live_backoff_scheduled': poll == 'full' and self._live_refresh_errors > 0
                            and (self._live_scheduled_delay or 0) > _G2T_LIVE_INTERVAL_SECONDS})
                except Exception:
                    # Optional field research must never break status updates.
                    history.record("bridge", event="portal_field_observation_failed")

    @property
    def api_connection_status(self) -> str:
        """Connection to the AlphaESS portal, not the physical wallbox."""
        now = datetime.now(timezone.utc)
        full_age = ((now - self._last_full_success).total_seconds()
                    if self._last_full_success else float("inf"))
        live_age = ((now - self._last_live_success).total_seconds()
                    if self._last_live_success else float("inf"))
        status_stamp = getattr(self, '_last_status_success', None)
        status_age = (now - status_stamp).total_seconds() if status_stamp else float('inf')
        full_limit = max(90, 3 * self.update_interval.total_seconds())
        live_expected = self._live_status_supported is True
        full_ok = full_age <= full_limit
        live_ok = live_expected and live_age <= 25
        status_limit = 25 if live_expected else full_limit
        status_ok = 0 <= status_age <= status_limit
        if not full_ok and not live_ok and not status_ok:
            return "Getrennt"
        if (not full_ok or self._full_consecutive_errors
                or self._live_refresh_errors
                or (live_expected and not live_ok)):
            return "Gestört"
        return "Verbunden"

    def start_live_polling(self) -> None:
        """Start a separate read-only five-second cycle for both generations."""
        if self._stopped or self._live_refresh_cancel is not None or getattr(self, "_live_refresh_running", False):
            return
        if AlphaESSPortalApi.wallbox_generation(self.data) not in ("g1T", "g2T"):
            return
        if self._live_status_supported is False:
            return
        if (self.data or {}).get("wallbox_serial") in self.api._live_status_unavailable_serials:
            self._live_status_supported = False
            return
        if not (self.data or {}).get("wallbox_serial"):
            return
        self._schedule_live_refresh(_G2T_LIVE_INTERVAL_SECONDS)

    def _set_live_mode(self, mode: str) -> None:
        if getattr(self, "_live_mode", None) != mode:
            self._live_mode = mode
            if history := getattr(self.api, "history", None):
                history.record("bridge", event="live_polling_mode", mode=mode,
                               delay_seconds=getattr(self, "_live_scheduled_delay", None),
                               http_status=getattr(self, "_live_last_http_status", None))

    def _schedule_live_refresh(self, interval: int) -> None:
        if not self._stopped:
            self._live_scheduled_delay = interval
            self._set_live_mode("backoff" if interval > _G2T_LIVE_INTERVAL_SECONDS else "normal")
            self._live_refresh_cancel = async_call_later(
                self.hass, interval, self._async_live_refresh
            )

    async def _async_live_refresh(self, _now: Any) -> None:
        """Notify existing live sensor entities without resetting 30s polling.

        async_set_updated_data() would reschedule the regular coordinator poll;
        notify listeners explicitly so configuration and reports remain on
        their own slower cycle.
        """
        self._live_refresh_cancel = None
        if self._stopped:
            return
        self._live_refresh_running = True
        self._live_scheduled_delay = None
        delay = _G2T_LIVE_INTERVAL_SECONDS
        started = time.monotonic()
        try:
            serial = (self.data or {}).get("wallbox_serial")
            if not serial:
                return
            status = await self.api.async_get_live_status(serial)
            if not isinstance(status, dict):
                # Invalid JSON shapes are read failures, not evidence of a
                # wallbox communication interruption or an unsupported route.
                raise PortalConnectionError(step="wallbox status payload")
            # The portal uses the same missing-status rule for G1T and G2T.
            # Successful object replies, including counters only or {}, must
            # replace stale values and keep polling to detect reconnection.
            # G1T HTTP 404 fallback is handled separately below.
            self._live_status_supported = True
            self._live_success_count += 1
            self._last_live_success = datetime.now(timezone.utc)
            self._live_last_http_status = None
            if not self._stopped:
                self._last_status_success = self._last_live_success
                self._latest_live_status = status
                self._live_revision += 1
                self.data = {
                    **(self.data or {}),
                    "wallbox_status": status,
                    "wallbox_status_source": "real_status",
                }
                self._live_refresh_errors = 0
                if getattr(self.api, "history", None):
                    self._record_selected_status(self.data, "live")
                self.async_update_listeners()
        except AuthenticationError as err:
            self._live_failure_count += 1
            self.async_set_update_error(self._authentication_failed(err))
            if self.config_entry:
                self.config_entry.async_start_reauth(self.hass)
            return
        except PortalConnectionError as err:
            self._live_failure_count += 1
            status_code = getattr(err, "status", None)
            self._live_last_http_status = status_code if type(status_code) is int and 100 <= status_code <= 599 else None
            # A G1T 409/code 6026 is temporary "network is busy", even after
            # thousands of successful reads. Only 404 disables this route.
            if AlphaESSPortalApi.wallbox_generation(self.data) == "g1T" and status_code == 404:
                self._live_status_supported = False
                self.api._live_status_unavailable_serials.add(serial)
                self._set_live_mode("unsupported")
                _LOGGER.warning("G1T fast live-status unavailable; using regular refresh only")
                return
            self._live_refresh_errors += 1
            self._last_api_error = f"Live-Status: {err.step} (HTTP {getattr(err, 'status', None)})"
            if not self._stopped:
                self.async_update_listeners()
            if getattr(err, "status", None) in (401, 403, 429):
                delay = _G2T_LIVE_MAX_BACKOFF_SECONDS
            else:
                delay = min(
                    _G2T_LIVE_MAX_BACKOFF_SECONDS,
                    _G2T_LIVE_INTERVAL_SECONDS * (2 ** min(self._live_refresh_errors, 5)),
                )
            _LOGGER.warning(
                "AlphaESS fast live-status update failed during %s (status %s); retry in %ss",
                err.step, getattr(err, "status", "auth"), delay,
            )
        finally:
            self._live_refresh_running = False
            self._live_last_duration_ms = min(round((time.monotonic() - started) * 1000), 600000)
            if not self._stopped and self._live_status_supported is not False:
                self._schedule_live_refresh(delay)

    def stop_live_polling(self) -> None:
        """Stop fast polling on integration unload."""
        if self._live_refresh_cancel is not None:
            self._live_refresh_cancel()
            self._live_refresh_cancel = None
        self._live_scheduled_delay = None
        self._set_live_mode("stopped")

    def _authentication_failed(self, err: AuthenticationError) -> ConfigEntryAuthFailed:
        """Stop both extra polling timers and request explicit reauthentication."""
        self.stop_followup_refresh()
        self.stop_live_polling()
        if self.config_entry and not self.config_entry.data.get(CONF_AUTHENTICATION_PAUSED):
            # Keep the pause over reloads/restarts. Otherwise the old password
            # would be submitted again as soon as a new API instance is made.
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_AUTHENTICATION_PAUSED: True},
            )
        self._last_api_error = f"Authentication: {err.step} (HTTP {err.status})"
        return ConfigEntryAuthFailed(
            "AlphaESS sign-in rejected; automatic attempts stopped. "
            "Wait for any portal lockout to expire, then update your credentials."
        )

    def _schedule_followup_refresh(self) -> None:
        """Read back accepted settings after portal propagation, without waiting.

        Multiple rapid PATCH responses reset a single timer, so an update burst
        triggers only one additional refresh. This is a portal read-back, not
        confirmation of a physical current or phase change.
        """
        if self._stopped:
            return
        if self._cancel_followup_refresh is not None:
            self._cancel_followup_refresh()
        self._cancel_followup_refresh = async_call_later(
            self.hass, _POST_WRITE_READBACK_SECONDS, self._async_followup_refresh
        )

    async def _async_followup_refresh(self, _now: Any) -> None:
        self._cancel_followup_refresh = None
        if not self._stopped:
            await self.async_request_refresh()
            feedback = getattr(self.api, "command_feedback", None)
            if feedback and feedback.state == "Vom Portal angenommen":
                self._schedule_followup_refresh()

    def stop_followup_refresh(self) -> None:
        """Prevent scheduled API traffic after the config entry is unloaded."""
        self._stopped = True
        self.api.set_settings_written_callback(None)
        if feedback := getattr(self.api, "command_feedback", None):
            feedback.close()
        if feedback := getattr(self.api, 'settings_feedback', None):
            feedback.set_listener(None)
        if self._cancel_followup_refresh is not None:
            self._cancel_followup_refresh()
            self._cancel_followup_refresh = None

    async def _async_update_data(self) -> dict[str, Any]:
        revision = self._live_revision
        feedback = getattr(self.api, 'settings_feedback', None)
        write_revision = feedback.revision if feedback else None
        started = time.monotonic()
        try:
            refreshed = await self.api.async_get_wallbox_data()
            # A completed fast poll during the slower configuration fetch wins.
            if self._live_revision != revision and self._latest_live_status is not None:
                refreshed = {
                    **refreshed,
                    "wallbox_status": self._latest_live_status,
                    "wallbox_status_source": "real_status",
                }
            elif (not self._stopped and isinstance(refreshed.get('wallbox_status'), dict)
                    and refreshed.get('wallbox_status_source') in {'real_status', 'system'}):
                # Track status replies separately from successful settings reads.
                self._last_status_success = datetime.now(timezone.utc)
            if refreshed.get('configuration_read_ok', True):
                self._full_success_count += 1
                self._last_full_success = datetime.now(timezone.utc)
                self._full_consecutive_errors = 0
                if feedback is not None and not self._stopped:
                    wallbox = self.api._find_wallbox_data(
                        refreshed.get('configuration'), refreshed.get('wallbox_serial'))
                    previous = feedback.state
                    feedback.observe(wallbox, write_revision)
                    if getattr(self.api, "history", None) and feedback.state != previous:
                        self.api.history.record("control", event="settings_read_back", **feedback.attributes())
            else:
                # A successful system/live reply cannot refresh failed settings.
                self._full_failure_count += 1
                self._full_consecutive_errors += 1
            if getattr(self.api, "history", None):
                self._record_selected_status(refreshed, "full")
            return refreshed
        except AuthenticationError as err:
            self._full_failure_count += 1
            self._full_consecutive_errors += 1
            raise self._authentication_failed(err) from err
        except PortalConnectionError as err:
            self._full_failure_count += 1
            self._full_consecutive_errors += 1
            self._last_api_error = f"Konfiguration: {err.step} (HTTP {getattr(err, 'status', None)})"
            _LOGGER.warning(
                "AlphaESS wallbox refresh failed during %s with status %s",
                err.step,
                getattr(err, "status", "authorization"),
            )
            raise UpdateFailed(f"AlphaESS wallbox refresh failed during {err.step}") from err
        finally:
            self._full_last_duration_ms = min(round((time.monotonic() - started) * 1000), 600000)
