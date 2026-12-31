"""Button platform (purifier only): personal filter-change log."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .models import is_classic_purifier
from .purifier import async_filterlog_entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if is_classic_purifier(coordinator.device_info):
            async_add_entities(await async_filterlog_entities(hass, coordinator, "button"))
