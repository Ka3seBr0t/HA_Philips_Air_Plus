"""Humidifier platform for Philips Air+ (HU series, D-code shadow).

  on/off            D03102  0/1
  target humidity   D03128  30..70 % in steps of 5
  current humidity  D03125  %
  mode              D0310C  0=auto, 17=sleep, 19=medium, 65=high

The mode doubles as the output level: these devices have no separate fan speed.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import D_HUMIDITY, D_HUMIDITY_TARGET, D_MODE, D_POWER, DOMAIN
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity
from .models import get_profile, is_classic_purifier

_MIN, _MAX, _STEP = 30, 70, 5


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        PhilipsAirplusHumidifier(c)
        for c in store["coordinators"].values()
        if not is_classic_purifier(c.device_info) and get_profile(c.device_info).humidifier
    )


class PhilipsAirplusHumidifier(AirplusEntity, HumidifierEntity):
    """A Philips HU-series humidifier."""

    _attr_name = None  # use the device name
    _attr_device_class = HumidifierDeviceClass.HUMIDIFIER
    _attr_supported_features = HumidifierEntityFeature.MODES
    _attr_min_humidity = _MIN
    _attr_max_humidity = _MAX
    _attr_target_humidity_step = _STEP

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._profile = get_profile(coordinator.device_info)
        self._attr_unique_id = f"{coordinator.device_id}_humidifier"
        self._attr_translation_key = self._profile.translation_key
        self._attr_available_modes = list(self._profile.presets)

    @property
    def is_on(self) -> bool:
        return self._int(D_POWER) == 1

    @property
    def current_humidity(self) -> int | None:
        return self._int(D_HUMIDITY)

    @property
    def target_humidity(self) -> int | None:
        return self._int(D_HUMIDITY_TARGET)

    @property
    def mode(self) -> str | None:
        return self._profile.preset_for_mode(self._int(D_MODE))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired({D_POWER: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired({D_POWER: 0})

    async def async_set_humidity(self, humidity: int) -> None:
        target = max(_MIN, min(_MAX, int(humidity / _STEP + 0.5) * _STEP))
        await self.coordinator.async_set_desired({D_HUMIDITY_TARGET: target})

    async def async_set_mode(self, mode: str) -> None:
        await self.coordinator.async_set_desired(
            {D_POWER: 1, D_MODE: self._profile.presets[mode]}
        )
