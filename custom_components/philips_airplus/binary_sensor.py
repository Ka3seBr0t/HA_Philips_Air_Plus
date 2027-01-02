"""Binary sensor platform for Philips Air+: water tank missing / empty (D03240)."""
from __future__ import annotations

from functools import partial

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import D_ERROR, DOMAIN
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity, async_add_when_reported
from .models import get_profile, is_classic_purifier


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        info = coordinator.device_info
        if is_classic_purifier(info) or not get_profile(info).water_tank:
            continue
        for key in ("tank_missing", "tank_empty"):
            async_add_when_reported(
                entry,
                coordinator,
                async_add_entities,
                {D_ERROR: partial(PhilipsAirplusWaterTank, coordinator, key)},
            )


class PhilipsAirplusWaterTank(AirplusEntity, BinarySensorEntity):
    """On while the water tank is missing or empty; the model profile decodes the value."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: PhilipsAirplusCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._decode = getattr(get_profile(coordinator.device_info), key)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def is_on(self) -> bool | None:
        error = self._int(D_ERROR)
        return None if error is None else self._decode(error)
