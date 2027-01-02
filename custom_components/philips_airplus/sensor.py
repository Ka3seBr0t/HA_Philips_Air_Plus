"""Sensor platform for Philips Air+.

  * timer_remaining   D03211  minutes (read-only countdown of the auto-off timer)
  * rssi              rssi    dBm   (DIAGNOSTIC, disabled by default)
  * runtime           Runtime seconds (DIAGNOSTIC, disabled by default)
  * free_memory       free_memory bytes (DIAGNOSTIC, disabled by default)
  * air quality, climate and filter values (REPORTED_SENSORS below): created only
    on devices that report the code

D03211 is a sensor because the device ignores writes to it. The timer is set
through D03110, see number.py.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    D_ALLERGEN,
    D_FREE_MEMORY,
    D_GAS,
    D_HEPA,
    D_HEPA_TOTAL,
    D_HUMIDITY,
    D_PM25,
    D_PREFILTER,
    D_PREFILTER_TOTAL,
    D_QUICK_DRY_PROGRESS,
    D_RSSI,
    D_RUNTIME,
    D_TEMPERATURE,
    D_TIMER_MIN,
    D_WICK,
    D_WICK_TOTAL,
    DOMAIN,
    MANUFACTURER,
    MICROGRAMS_PER_CUBIC_METER,
    MODEL_CX3550,
    NOT_AVAILABLE,
)
from .classic_models import ClassicProfile
from .coordinator import PhilipsAirplusCoordinator
from .entity import async_add_when_reported
from .models import get_classic_profile, get_profile
from .purifier import async_filterlog_entities, purifier_sensors


@dataclass(frozen=True, kw_only=True)
class AirplusSensorDescription(SensorEntityDescription):
    """A sensor backed by one D-code; ``key`` is the unique_id suffix."""

    code: str
    scale: float | None = None  # native value = reported value * scale
    total_code: str | None = None  # filters: code of the full lifetime in hours


def _filter(key: str, code: str, total_code: str) -> AirplusSensorDescription:
    return AirplusSensorDescription(
        key=key,
        translation_key=key,
        code=code,
        total_code=total_code,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:air-filter",
    )


REPORTED_SENSORS = (
    AirplusSensorDescription(
        key="temperature",
        code=D_TEMPERATURE,
        scale=0.1,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    AirplusSensorDescription(
        key="humidity",
        code=D_HUMIDITY,
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AirplusSensorDescription(
        key="pm25",
        translation_key="pm25",
        code=D_PM25,
        device_class=SensorDeviceClass.PM25,
        native_unit_of_measurement=MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    AirplusSensorDescription(
        key="allergen_index",
        translation_key="allergen_index",
        code=D_ALLERGEN,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flower-pollen",
    ),
    AirplusSensorDescription(
        key="gas_index",
        translation_key="gas_index",
        code=D_GAS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:molecule",
    ),
    AirplusSensorDescription(
        key="quick_dry_progress",
        translation_key="quick_dry_progress",
        code=D_QUICK_DRY_PROGRESS,
        native_unit_of_measurement=PERCENTAGE,
    ),
    _filter("prefilter_clean", D_PREFILTER, D_PREFILTER_TOTAL),
    _filter("hepa_filter_left", D_HEPA, D_HEPA_TOTAL),
    _filter("wick_filter_left", D_WICK, D_WICK_TOTAL),
)

# The same sensors under the key a classic purifier uses: (key, classic key).
_CLASSIC_GAS = (("gas_index", "tvoc"),)
_CLASSIC_HUMIDIFIER = (
    ("temperature", "temp"),
    ("humidity", "rh"),
    ("wick_filter_left", "wicksts"),
)


def _classic_sensors(profile: ClassicProfile) -> list[AirplusSensorDescription]:
    wanted = (_CLASSIC_GAS if profile.gas else ()) + (
        _CLASSIC_HUMIDIFIER if profile.humidifier else ()
    )
    by_key = {desc.key: desc for desc in REPORTED_SENSORS}
    return [
        replace(by_key[key], code=code, scale=None, total_code=None) for key, code in wanted
    ]


# Remaining filter life in %, as the Philips app shows it: (key, code, total code).
FILTER_PERCENT_SENSORS = (
    ("hepa_filter_percent", D_HEPA, D_HEPA_TOTAL),
    ("wick_filter_percent", D_WICK, D_WICK_TOTAL),
)
CLASSIC_FILTER_PERCENT = (
    ("hepa_filter_percent", "fltsts1", "flttotal1"),
    ("carbon_filter_percent", "fltsts2", "flttotal2"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    store = hass.data[DOMAIN][entry.entry_id]
    for coordinator in store["coordinators"].values():
        if classic := get_classic_profile(coordinator.device_info):
            async_add_entities(
                purifier_sensors(coordinator)
                + await async_filterlog_entities(hass, coordinator, "sensor")
                + [
                    PhilipsAirplusRssiSensor(coordinator),
                    PhilipsAirplusRuntimeSensor(coordinator),
                    PhilipsAirplusFreeMemorySensor(coordinator),
                ]
            )
            async_add_when_reported(
                entry,
                coordinator,
                async_add_entities,
                {
                    desc.code: partial(PhilipsAirplusReportedSensor, coordinator, desc)
                    for desc in _classic_sensors(classic)
                }
                | {
                    total: partial(PhilipsAirplusFilterPercent, coordinator, key, code, total)
                    for key, code, total in CLASSIC_FILTER_PERCENT
                    if classic.carbon_filter or key != "carbon_filter_percent"
                },
            )
            continue
        entities = [
            PhilipsAirplusRssiSensor(coordinator),
            PhilipsAirplusRuntimeSensor(coordinator),
            PhilipsAirplusFreeMemorySensor(coordinator),
        ]
        if get_profile(coordinator.device_info).timer:
            entities.append(PhilipsAirplusTimerRemaining(coordinator))
        async_add_entities(entities)
        async_add_when_reported(
            entry,
            coordinator,
            async_add_entities,
            {
                desc.code: partial(PhilipsAirplusReportedSensor, coordinator, desc)
                for desc in REPORTED_SENSORS
            }
            | {
                total: partial(PhilipsAirplusFilterPercent, coordinator, key, code, total)
                for key, code, total in FILTER_PERCENT_SENSORS
            },
        )


class _AirplusSensor(CoordinatorEntity, SensorEntity):
    """Common base."""

    _attr_has_entity_name = True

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

    def _num(self, code: str):
        try:
            return int(self._rep().get(code))
        except (TypeError, ValueError):
            return None


class PhilipsAirplusFilterPercent(_AirplusSensor):
    """Remaining filter life in %, from the hours left and the full lifetime."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:air-filter"

    def __init__(
        self, coordinator: PhilipsAirplusCoordinator, key: str, code: str, total_code: str
    ) -> None:
        super().__init__(coordinator)
        self._code, self._total_code = code, total_code
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def native_value(self) -> int | None:
        left, total = self._num(self._code), self._num(self._total_code)
        if left is None or not total or NOT_AVAILABLE in (left, total):
            return None
        return round(left * 100 / total)


