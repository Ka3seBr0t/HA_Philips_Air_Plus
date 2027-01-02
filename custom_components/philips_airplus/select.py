"""Select platform: D-code model settings and classic-purifier settings.

D-code models, depending on the profile (see models.py):
  * display_brightness  D03105  off / low / bright (/ auto)
  * fan_level           D0310C  each manual speed as its own option ("1".."N");
                                shows D0310D, the speed the device runs at
  * display_indicator   D0312A  CX7550: fan speed in manual mode / always temperature
  * lamp                D03135  off / air quality or humidity / ambient, where the scenes
                                (D03137) replace "ambient" if the device reports them
  * auto_priority       D0313E  what the auto mode follows, if the device reports it
"""
from __future__ import annotations

from functools import partial

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    D_AUTO_PRIORITY,
    D_DISPLAY,
    D_INDICATOR,
    D_LAMP,
    D_LAMP_SCENE,
    D_LIGHT,
    D_MODE,
    D_POWER,
    D_SPEED,
    DOMAIN,
)
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity, async_add_when_reported
from .models import LAMP_SCENES, ModelProfile, get_profile, is_classic_purifier
from .purifier import purifier_selects


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if is_classic_purifier(coordinator.device_info):
            async_add_entities(purifier_selects(coordinator))
            continue
        profile = get_profile(coordinator.device_info)
        entities: list[SelectEntity] = []
        if profile.display_options:
            entities.append(PhilipsAirplusDisplayBrightness(coordinator, profile))
        if profile.fan_levels:
            entities.append(PhilipsAirplusFanLevel(coordinator))
        if profile.indicator_options:
            entities.append(PhilipsAirplusDisplayIndicator(coordinator, profile.indicator_options))
        async_add_entities(entities)
        async_add_when_reported(
            entry,
            coordinator,
            async_add_entities,
            {D_AUTO_PRIORITY: partial(PhilipsAirplusAutoPriority, coordinator)},
        )
        if profile.lamp_modes:
            async_add_when_reported(
                entry,
                coordinator,
                async_add_entities,
                {D_LAMP: partial(PhilipsAirplusLamp, coordinator, profile.lamp_modes)},
            )


class PhilipsAirplusDisplayBrightness(AirplusEntity, SelectEntity):
    """Display brightness (D03105)."""

    _attr_translation_key = "display_brightness"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: PhilipsAirplusCoordinator, profile: ModelProfile) -> None:
        super().__init__(coordinator)
        self._codes = profile.display_options
        self._light = profile.display_light
        self._attr_options = list(self._codes)
        self._attr_unique_id = f"{coordinator.device_id}_display_brightness"

    @property
    def current_option(self) -> str | None:
        code = self._int(D_DISPLAY)
        return next((name for name, value in self._codes.items() if value == code), None)

    async def async_select_option(self, option: str) -> None:
        code = self._codes[option]
        desired = {D_LIGHT: code, D_DISPLAY: code} if self._light else {D_DISPLAY: code}
        await self.coordinator.async_set_desired(desired)


class PhilipsAirplusFanLevel(AirplusEntity, SelectEntity):
    """Manual speed as one option per level, easier than the percentage slider on 12 speeds.

    Shows the speed the device reports (D0310D), also while a preset runs. Selecting
    a level writes it the same way the fan entity writes a percentage, which ends
    the preset and turns the device on.
    """

    _attr_translation_key = "fan_level"

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._profile = get_profile(coordinator.device_info)
        self._attr_options = [str(level) for level in range(1, len(self._profile.fan_levels) + 1)]
        self._attr_unique_id = f"{coordinator.device_id}_fan_level"

    @property
    def current_option(self) -> str | None:
        level = self._profile.level_for_code(self._int(D_SPEED))
        return None if level is None else str(level)

    async def async_select_option(self, option: str) -> None:
        code = self._profile.fan_levels[int(option) - 1]
        desired = {D_MODE: code}
        if self._profile.mode_percentages is None:  # CX3550 style: the mode mirrors the level
            desired[D_SPEED] = code
        if self._profile.power_with_mode:
            desired[D_POWER] = 1
        else:
            await self.coordinator.async_ensure_on()
        await self.coordinator.async_set_desired(desired)


class PhilipsAirplusDisplayIndicator(AirplusEntity, SelectEntity):
    """What the display shows (D0312A); CX7550."""

    _attr_translation_key = "display_indicator"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: PhilipsAirplusCoordinator, options: dict[str, int]) -> None:
        super().__init__(coordinator)
        self._codes = options
        self._attr_options = list(options)
        self._attr_unique_id = f"{coordinator.device_id}_display_indicator"

    @property
    def current_option(self) -> str | None:
        code = self._int(D_INDICATOR)
        return next((name for name, value in self._codes.items() if value == code), None)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_desired({D_INDICATOR: self._codes[option]})


class PhilipsAirplusAutoPriority(AirplusEntity, SelectEntity):
    """Whether the auto mode follows the air quality or the humidity (D0313E)."""

    _attr_translation_key = "auto_priority"
    _attr_entity_category = EntityCategory.CONFIG
    _codes = {"air_quality": 1, "humidity": 2}
    _attr_options = list(_codes)

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_auto_priority"

    @property
    def current_option(self) -> str | None:
        code = self._int(D_AUTO_PRIORITY)
        return next((name for name, value in self._codes.items() if value == code), None)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_desired({D_AUTO_PRIORITY: self._codes[option]})


class PhilipsAirplusLamp(AirplusEntity, SelectEntity):
    """Lamp mode (D03135) and ambient scene (D03137) in one select, as in the app.

    Both codes go out together. On an AC4221 the scene alone is only stored while the
    lamp is off.
    """

    _attr_translation_key = "lamp"

    def __init__(self, coordinator: PhilipsAirplusCoordinator, modes: dict[str, int]) -> None:
        super().__init__(coordinator)
        self._modes = modes
        self._attr_unique_id = f"{coordinator.device_id}_lamp"

    @property
    def _commands(self) -> dict[str, dict[str, int]]:
        """Option -> codes to send; a device in that state reports the same values."""
        commands = {name: {D_LAMP: code} for name, code in self._modes.items()}
        if self._int(D_LAMP_SCENE) is not None:
            ambient = commands.pop("ambient")
            commands |= {name: {**ambient, D_LAMP_SCENE: code} for name, code in LAMP_SCENES.items()}
        return commands

    @property
    def options(self) -> list[str]:
        return list(self._commands)

    @property
    def current_option(self) -> str | None:
        return next(
            (
                name
                for name, codes in self._commands.items()
                if all(self._int(code) == value for code, value in codes.items())
            ),
            None,
        )

    async def async_select_option(self, option: str) -> None:
        self._require_on()
        await self.coordinator.async_set_desired(self._commands[option])
