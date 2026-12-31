"""Select platform: display brightness (D-code models) and classic-purifier settings."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import D_DISPLAY, D_LIGHT, DOMAIN
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity
from .models import ModelProfile, get_profile, is_classic_purifier
from .purifier import purifier_selects


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if is_classic_purifier(coordinator.device_info):
            async_add_entities(purifier_selects(coordinator))
        elif (profile := get_profile(coordinator.device_info)).display_options:
            async_add_entities([PhilipsAirplusDisplayBrightness(coordinator, profile)])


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
