"""Classic-key air purifiers (verified on an AC2889/10).

Older AC-series purifiers bound to the Air+ app live on the same AWS IoT shadow
backend as the CX fans, but their ``reported`` state uses the classic Philips
purifier keys (the same names as the local CoAP/HTTP API) instead of D-codes
(models.py lists which models these are; newer AC models do use D-codes):

  pwr   "1"/"0"                 power
  mode  "P"/"A"/"B"/"M"         auto general / auto allergen / auto bacteria+virus / manual
  om    "s"/"1"/"2"/"3"/"t"     fan speed (sleep / 1 / 2 / 3 / turbo)
  cl    bool                    child lock
  aqil  0/25/50/75/100          light brightness
  uil   "1"/"0"                 button lights
  ddp   "0"/"1"                 display: allergen index / PM2.5
  dt    int (hours)             auto-off timer;  dtrs = remaining minutes
  pm25  int (µg/m³)             particulate matter
  iaql  int 1..12               indoor allergen index
  fltsts0 / fltsts1 / fltsts2   hours left: pre-filter clean / HEPA / active carbon
  fltt1 / fltt2                 filter type codes;  err = error code

Writes mirror the reported value type (strings stay strings, ints stay ints).

Design notes
* The fan exposes a single ``auto`` preset plus a 5-step speed slider
  (sleep, 1, 2, 3, turbo). HA's HomeKit bridge maps an ``auto`` preset onto
  the Air Purifier "Auto/Manual" target state but turns every *other* preset
  into an extra switch, so the auto program (general/allergen/bacteria) is a
  separate select entity instead of more presets.
* Filter log: the device's own filter counters are often reset without an
  actual filter change. The optional "filter changed" buttons keep a personal
  log (HA ``.storage``) and expose days-in-use and the average replacement
  interval per filter.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import UnitOfTime
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MANUFACTURER, MICROGRAMS_PER_CUBIC_METER


class PurifierEntity(CoordinatorEntity):
    """Common base for purifier entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, key: str, translation_key: str | None) -> None:
        super().__init__(coordinator)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        if translation_key:
            self._attr_translation_key = translation_key

    @property
    def device_info(self) -> DeviceInfo:
        di = self.coordinator.device_info or {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.device_id)},
            name=di.get("name") or di.get("device_alias"),
            manufacturer=MANUFACTURER,
            model=di.get("modelid"),
            sw_version=di.get("swversion"),
            serial_number=di.get("mac"),
        )

    @property
    def available(self) -> bool:
        return self.coordinator.device_available

    def _rep(self) -> dict:
        return self.coordinator.data or {}

    def _get(self, key: str, default=None):
        return self._rep().get(key, default)

    def _int(self, key: str):
        try:
            return int(self._rep().get(key))
        except (TypeError, ValueError):
            return None

    def _as_reported_type(self, key: str, value):
        """Write the type the device reports, or the app's type if it reports nothing."""
        cur = self._rep().get(key)
        if cur is None:
            cur = {"cl": False, "aqil": 0, "dt": 0}.get(key)
        if isinstance(cur, bool):
            return bool(value)
        if isinstance(cur, int):
            return int(value)
        return str(value)

    async def _set(self, **values) -> None:
        await self.coordinator.async_set_desired(
            {k: self._as_reported_type(k, v) for k, v in values.items()}
        )


# --------------------------------------------------------------------- fan
PRESET_AUTO = "auto"
AUTO_MODES = ("P", "A", "B")
SPEEDS = ["s", "1", "2", "3", "t"]  # slider step n -> SPEEDS[n-1]


class PurifierFan(PurifierEntity, FanEntity):
    """Power, speed (sleep/1/2/3/turbo) and auto mode."""

    _attr_name = None  # use the device name
    _attr_speed_count = len(SPEEDS)
    _attr_preset_modes = [PRESET_AUTO]
    _attr_supported_features = (
        FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
        | FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "fan", "purifier")

    @property
    def is_on(self) -> bool | None:
        power = self._get("pwr")
        return None if power is None else str(power) == "1"

    @property
    def preset_mode(self) -> str | None:
        mode = str(self._get("mode", ""))
        if mode in AUTO_MODES:
            self.coordinator.last_auto_mode = mode
            return PRESET_AUTO
        return None

    @property
    def percentage(self) -> int | None:
        if not self.is_on:
            return None if self.is_on is None else 0
        om = str(self._get("om", ""))
        if om not in SPEEDS:
            return None
        return round((SPEEDS.index(om) + 1) * 100 / len(SPEEDS))

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs: Any) -> None:
        if preset_mode == PRESET_AUTO:
            await self.async_set_preset_mode(preset_mode)
        elif percentage:
            await self.async_set_percentage(percentage)
        else:
            await self._set(pwr="1")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(pwr="0")

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage <= 0:
            await self.async_turn_off()
            return
        step = max(1, min(len(SPEEDS), round(percentage * len(SPEEDS) / 100)))
        await self._set(pwr="1", mode="M", om=SPEEDS[step - 1])

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == PRESET_AUTO:
            # Resume the last auto program the device ran (default: general).
            await self._set(pwr="1", mode=getattr(self.coordinator, "last_auto_mode", "P"))


