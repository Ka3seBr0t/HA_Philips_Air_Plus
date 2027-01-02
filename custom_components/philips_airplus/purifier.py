"""Classic-key air purifiers (verified on an AC2889/10; profiles in classic_models.py).

Older AC-series purifiers bound to the Air+ app live on the same AWS IoT shadow
backend as the CX fans, but their ``reported`` state uses the classic Philips
purifier keys (the same names as the local CoAP/HTTP API) instead of D-codes
(newer AC models do use D-codes). The values of the AC2889:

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
* The slider holds the speeds (AC2889: sleep, 1, 2, 3, turbo). The presets are ``auto``
  and, on models where sleep or turbo are modes of their own, those modes. HA's HomeKit bridge maps an ``auto`` preset onto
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
from homeassistant.components.humidifier import HumidifierDeviceClass, HumidifierEntity
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .classic_models import ClassicProfile
from .const import DOMAIN, MICROGRAMS_PER_CUBIC_METER
from .entity import AirplusEntity
from .models import get_classic_profile


def current_profile(coordinator) -> ClassicProfile:
    """Profile by the firmware the device reports; the cloud's device list can be older."""
    info = coordinator.device_info or {}
    firmware = (coordinator.data or {}).get("swversion") or info.get("swversion")
    return get_classic_profile({**info, "swversion": firmware}) or get_classic_profile(info)


class PurifierEntity(AirplusEntity):
    """Common base for purifier entities."""

    def __init__(self, coordinator, key: str, translation_key: str | None) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        if translation_key:
            self._attr_translation_key = translation_key

    @property
    def _profile(self) -> ClassicProfile:
        return current_profile(self.coordinator)

    def _rep(self) -> dict:
        return self.coordinator.data or {}

    def _get(self, key: str, default=None):
        return self._rep().get(key, default)

    def _as_reported_type(self, key: str, value):
        """Write the type the device reports, or the app's type if it reports nothing."""
        cur = self._rep().get(key)
        if cur is None:
            cur = {"cl": False, "aqil": 0, "dt": 0, "rhset": 0}.get(key)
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


class PurifierAutoEntity(PurifierEntity):
    """Starts a mode; remembers the last auto program for the ``auto`` preset."""

    def _last_auto_mode(self) -> str:
        """Auto program the device runs or ran last (default: the first one)."""
        modes = list(self._profile.auto_programs.values())
        mode = str(self._get("mode", ""))
        if mode in modes:
            self.coordinator.last_auto_mode = mode
        return getattr(self.coordinator, "last_auto_mode", modes[0])

    async def _start(self, values: dict[str, str]) -> None:
        """Send mode and/or speed to the device, switched on if needed."""
        if self._profile.power_with_mode:
            await self._set(pwr="1", **values)
            return
        await self.coordinator.async_ensure_on({"pwr": "1"})
        if self._profile.speed_after_mode:
            for key, value in values.items():
                await self._set(**{key: value})
        else:
            await self._set(**values)

    async def _start_auto(self, mode: str) -> None:
        # The app sends only the mode. On the AC45xx that leaves a manual speed running
        # according to the second source, so the speed is set to auto as well.
        speed = {"om": self._profile.auto_speed} if self._profile.auto_speed else {}
        await self._start({"mode": mode, **speed})


