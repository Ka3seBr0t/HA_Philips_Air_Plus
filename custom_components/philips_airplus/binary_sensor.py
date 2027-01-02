"""Binary sensor platform for Philips Air+: water tank missing / empty (D03240, err)."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import D_ERROR, DOMAIN
from .coordinator import PhilipsAirplusCoordinator
from .entity import AirplusEntity, async_add_when_reported
from .models import get_classic_profile, get_profile


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if classic := get_classic_profile(coordinator.device_info):
            profile, code, has_tank = classic, "err", classic.humidifier
        else:
            profile, code = get_profile(coordinator.device_info), D_ERROR
            has_tank = profile.water_tank
        if not has_tank:
            continue
        for key in ("tank_missing", "tank_empty"):
            async_add_when_reported(
                entry,
                coordinator,
                async_add_entities,
                {code: partial(PhilipsAirplusWaterTank, coordinator, key, code, getattr(profile, key))},
            )


class PhilipsAirplusWaterTank(AirplusEntity, BinarySensorEntity):
    """On while the water tank is missing or empty; the model profile decodes the value."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(
        self,
        coordinator: PhilipsAirplusCoordinator,
        key: str,
        code: str,
        decode: Callable[[int], bool],
    ) -> None:
        super().__init__(coordinator)
        self._code, self._decode = code, decode
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def is_on(self) -> bool | None:
        error = self._int(self._code)
        return None if error is None else self._decode(error)