# ------------------------------------------------------------------ sensors
class PurifierSensor(PurifierEntity, SensorEntity):
    def __init__(self, coordinator, key: str, translation_key: str, **attrs) -> None:
        super().__init__(coordinator, f"purifier_{key}", translation_key)
        self._key = key
        for attr, value in attrs.items():
            setattr(self, f"_attr_{attr}", value)

    @property
    def native_value(self):
        return self._int(self._key)


class PurifierFilterSensor(PurifierSensor):
    def __init__(self, coordinator, key: str, translation_key: str, type_key: str | None) -> None:
        super().__init__(
            coordinator, key, translation_key,
            native_unit_of_measurement=UnitOfTime.HOURS,
            device_class=SensorDeviceClass.DURATION,
            state_class=SensorStateClass.MEASUREMENT,
            icon="mdi:air-filter",
        )
        self._type_key = type_key

    @property
    def extra_state_attributes(self):
        if self._type_key:
            return {"filter_type": self._get(self._type_key)}
        return None


def purifier_sensors(coordinator) -> list[SensorEntity]:
    return [
        PurifierSensor(
            coordinator, "pm25", "pm25",
            device_class=SensorDeviceClass.PM25,
            native_unit_of_measurement=MICROGRAMS_PER_CUBIC_METER,
            state_class=SensorStateClass.MEASUREMENT,
        ),
        PurifierSensor(
            coordinator, "iaql", "allergen_index",
            state_class=SensorStateClass.MEASUREMENT, icon="mdi:flower-pollen",
        ),
        PurifierFilterSensor(coordinator, "fltsts0", "prefilter_clean", None),
        PurifierFilterSensor(coordinator, "fltsts1", "hepa_filter_left", "fltt1"),
        PurifierFilterSensor(coordinator, "fltsts2", "carbon_filter_left", "fltt2"),
        PurifierSensor(
            coordinator, "dtrs", "timer_remaining",
            device_class=SensorDeviceClass.DURATION,
            native_unit_of_measurement=UnitOfTime.MINUTES,
            entity_category=EntityCategory.DIAGNOSTIC,
        ),
        PurifierSensor(
            coordinator, "err", "error_code",
            entity_category=EntityCategory.DIAGNOSTIC, icon="mdi:alert-circle-outline",
        ),
    ]