class PurifierFan(PurifierAutoEntity, FanEntity):
    """Power, speed steps and modes."""

    _attr_name = None  # use the device name

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "fan", "purifier")

    @property
    def preset_modes(self) -> list[str]:
        return [PRESET_AUTO, *self._profile.presets]

    @property
    def _speeds(self) -> tuple[str, ...]:
        """Read per state, the WiFi version arrives after the setup."""
        return self._profile.available_speeds(self._get("WifiVersion"))

    @property
    def supported_features(self) -> FanEntityFeature:
        features = (
            FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF | FanEntityFeature.PRESET_MODE
        )
        return features | FanEntityFeature.SET_SPEED if self._speeds else features

    @property
    def speed_count(self) -> int:
        return len(self._speeds) or 1  # Home Assistant divides by it

    @property
    def is_on(self) -> bool | None:
        power = self._get("pwr")
        return None if power is None else str(power) == "1"

    @property
    def preset_mode(self) -> str | None:
        mode = str(self._get("mode", ""))
        if mode in self._profile.auto_programs.values():
            self._last_auto_mode()
            auto_speed = self._profile.auto_speed
            return PRESET_AUTO if auto_speed in (None, str(self._get("om"))) else None
        return next((name for name, code in self._profile.presets.items() if code == mode), None)

    @property
    def percentage(self) -> int | None:
        if not self.is_on:
            return None if self.is_on is None else 0
        speed = str(self._get("om", ""))
        if speed not in self._speeds:
            return None
        return round((self._speeds.index(speed) + 1) * 100 / len(self._speeds))

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs: Any) -> None:
        if preset_mode:
            await self.async_set_preset_mode(preset_mode)
        elif percentage and self._speeds:
            await self.async_set_percentage(percentage)
        else:
            await self._set(pwr="1")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(pwr="0")

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage <= 0:
            await self.async_turn_off()
            return
        speeds = self._speeds
        step = max(1, min(len(speeds), round(percentage * len(speeds) / 100)))
        mode = {"mode": self._profile.speed_mode} if self._profile.speed_mode else {}
        await self._start({**mode, "om": speeds[step - 1]})

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == PRESET_AUTO:
            await self._start_auto(self._last_auto_mode())
        elif preset_mode in self._profile.presets:
            await self._start({"mode": self._profile.presets[preset_mode]})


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
    sensors: list[SensorEntity] = [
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
    if get_classic_profile(coordinator.device_info).carbon_filter:
        sensors.append(
            PurifierFilterSensor(coordinator, "fltsts2", "carbon_filter_left", "fltt2")
        )
    return sensors


# ----------------------------------------------------------------- switches
class PurifierSwitch(PurifierEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, key: str, translation_key: str) -> None:
        super().__init__(coordinator, f"purifier_{key}", translation_key)
        self._key = key

    @property
    def is_on(self) -> bool:
        v = self._get(self._key)
        return v is True or str(v) == "1"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(**{self._key: 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(**{self._key: 0})


def purifier_switches(coordinator) -> list[SwitchEntity]:
    return [PurifierSwitch(coordinator, "uil", "button_lights")]


@callback
def async_add_child_lock(entry, coordinator, async_add_entities) -> None:
    """Add the child lock once the firmware is known to have one."""
    added = False

    @callback
    def _check() -> None:
        nonlocal added
        if not added and current_profile(coordinator).child_lock:
            added = True
            async_add_entities([PurifierSwitch(coordinator, "cl", "child_lock")])

    _check()
    entry.async_on_unload(coordinator.async_add_listener(_check))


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


class PurifierBrightnessSelect(PurifierSelect):
    """Light brightness; the app switches the button lights along with it."""

    async def async_select_option(self, option: str) -> None:
        if self._profile.light_with_brightness:
            value = self._map[option]
            await self._set(uil="1" if value else "0", aqil=value)
        else:
            await super().async_select_option(option)


class PurifierDisplaySelect(PurifierSelect):
    """Value on the display. Some models report it under another key than they accept."""

    @property
    def current_option(self) -> str | None:
        current = self._get(self._profile.display_key, self._get(self._key))
        return next((o for o, value in self._map.items() if value == str(current)), None)


class PurifierAutoProgramSelect(PurifierAutoEntity, PurifierSelect):
    """Which program the ``auto`` preset runs (general / allergen / ...)."""

    _attr_entity_category = None

    @property
    def current_option(self) -> str | None:
        last = self._last_auto_mode()
        return next((option for option, value in self._map.items() if value == last), None)

    async def async_select_option(self, option: str) -> None:
        if option in self._map:
            self.coordinator.last_auto_mode = self._map[option]
            await self._start_auto(self._map[option])


def purifier_selects(coordinator) -> list[SelectEntity]:
    profile = get_classic_profile(coordinator.device_info)
    display = {"allergen_index": "0", "pm25": "1"} | ({"gas": "2"} if profile.gas else {})
    selects: list[SelectEntity] = [
        PurifierBrightnessSelect(
            coordinator, "aqil", "light_brightness", "mdi:brightness-6",
            {"off": 0, "25": 25, "50": 50, "75": 75, "100": 100},
        ),
        PurifierDisplaySelect(coordinator, "ddp", "display", "mdi:monitor", display),
        PurifierSelect(
            coordinator, "dt", "timer", "mdi:timer-outline",
            {"off": 0, "1": 1, "2": 2, "4": 4, "8": 8, "12": 12},
        ),
    ]
    if len(profile.auto_programs) > 1:
        selects.append(
            PurifierAutoProgramSelect(
                coordinator, "mode", "auto_program", "mdi:robot", profile.auto_programs
            )
        )
    return selects


# --------------------------------------------------------------- humidifier
class PurifierHumidifier(PurifierEntity, HumidifierEntity):
    """Humidifier of a purifier: func "PH" purifies and humidifies, "P" only purifies."""

    _attr_device_class = HumidifierDeviceClass.HUMIDIFIER
    _attr_min_humidity = 40
    _attr_max_humidity = 70
    _attr_target_humidity_step = 10

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "purifier_humidifier", "purifier_humidifier")

    @property
    def is_on(self) -> bool | None:
        function = self._get("func")
        return None if function is None else bool(self.coordinator.power) and function == "PH"

    @property
    def current_humidity(self) -> int | None:
        return self._int("rh")

    @property
    def target_humidity(self) -> int | None:
        return self._int("rhset")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_ensure_on({"pwr": "1"})
        await self._set(func="PH")

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.coordinator.power is not False:  # a device that is off does not humidify
            await self._set(func="P")

    async def async_set_humidity(self, humidity: int) -> None:
        """As in the app, a target also starts humidifying."""
        self._require_on()
        target = max(40, min(70, int(humidity / 10 + 0.5) * 10))
        await self._set(func="PH", rhset=target)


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
    carbon = get_classic_profile(coordinator.device_info).carbon_filter
    keys = [key for key in FILTER_KEYS if carbon or key != "carbon"]
    if kind == "button":
        return [FilterChangedButton(coordinator, log, k) for k in keys]
    return [
        cls(coordinator, log, k)
        for k in keys
        for cls in (FilterInUseSensor, FilterAverageSensor)
    ]
