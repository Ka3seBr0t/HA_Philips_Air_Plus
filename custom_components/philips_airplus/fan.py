"""Fan platform for Philips Air+.

Maps the verified D-code shadow state to a Home Assistant fan entity:

  on/off          D03102   power flag 0/1
  speed 1/2/3     D0310C   fan level (written to D0310D as well, which can lag behind)
  preset_mode     D0310C   17=sleep, 130=natural (reported as -126)
  oscillate       D0320F   write 90=on / 0=off, reported as 23040 / 0

Speeds 1/2/3 are a percentage in HA, sleep and natural are preset modes. Setting a
percentage writes the level to D0310D and D0310C, which ends the preset. Setting a
preset writes D0310C and turns the device on, but leaves D0310D alone.

The list above is the CX3550. The CX7550 and AC purifiers with D-codes select both
speeds and presets through D0310C alone. Heaters and
unknown models only get on/off. models.py holds the values per model.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    D_MODE,
    D_OSCILLATE,
    D_POWER,
    D_SPEED,
    MANUFACTURER,
    MODEL_CX3550,
    OSC_OFF,
)
from .coordinator import PhilipsAirplusCoordinator
from .models import get_profile, is_classic_purifier
from .purifier import PurifierFan

# Manual speed level <-> HA percentage (speed_count=3 -> [33, 67, 100]).
_LEVEL_TO_PCT = {1: 33, 2: 67, 3: 100}


def _pct_to_level(pct: int) -> int:
    if pct <= 0:
        return 0
    return max(1, round(pct / 100 * 3))  # a low percentage must not switch the fan off


def _norm_mode(v) -> int | None:
    """D0310C can be reported as a signed byte (130 as -126); make it unsigned."""
    try:
        return int(v) & 0xFF
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for c in store["coordinators"].values():
        if is_classic_purifier(c.device_info):
            entities.append(PurifierFan(c))
        elif not get_profile(c.device_info).humidifier:  # those get a humidifier entity
            entities.append(PhilipsAirplusFan(c))
    async_add_entities(entities)


class PhilipsAirplusFan(CoordinatorEntity, FanEntity):
    """A Philips Air+ fan or D-code air purifier."""

    _attr_has_entity_name = True
    _attr_name = None  # use the device name

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._profile = profile = get_profile(coordinator.device_info)
        self._attr_unique_id = f"{coordinator.device_id}_fan"
        # Localizes the preset_mode display, see strings.json.
        self._attr_translation_key = profile.translation_key
        self._attr_supported_features = FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
        if profile.speed_count:
            self._attr_speed_count = profile.speed_count
            self._attr_supported_features |= FanEntityFeature.SET_SPEED
        if profile.presets:
            self._attr_preset_modes = list(profile.presets)
            self._attr_supported_features |= FanEntityFeature.PRESET_MODE
        if profile.oscillation:
            self._attr_supported_features |= FanEntityFeature.OSCILLATE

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

    # ---- state ----
    def _rep(self) -> dict:
        return self.coordinator.data or {}

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.power

    @property
    def percentage(self) -> int | None:
        if not self._profile.speed_count:
            return None
        rep = self._rep()
        if not self.is_on:
            return None if self.is_on is None else 0
        if self._profile.mode_percentages is not None:
            return self._profile.mode_percentages.get(_norm_mode(rep.get(D_MODE)))
        # After switching on, D0310D can stay 0 while D0310C already holds the level.
        # In a preset, D0310C holds no level, and D0310D 0 then means "not known".
        mode = _norm_mode(rep.get(D_MODE))
        return _LEVEL_TO_PCT.get(mode if mode in _LEVEL_TO_PCT else _norm_mode(rep.get(D_SPEED)))

    @property
    def preset_mode(self) -> str | None:
        return self._profile.preset_for_mode(_norm_mode(self._rep().get(D_MODE)))

    @property
    def oscillating(self) -> bool:
        try:
            return int(self._rep().get(D_OSCILLATE, 0)) != 0
        except (TypeError, ValueError):
            return False

    # ---- commands ----
    async def _async_set_mode(self, desired: dict) -> None:
        """Send a speed or preset and make sure that the device is on."""
        if self._profile.power_with_mode:
            desired = {**desired, D_POWER: 1}
        else:
            await self.coordinator.async_ensure_on()
        await self.coordinator.async_set_desired(desired)

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
        elif percentage is not None and self._profile.speed_count:
            await self.async_set_percentage(percentage)
        else:
            await self.coordinator.async_set_desired({D_POWER: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_desired({D_POWER: 0})

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage <= 0:
            await self.async_turn_off()
            return
        if self._profile.mode_percentages is not None:
            await self._async_set_mode({D_MODE: self._profile.mode_for_percentage(percentage)})
            return
        level = _pct_to_level(percentage)
        await self._async_set_mode({D_SPEED: level, D_MODE: level})  # the mode mirrors the level

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode not in self._profile.presets:
            return
        await self._async_set_mode({D_MODE: self._profile.presets[preset_mode]})

    async def async_oscillate(self, oscillating: bool) -> None:
        await self.coordinator.async_set_desired(
            {D_OSCILLATE: self._profile.oscillation if oscillating else OSC_OFF}
        )