# ----------------------------------------------------------------- switches
class PurifierSwitch(PurifierEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, key: str, translation_key: str, icon: str) -> None:
        super().__init__(coordinator, f"purifier_{key}", translation_key)
        self._key = key
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        v = self._get(self._key)
        return v is True or str(v) == "1"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(**{self._key: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(**{self._key: 0})


def purifier_switches(coordinator) -> list[SwitchEntity]:
    return [
        PurifierSwitch(coordinator, "cl", "child_lock", "mdi:lock"),
        PurifierSwitch(coordinator, "uil", "button_lights", "mdi:lightbulb"),
    ]


# ------------------------------------------------------------------ selects
class PurifierSelect(PurifierEntity, SelectEntity):
    """Maps translated option keys to device values."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, key: str, translation_key: str, icon: str, options: dict[str, Any]) -> None:
        super().__init__(coordinator, f"purifier_{key}", translation_key)
        self._key = key
        self._attr_icon = icon
        self._map = options  # option key -> device value
        self._attr_options = list(options)

    @property
    def current_option(self) -> str | None:
        cur = str(self._get(self._key))
        for option, value in self._map.items():
            if str(value) == cur:
                return option
        return None

    async def async_select_option(self, option: str) -> None:
        if option in self._map:
            await self._set(**{self._key: self._map[option]})


class PurifierAutoProgramSelect(PurifierSelect):
    """Which program the ``auto`` preset runs (general / allergen / bacteria)."""

    _attr_entity_category = None

    @property
    def current_option(self) -> str | None:
        mode = str(self._get("mode", ""))
        if mode in AUTO_MODES:
            self.coordinator.last_auto_mode = mode
        last = getattr(self.coordinator, "last_auto_mode", "P")
        for option, value in self._map.items():
            if value == last:
                return option
        return None

    async def async_select_option(self, option: str) -> None:
        if option in self._map:
            self.coordinator.last_auto_mode = self._map[option]
            await self._set(pwr="1", mode=self._map[option])


def purifier_selects(coordinator) -> list[SelectEntity]:
    return [
        PurifierAutoProgramSelect(
            coordinator, "mode", "auto_program", "mdi:robot",
            {"general": "P", "allergen": "A", "bacteria": "B"},
        ),
        PurifierSelect(
            coordinator, "aqil", "light_brightness", "mdi:brightness-6",
            {"off": 0, "25": 25, "50": 50, "75": 75, "100": 100},
        ),
        PurifierSelect(
            coordinator, "ddp", "display", "mdi:monitor",
            {"allergen_index": "0", "pm25": "1"},
        ),
        PurifierSelect(
            coordinator, "dt", "timer", "mdi:timer-outline",
            {"off": 0, "1": 1, "2": 2, "4": 4, "8": 8, "12": 12},
        ),
    ]


# -------------------------------------------------------------- filter log
FILTER_KEYS = ("hepa", "carbon", "prefilter")


class FilterLog:
    """Timestamps of real filter changes, per filter, persisted in .storage."""

    def __init__(self, hass, device_id: str) -> None:
        self._store = Store(hass, 1, f"{DOMAIN}_filterlog_{device_id}")
        self.data: dict[str, list[str]] = {k: [] for k in FILTER_KEYS}
        self._listeners: list = []
        self._load_lock = asyncio.Lock()
        self._loaded = False

    async def async_load(self) -> None:
        """Load once; concurrent callers wait for the same load."""
        async with self._load_lock:
            if self._loaded:
                return
            stored = await self._store.async_load()
            if stored:
                for k in FILTER_KEYS:
                    self.data[k] = list(stored.get(k, []))
            self._loaded = True

    async def async_mark(self, key: str) -> None:
        self.data[key].append(dt_util.utcnow().isoformat())
        await self._store.async_save(self.data)
        for cb in list(self._listeners):
            cb()

    def add_listener(self, cb):
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def changes(self, key: str) -> list[datetime]:
        parsed = (dt_util.parse_datetime(s) for s in self.data.get(key, []))
        return sorted(p for p in parsed if p)

    def days_in_use(self, key: str) -> float | None:
        ch = self.changes(key)
        if not ch:
            return None
        return round((dt_util.utcnow() - ch[-1]).total_seconds() / 86400, 1)

    def average_days(self, key: str) -> float | None:
        ch = self.changes(key)
        if len(ch) < 2:
            return None
        spans = [(b - a).total_seconds() / 86400 for a, b in zip(ch, ch[1:])]
        return round(sum(spans) / len(spans), 1)


async def async_get_filter_log(hass, coordinator) -> FilterLog:
    log = getattr(coordinator, "filter_log", None)
    if log is None:
        # Publish before awaiting: the sensor and button platforms set up
        # concurrently and must share one log.
        log = coordinator.filter_log = FilterLog(hass, coordinator.device_id)
    await log.async_load()
    return log


class _FilterLogEntity(PurifierEntity):
    def __init__(self, coordinator, log: FilterLog, key: str, suffix: str) -> None:
        super().__init__(coordinator, f"filterlog_{key}_{suffix}", f"{key}_{suffix}")
        self._log = log
        self._fkey = key

    @property
    def available(self) -> bool:
        return True  # local data, independent of the cloud connection

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._log.add_listener(self.async_write_ha_state))


class FilterChangedButton(_FilterLogEntity, ButtonEntity):
    _attr_icon = "mdi:air-filter"

    def __init__(self, coordinator, log, key) -> None:
        super().__init__(coordinator, log, key, "changed")

    async def async_press(self) -> None:
        await self._log.async_mark(self._fkey)


class FilterInUseSensor(_FilterLogEntity, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator, log, key) -> None:
        super().__init__(coordinator, log, key, "in_use")

    @property
    def native_value(self):
        return self._log.days_in_use(self._fkey)

    @property
    def extra_state_attributes(self):
        ch = self._log.changes(self._fkey)
        return {
            "last_changed": ch[-1].isoformat() if ch else None,
            "changes": len(ch),
            "history": [c.isoformat() for c in ch[-10:]],
        }


class FilterAverageSensor(_FilterLogEntity, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_icon = "mdi:chart-timeline-variant"

    def __init__(self, coordinator, log, key) -> None:
        super().__init__(coordinator, log, key, "average")

    @property
    def native_value(self):
        return self._log.average_days(self._fkey)


async def async_filterlog_entities(hass, coordinator, kind: str) -> list:
    log = await async_get_filter_log(hass, coordinator)
    if kind == "button":
        return [FilterChangedButton(coordinator, log, k) for k in FILTER_KEYS]
    return [
        cls(coordinator, log, k)
        for k in FILTER_KEYS
        for cls in (FilterInUseSensor, FilterAverageSensor)
    ]
