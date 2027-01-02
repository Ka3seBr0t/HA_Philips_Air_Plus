"""DataUpdateCoordinator for one Philips Air+ device.

DeviceConnection receives the shadow state over MQTT and passes ``reported`` to
``threadsafe_set_data``. Entities read ``coordinator.data``.

Most changes arrive as a push. Changes made on the device itself are not pushed
reliably, so the state is also requested every ``REFRESH_INTERVAL`` seconds.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import D_CONNECT_TYPE, D_POWER, REFRESH_INTERVAL
from .dcode_diff import diff_reported, format_changes

_LOGGER = logging.getLogger(__name__)

# Wait up to 5 s for the device to report that it is on.
_POWER_ON_CHECKS = 50
_POWER_ON_INTERVAL = 0.1


class PhilipsAirplusCoordinator(DataUpdateCoordinator):
    """Holds the latest ``reported`` shadow state for one device."""

    def __init__(self, hass: HomeAssistant, device_id: str, device_info: dict, connection) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"philips_airplus_{device_id}",
            update_interval=timedelta(seconds=REFRESH_INTERVAL),  # on top of the pushes
        )
        self.device_id = device_id
        self.device_info = device_info  # deviceList device_info dict (name, mac, modelid, ...)
        self.connection = connection
        self.connected = False
        self.data: dict = {}

    async def _async_update_data(self) -> dict:
        """Request the current state. The reply arrives later through
        ``threadsafe_set_data``, so return the data we already have."""
        if self.connected:
            self.connection.request_shadow_get()
        return self.data

    @property
    def device_available(self) -> bool:
        """Whether entities should show as available.

        ``connected`` only means that we reached the AWS IoT broker, which also
        works while the device itself is offline (unplugged, no WiFi). The
        shadow's ``ConnectType`` tells whether the device is online. Until the
        first state arrives, the entities follow the broker connection, so they
        do not briefly turn unavailable.
        """
        if not self.connected:
            return False
        if not self.data:
            return True
        return self.data.get(D_CONNECT_TYPE) == "Online"

    # ---- new state (called by DeviceConnection on the HA loop) ----
    def threadsafe_set_data(self, reported: dict) -> None:
        """Set the latest reported state and notify entities. Runs on the HA loop."""
        reported = reported or {}
        if _LOGGER.isEnabledFor(logging.DEBUG):
            model = (self.device_info or {}).get("modelid", "?")
            if not self.data and reported:
                # First snapshot: dump everything once as the baseline for the sweep.
                _LOGGER.debug("D-code snapshot [%s]: %s", model, format_changes(diff_reported({}, reported)))
            else:
                changes = diff_reported(self.data, reported)
                if changes:
                    _LOGGER.debug("D-code change [%s]: %s", model, format_changes(changes))
        self.data = reported
        self.last_update_success = True
        self.async_update_listeners()

    # ---- connection state (called from the paho thread and the HA loop) ----
    def set_connection_state(self, connected: bool, error: str | None = None) -> None:
        """Update availability. Thread-safe, also called from the paho network thread."""
        self.hass.loop.call_soon_threadsafe(self._set_connection_state, connected, error)

    def _set_connection_state(self, connected: bool, error: str | None) -> None:
        changed = self.connected != connected
        self.connected = connected
        if changed:
            if connected:
                _LOGGER.info("Philips Air+ %s: online", self.device_id)
            else:
                _LOGGER.info("Philips Air+ %s: offline (%s)", self.device_id, error or "disconnected")
            self.async_update_listeners()

    @property
    def power(self) -> bool | None:
        """D03102 (classic purifiers: pwr) as on/off, None while it is not reported."""
        data = self.data or {}
        power = data.get(D_POWER)
        try:
            return int(data.get("pwr") if power is None else power) == 1
        except (TypeError, ValueError):
            return None

    # ---- command helpers used by entities ----
    async def async_ensure_on(self, power_on: dict | None = None) -> None:
        """Switch the device on if needed and wait until it reports that.

        An HU5710 ignored the mode when it came with the power code (issue #8). The
        Philips app never combines the two, so the mode has to follow on its own.
        """
        if self.power:
            return
        await self.async_set_desired(power_on or {D_POWER: 1})
        for _ in range(_POWER_ON_CHECKS):
            if self.power:
                return
            await asyncio.sleep(_POWER_ON_INTERVAL)

    async def async_set_desired(self, desired: dict) -> None:
        await self.connection.async_set_desired(desired)