class PhilipsAirplusTimerRemaining(_AirplusSensor):
    """Remaining minutes of the auto-off timer (D03211, read-only countdown)."""

    _attr_translation_key = "timer_remaining"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_timer_remaining"

    @property
    def native_value(self):
        return self._num(D_TIMER_MIN)


class PhilipsAirplusRssiSensor(_AirplusSensor):
    """WiFi signal strength (rssi, dBm)."""

    _attr_translation_key = "rssi"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_rssi"

    @property
    def native_value(self):
        return self._num(D_RSSI)


class PhilipsAirplusRuntimeSensor(_AirplusSensor):
    """Device uptime (Runtime, seconds)."""

    _attr_translation_key = "runtime"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_runtime"

    @property
    def native_value(self):
        return self._num(D_RUNTIME)


class PhilipsAirplusFreeMemorySensor(_AirplusSensor):
    """Free heap memory (free_memory, bytes)."""

    _attr_translation_key = "free_memory"
    _attr_device_class = SensorDeviceClass.DATA_SIZE
    _attr_native_unit_of_measurement = UnitOfInformation.BYTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: PhilipsAirplusCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_id}_free_memory"

    @property
    def native_value(self):
        return self._num(D_FREE_MEMORY)


class PhilipsAirplusReportedSensor(_AirplusSensor):
    """A D-code sensor that only exists on devices reporting its code."""

    entity_description: AirplusSensorDescription

    def __init__(
        self, coordinator: PhilipsAirplusCoordinator, description: AirplusSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.device_id}_{description.key}"

    @property
    def native_value(self) -> float | int | None:
        value = self._num(self.entity_description.code)
        if value == NOT_AVAILABLE:
            return None
        scale = self.entity_description.scale
        return value if value is None or scale is None else round(value * scale, 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        total_code = self.entity_description.total_code
        return {"total_hours": self._num(total_code)} if total_code else None
