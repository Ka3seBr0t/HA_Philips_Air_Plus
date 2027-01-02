"""Shared entity helpers for Philips Air+."""
from __future__ import annotations

from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL_CX3550
from .coordinator import PhilipsAirplusCoordinator


class AirplusEntity(CoordinatorEntity):
    """Common base: availability + device info derived from the coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self.coordinator = coordinator

    @property
    def device_info(self) -> DeviceInfo:
        di = self.coordinator.device_info or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.device_id)},
            name=di.get("name") or di.get("device_alias"),
            manufacturer=MANUFACTURER,
            model=di.get("modelid") or MODEL_CX3550,
            sw_version=di.get("swversion"),
            serial_number=di.get("mac"),
        )

    @property
    def available(self) -> bool:
        return self.coordinator.device_available

    def _require_on(self) -> None:
        """The app locks most controls while the device is off."""
        if self.coordinator.power is False:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="device_off")

    def _int(self, code: str) -> int | None:
        try:
            return int((self.coordinator.data or {}).get(code))
        except (TypeError, ValueError):
            return None


@callback
def async_add_when_reported(
    entry: ConfigEntry,
    coordinator: PhilipsAirplusCoordinator,
    async_add_entities: AddEntitiesCallback,
    factories: dict[str, Callable[[], Entity]],
) -> None:
    """Add each entity once the device reports its shadow code.

    The shadow arrives after platform setup (the connection is opened in the
    background), so checking ``coordinator.data`` only at setup would miss it.
    """
    pending = dict(factories)

    @callback
    def _check() -> None:
        data = coordinator.data or {}
        codes = [code for code in pending if data.get(code) is not None]
        if codes:
            async_add_entities([pending.pop(code)() for code in codes])

    _check()
    entry.async_on_unload(coordinator.async_add_listener(_check))
