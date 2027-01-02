"""Number platform for Philips Air+: auto-off timer duration in hours.

The device stores the duration in D03110 as hours + 1 (2 = 1 h .. 13 = 12 h), 0 is
off. On the CX3120 and AMF765, 1 is 30 minutes. Writing it also starts the timer. The remaining minutes (D03211) are read-only
and shown by a sensor.
"""
from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    D_TIMER_ACT,
    DOMAIN,
    MANUFACTURER,
    MODEL_CX3550,
    TIMER_CODE_OFFSET,
    TIMER_HOURS_MAX,
    TIMER_HOURS_MIN,
    TIMER_OFF,
    UNIT_TIMER_HOURS,
)
from .coordinator import PhilipsAirplusCoordinator
from .models import get_profile, is_classic_purifier


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        info = coordinator.device_info
        if is_classic_purifier(info) or not get_profile(info).timer:
            continue
        async_add_entities([PhilipsAirplusTimerNumber(coordinator)])


class PhilipsAirplusTimerNumber(CoordinatorEntity, NumberEntity):
    """Auto-off timer duration in hours (D03110; 0 = off, 1..12h)."""

    _attr_has_entity_name = True
    _attr_translation_key = "timer_hours"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UNIT_TIMER_HOURS
    _attr_native_min_value = TIMER_HOURS_MIN
    _attr_native_max_value = TIMER_HOURS_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.device_id}_timer_hours"
        self._half_hour = get_profile(coordinator.device_info).timer_half_hour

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

    @property
    def native_value(self) -> float | None:
        rep = self.coordinator.data or {}
        try:
            code = int(rep.get(D_TIMER_ACT))
        except (TypeError, ValueError):
            return None
        if code == 1 and self._half_hour:
            return 0.5
        # Elsewhere code 1 is not valid (a CX3550 changes it to 2), so below 2 means off.
        return 0 if code < 2 else code - TIMER_CODE_OFFSET

    async def async_set_native_value(self, value: float) -> None:
        hours = int(round(value))
        code = TIMER_OFF if hours < 1 else hours + TIMER_CODE_OFFSET
        if self._half_hour and 0 < value < 1:
            code = 1  # otherwise a scene that restores 0.5 h would switch the timer off
        await self.coordinator.async_set_desired({D_TIMER_ACT: code})
