"""Switch platform for Philips Air+.

CONFIG-category switches, depending on the model (see models.py):
  * beep           D03130  100=on / 0=off  (key-tone on button press)
  * timer          D03110  on writes 2 (1 h), off writes 0; any value but 0 = on
  * child/pet lock D03103    1=on / 0=off
  * model settings from ModelProfile.setting_switches, e.g. on the CX7550
      temperature_color    D03104  100=on / 0=off
      standby_temperature  D03133    1=on / 0=off
  * settings that any model may report, see REPORTED_SETTINGS in models.py

and, as a normal control, quick dry (D03139) on humidifiers that report it.

The duration is set in number.py. The remaining minutes (D03211) are read-only and
shown by a sensor.
"""
from __future__ import annotations

from functools import partial

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    BEEP_OFF,
    BEEP_ON,
    D_BEEP,
    D_ERROR,
    D_LOCK,
    D_QUICK_DRY,
    D_TIMER_ACT,
    DOMAIN,
    MANUFACTURER,
    MODEL_CX3550,
    TIMER_OFF,
    TIMER_ON,
)
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity, async_add_when_reported
from .models import REPORTED_SETTINGS, get_profile, is_classic_purifier
from .purifier import async_add_child_lock, purifier_switches


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if is_classic_purifier(coordinator.device_info):
            async_add_entities(purifier_switches(coordinator))
            async_add_child_lock(entry, coordinator, async_add_entities)
            continue
        profile = get_profile(coordinator.device_info)
        entities: list[SwitchEntity] = [PhilipsAirplusBeepSwitch(coordinator)]
        if profile.timer:
            entities.append(PhilipsAirplusTimerSwitch(coordinator))
        if profile.lock_key and profile.lock_if_reported:
            async_add_when_reported(
                entry,
                coordinator,
                async_add_entities,
                {
                    profile.lock_if_reported: partial(
                        PhilipsAirplusLockSwitch, coordinator, profile.lock_key
                    )
                },
            )
        elif profile.lock_key:
            entities.append(PhilipsAirplusLockSwitch(coordinator, profile.lock_key))
        entities.extend(
            PhilipsAirplusSettingSwitch(coordinator, *setting)
            for setting in profile.setting_switches
        )
        async_add_entities(entities)
        known = {code for _, code, _, _ in profile.setting_switches}
        reported = {
            setting[1]: partial(PhilipsAirplusSettingSwitch, coordinator, *setting)
            for setting in REPORTED_SETTINGS
            if setting[1] not in known
        }
        if profile.humidifier:
            reported[D_QUICK_DRY] = partial(PhilipsAirplusQuickDrySwitch, coordinator)
        async_add_when_reported(entry, coordinator, async_add_entities, reported)


class _AirplusSwitch(CoordinatorEntity, SwitchEntity):
    """Common base: availability + device info derived from the coordinator."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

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

    def _rep(self) -> dict:
        return self.coordinator.data or {}

    def _int(self, code: str, default: int = 0) -> int:
        try:
            return int(self._rep().get(code, default))
        except (TypeError, ValueError):
            return default


class PhilipsAirplusBeepSwitch(_AirplusSwitch):
    """Key-tone on/off (D03130)."""

    _attr_translation_key = "beep"

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_beep"

    @property
    def is_on(self) -> bool:
        return self._int(D_BEEP) == BEEP_ON

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_BEEP: BEEP_ON})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_BEEP: BEEP_OFF})


class PhilipsAirplusTimerSwitch(_AirplusSwitch):
    """Auto-off timer on/off (D03110)."""

    _attr_translation_key = "timer"

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_timer"

    @property
    def is_on(self) -> bool:
        # The number entity can set other durations than the 1 h this switch writes.
        return self._int(D_TIMER_ACT) != TIMER_OFF

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_TIMER_ACT: TIMER_ON})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_TIMER_ACT: TIMER_OFF})


class PhilipsAirplusLockSwitch(_AirplusSwitch):
    """Child lock, called pet lock on the AC3360 (D03103)."""

    def __init__(self, coordinator: PhilipsAirplusCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def is_on(self) -> bool:
        return self._int(D_LOCK) == 1

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_LOCK: 1})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_LOCK: 0})


class PhilipsAirplusQuickDrySwitch(AirplusEntity, SwitchEntity):
    """Dry the wick now (D03139). Possible only with the device on and the tank empty."""

    _attr_translation_key = "quick_dry"

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._profile = get_profile(coordinator.device_info)
        self._attr_unique_id = f"{coordinator.device_id}_quick_dry"

    @property
    def is_on(self) -> bool | None:
        value = self._int(D_QUICK_DRY)
        return None if value is None else value == 1

    async def async_turn_on(self, **kwargs) -> None:
        self._require_on()
        if not self._profile.quick_dry_ready(self._int(D_ERROR) or 0):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="quick_dry_needs_empty_tank"
            )
        await self.coordinator.async_set_desired({D_QUICK_DRY: 1})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({D_QUICK_DRY: 0})


class PhilipsAirplusSettingSwitch(_AirplusSwitch):
    """A model setting with one value for on and one for off (ModelProfile.setting_switches)."""

    def __init__(
        self, coordinator: PhilipsAirplusCoordinator, key: str, code: str, on: int, off: int
    ) -> None:
        super().__init__(coordinator)
        self._code, self._on, self._off = code, on, off
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def is_on(self) -> bool:
        return self._int(self._code, self._off) == self._on

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({self._code: self._on})

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_desired({self._code: self._off})
