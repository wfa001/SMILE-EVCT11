"""One portal login, independent wallbox coordinators and shared inverter writes."""
from __future__ import annotations

from .api import AlphaESSPortalApi, PortalConnectionError


class WallboxHistory:
    def __init__(self, history, wallbox, inverter):
        self._history, self.wallbox, self.inverter = history, wallbox, inverter
        history.add_identifier(wallbox)
        history.add_identifier(inverter)

    def record(self, stream, **event):
        self._history.record(stream, **{**event, 'wallbox_serial': self.wallbox,
                                       'system_serial': self.inverter})

    def __getattr__(self, name):
        return getattr(self._history, name)


class BoundPortalApi(AlphaESSPortalApi):
    """Keep the existing per-wallbox API while sharing the account session."""
    def __init__(self, hass, config, parent, binding, history, write_lock):
        super().__init__(hass, config)
        self._account_parent = parent
        self._binding_missing = binding.get('missing', False)
        self.history = WallboxHistory(history, self._wallbox_serial, self._system_serial)
        self._settings_write_lock = write_lock

    async def _async_token(self):
        token = await self._account_parent._async_token()
        self._token = token
        self._api_url = self._account_parent._api_url
        return token

    def _reject_authentication(self, step, status):
        # Valid login but forbidden access to a replaced inverter is not a
        # bad-password signal. Do not poison the account session on HTTP 403.
        if status == 403:
            return PortalConnectionError(status, step)
        return self._account_parent._reject_authentication(step, status)

    async def _async_get(self, path, *, params=None, step, supplemental=False):
        if self._binding_missing:
            raise PortalConnectionError(step='wallbox assignment unavailable')
        result = await super()._async_get(path, params=params, step=step, supplemental=supplemental)
        if step in {'wallbox configuration', 'wallbox control settings',
                    'wallbox settings', 'time period settings'}:
            box = self._find_wallbox_data(result, self._wallbox_serial)
            if not box or box.get('sn') != self._wallbox_serial:
                raise PortalConnectionError(step='wallbox assignment changed')
        return result
