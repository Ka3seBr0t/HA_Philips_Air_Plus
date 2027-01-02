"""Entity setup and commands per model in a real Home Assistant; only the cloud is faked."""
import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.philips_airplus.const import DOMAIN
from custom_components.philips_airplus.diagnostics import async_get_config_entry_diagnostics

ONLINE = {"ConnectType": "Online", "D03102": 1}


class FakeConnection:
    def __init__(self, hass, device_id, coordinator, auth_data):
        self.coordinator = coordinator
        self.sent = []
        self.gets = 0

    async def async_connect(self):
        self.coordinator._set_connection_state(True, None)

    def request_shadow_get(self):
        self.gets += 1

    async def async_set_desired(self, desired):
        self.sent.append(desired)

    async def async_shutdown(self):
        pass


@pytest.fixture
def setup(hass):
    async def _setup(modelid, reported, **info):
        device = {
            "device_id": "dev1",
            "device_info": {"name": "Dev", "modelid": modelid, "mac": "aabb", **info},
        }
        entry = MockConfigEntry(
            domain=DOMAIN,
            version=2,
            title="Philips Air+ (me@example.com)",
            unique_id="uid",
            data={"user_id": "uid", "msecret": "s"},
        )
        entry.add_to_hass(hass)
        base = "custom_components.philips_airplus."
        with (
            patch(base + "auth.get_jwt", return_value="jwt"),
            patch(base + "auth.get_device_list", return_value=[device]),
            patch(base + "DeviceConnection", FakeConnection),
        ):
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
        coordinator = hass.data[DOMAIN][entry.entry_id]["coordinators"]["dev1"]
        # As in production, the shadow arrives only after the platforms are set up.
        coordinator.threadsafe_set_data({**ONLINE, **reported})
        await hass.async_block_till_done()
        return entry, coordinator

    return _setup


def unique_ids(hass, entry):
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return {f"{e.domain}.{e.unique_id.removeprefix('dev1_')}" for e in entities}


DIAGNOSTIC = {"sensor.rssi", "sensor.runtime", "sensor.free_memory"}
TIMER = {"switch.timer", "number.timer_hours", "sensor.timer_remaining"}


async def test_cx3550_entities_and_commands_unchanged(hass, setup):
    entry, coordinator = await setup("CX3550/01", {"D0310C": 2, "D0310D": 2, "D0320F": 23040})
    assert unique_ids(hass, entry) == DIAGNOSTIC | TIMER | {"fan.fan", "switch.beep"}
    state = hass.states.get("fan.dev")
    assert state.attributes["percentage"] == 67
    assert state.attributes["percentage_step"] == pytest.approx(100 / 3)
    assert state.attributes["preset_modes"] == ["sleep", "natural"]
    assert state.attributes["oscillating"] is True

    for service, data in (
        ("set_percentage", {"percentage": 100}),
        ("set_preset_mode", {"preset_mode": "natural"}),
        ("oscillate", {"oscillating": True}),
        ("turn_on", {"percentage": 33}),
        ("turn_on", {"percentage": 10}),
        ("turn_on", {}),
        ("turn_off", {}),
    ):
        await hass.services.async_call(
            "fan", service, {"entity_id": "fan.dev", **data}, blocking=True
        )
    assert coordinator.connection.sent == [
        {"D0310D": 3, "D0310C": 3, "D03102": 1},
        {"D03102": 1, "D0310C": 130},
        {"D0320F": 90},
        {"D0310D": 1, "D0310C": 1, "D03102": 1},
        {"D0310D": 1, "D0310C": 1, "D03102": 1},
        {"D03102": 1},
        {"D03102": 0},
    ]


@pytest.mark.parametrize(
    ("mode", "level", "power", "percentage"),
    [
        (1, 0, 1, 33),  # seen on a CX3550/01 after switching it on at 10 %
        (2, 2, 1, 67),
        (17, 3, 1, 100),
        (17, 0, 1, None),
        (-126, None, 1, None),
        (2, 0, 0, 0),
    ],
)
async def test_cx3550_percentage(hass, setup, mode, level, power, percentage):
    await setup("CX3550/01", {"D03102": power, "D0310C": mode, "D0310D": level})
    state = hass.states.get("fan.dev")
    assert state.state == ("on" if power else "off")
    assert state.attributes.get("percentage") == percentage


async def test_dcode_log_lines_contain_no_ids(hass, setup, caplog):
    """The README asks users to post the "D-code" log lines publicly."""
    caplog.set_level("DEBUG", logger="custom_components.philips_airplus")
    ids = {"DeviceId": "secret-id", "ProductId": "secret-product", "D01S0D": "secret-serial",
           "D01S03": "secret-name", "name": "secret-classic", "registration_id": "secret-reg"}
    _, coordinator = await setup("CX3550/01", {**ids, "D0310D": 1})
    coordinator.threadsafe_set_data({**coordinator.data, "D0310D": 2, "D01S03": "secret-new"})
    lines = [r.getMessage() for r in caplog.records if "D-code" in r.getMessage()]
    assert len(lines) == 2
    assert "D0310D: 1 -> 2" in lines[1]
    assert not any("secret" in line or "dev1" in line for line in lines)


async def test_reconcile_poll_runs(hass, setup, caplog):
    """Issue #4: the coordinator's update method was never called."""
    _, coordinator = await setup("CX3550/01", {})
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert coordinator.connection.gets == 1
    assert "Update method not implemented" not in caplog.text


async def test_ac3210(hass, setup):
    """Issue #1: an AC model on D-codes must not be treated as a classic purifier."""
    entry, coordinator = await setup(
        "AC3210/11",
        {"D0310C": 4, "D03221": 7, "D03120": 2, "D0520D": 700, "D05207": 720, "D0540E": 7839, "D05408": 9600},
    )
    assert unique_ids(hass, entry) == DIAGNOSTIC | TIMER | {
        "fan.fan", "switch.beep", "switch.child_lock", "select.display_brightness",
        "sensor.pm25", "sensor.allergen_index", "sensor.prefilter_clean",
        "sensor.hepa_filter_left", "sensor.hepa_filter_percent",
    }
    assert hass.states.get("sensor.dev_hepa_filter_life").state == "82"
    state = hass.states.get("fan.dev")
    assert state.attributes["percentage"] == 80
    assert state.attributes["preset_mode"] is None
    assert "oscillating" not in state.attributes
    assert hass.states.get("sensor.dev_pm2_5").state == "7"
    assert hass.states.get("sensor.dev_pre_filter_clean_in").attributes["total_hours"] == 720

    await hass.services.async_call(
        "fan", "set_percentage", {"entity_id": "fan.dev", "percentage": 60}, blocking=True
    )
    await hass.services.async_call(
        "fan", "turn_on", {"entity_id": "fan.dev", "preset_mode": "auto"}, blocking=True
    )
    assert coordinator.connection.sent == [
        {"D0310C": 3}, {"D0310C": 0},
    ]
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": "select.dev_display_brightness", "option": "low"}, blocking=True,
    )
    assert coordinator.connection.sent[-1] == {"D03104": 115, "D03105": 115}


@pytest.mark.parametrize(
    ("modelid", "info"), [("AC3360/11", {}), (None, {"type": "LavenderLite"})]
)
async def test_ac3360(hass, setup, modelid, info):
    entry, coordinator = await setup(
        modelid, {"D0310C": 16, "D03122": 2, "D03224": 215, "D03125": 48, "D03105": 115}, **info
    )
    assert unique_ids(hass, entry) == DIAGNOSTIC | {
        "fan.fan", "switch.beep", "switch.pet_lock", "select.display_brightness",
        "sensor.gas_index", "sensor.temperature", "sensor.humidity",
    }
    state = hass.states.get("fan.dev")
    assert (state.attributes["preset_mode"], state.attributes["percentage"]) == ("eco", 60)
    assert hass.states.get("sensor.dev_gas_index").state == "2"
    assert hass.states.get("sensor.dev_temperature").state == "21.5"
    assert hass.states.get("select.dev_display_brightness").state == "low"
    await hass.services.async_call(
        "fan", "set_percentage", {"entity_id": "fan.dev", "percentage": 90}, blocking=True
    )
    assert coordinator.connection.sent == [{"D03102": 1, "D0310C": 18}]


async def test_heater_temperature(hass, setup):
    entry, _ = await setup("CX3120/01", {"D03224": 89})
    assert "sensor.temperature" in unique_ids(hass, entry)
    assert hass.states.get("sensor.dev_temperature").state == "8.9"


@pytest.mark.parametrize(
    ("modelid", "extra"),
    [("CX3120/01", {"switch.child_lock"}), ("CX5120/11", set()), ("XY1234/00", set())],
)
async def test_heaters_and_unknown_models_only_get_on_off(hass, setup, modelid, extra):
    """The CX3550 values mean something else on a heater and must never be sent."""
    entry, coordinator = await setup(modelid, {"D0310C": 65, "D0310D": 3, "D0320F": 0})
    assert unique_ids(hass, entry) == DIAGNOSTIC | TIMER | {"fan.fan", "switch.beep"} | extra
    state = hass.states.get("fan.dev")
    assert state.state == "on"
    assert not {"percentage", "preset_modes", "oscillating"} & set(state.attributes)
    for service in ("turn_off", "turn_on"):
        await hass.services.async_call("fan", service, {"entity_id": "fan.dev"}, blocking=True)
    assert coordinator.connection.sent == [{"D03102": 0}, {"D03102": 1}]


async def test_cx7550(hass, setup):
    entry, coordinator = await setup("CX7550/10", {"D0310C": 81, "D0320F": 80, "D03105": 115})
    assert unique_ids(hass, entry) == DIAGNOSTIC | TIMER | {
        "fan.fan", "switch.beep", "select.display_brightness",
        "select.fan_level", "select.display_indicator",
        "switch.temperature_color", "switch.standby_temperature",
    }
    state = hass.states.get("fan.dev")
    assert state.attributes["percentage"] == 92
    assert state.attributes["oscillating"] is True

    for service, data in (
        ("set_percentage", {"percentage": 100}),
        ("set_percentage", {"percentage": 1}),
        ("increase_speed", {}),
        ("set_preset_mode", {"preset_mode": "natural"}),
        ("oscillate", {"oscillating": True}),
        ("oscillate", {"oscillating": False}),
    ):
        await hass.services.async_call(
            "fan", service, {"entity_id": "fan.dev", **data}, blocking=True
        )
    assert coordinator.connection.sent == [
        {"D0310C": 82},
        {"D0310C": 1},
        {"D0310C": 82},
        {"D0310C": -126},
        {"D0320F": 80},
        {"D0320F": 0},
    ]
    for reported in (-126, 130):
        coordinator.threadsafe_set_data({**ONLINE, "D0310C": reported})
        await hass.async_block_till_done()
        assert hass.states.get("fan.dev").attributes["preset_mode"] == "natural"


async def test_cx7550_fan_level_and_display_settings(hass, setup):
    """Values from a debug-log sweep on a CX7550/01 (fw 0.2.9) in the Philips app."""
    entry, coordinator = await setup(
        "CX7550/01",
        {"D0310C": 0, "D0310D": 81, "D0312A": 7, "D03104": 100, "D03133": 0},
    )
    ids = {e.unique_id.removeprefix("dev1_"): e.entity_id
           for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    level, indicator = ids["fan_level"], ids["display_indicator"]
    color, standby = ids["temperature_color"], ids["standby_temperature"]

    # D0310D is the running speed, also in auto: 81 is speed 11
    assert hass.states.get(level).state == "11"
    assert hass.states.get(level).attributes["options"] == [str(i) for i in range(1, 13)]
    assert hass.states.get(indicator).state == "fan_speed"
    assert hass.states.get(color).state == "on"
    assert hass.states.get(standby).state == "off"

    for domain, service, entity, data in (
        ("select", "select_option", level, {"option": "12"}),
        ("select", "select_option", level, {"option": "4"}),
        ("select", "select_option", indicator, {"option": "temperature"}),
        ("switch", "turn_off", color, {}),
        ("switch", "turn_on", standby, {}),
    ):
        await hass.services.async_call(
            domain, service, {"entity_id": entity, **data}, blocking=True
        )
    assert coordinator.connection.sent == [
        {"D0310C": 82},
        {"D0310C": 4},
        {"D0312A": 5},
        {"D03104": 0},
        {"D03133": 1},
    ]

    # A value that is no manual speed shows no option
    coordinator.threadsafe_set_data({**ONLINE, "D0310D": 55})
    await hass.async_block_till_done()
    assert hass.states.get(level).state == "unknown"


@pytest.mark.parametrize(
    ("modelid", "reported", "minimum", "step", "sent"),
    [
        ("HU1509/10", {}, 40, 10, [40, 60]),
        ("HU5600/10", {"D03138": 0}, 30, 5, [30, 55]),
        ("HU4209/10", {}, 30, 10, [30, 60]),
    ],
)
async def test_humidity_steps_follow_the_app(
    hass, setup, modelid, reported, minimum, step, sent
):
    entry, coordinator = await setup(modelid, {"D03128": 50, **reported})
    attributes = hass.states.get("humidifier.dev").attributes
    assert (attributes["min_humidity"], attributes["max_humidity"]) == (minimum, 70)
    assert attributes["target_humidity_step"] == step
    # The app shows the child lock only together with the quick-dry codes.
    assert ("switch.child_lock" in unique_ids(hass, entry)) is ("D03138" in reported)
    for humidity in (minimum, 55):
        await hass.services.async_call(
            "humidifier", "set_humidity",
            {"entity_id": "humidifier.dev", "humidity": humidity}, blocking=True,
        )
    assert coordinator.connection.sent == [{"D03128": value} for value in sent]


async def test_hu5710(hass, setup):
    """Issue #8."""
    entry, coordinator = await setup(
        "HU5710/03", {"D0310C": 19, "D03128": 50, "D03125": 41, "D05213": 900}
    )
    assert unique_ids(hass, entry) == DIAGNOSTIC | TIMER | {
        "humidifier.humidifier", "switch.beep", "switch.child_lock",
        "select.display_brightness", "sensor.humidity", "sensor.wick_filter_left",
    }
    state = hass.states.get("humidifier.dev")
    assert state.state == "on"
    assert state.attributes["humidity"] == 50
    assert state.attributes["current_humidity"] == 41
    assert state.attributes["mode"] == "medium"
    assert state.attributes["available_modes"] == ["auto", "sleep", "medium", "high"]

    for service, data in (
        ("set_humidity", {"humidity": 57}),
        ("set_mode", {"mode": "high"}),
        ("turn_off", {}),
        ("turn_on", {}),
    ):
        await hass.services.async_call(
            "humidifier", service, {"entity_id": "humidifier.dev", **data}, blocking=True
        )
    assert coordinator.connection.sent == [
        {"D03128": 55}, {"D0310C": 65}, {"D03102": 0}, {"D03102": 1},
    ]

    coordinator.threadsafe_set_data({**ONLINE, "D03102": 0})
    await hass.async_block_till_done()
    coordinator.connection.sent.clear()
    call = hass.async_create_task(
        hass.services.async_call(
            "humidifier", "set_mode", {"entity_id": "humidifier.dev", "mode": "auto"}, blocking=True
        )
    )
    await asyncio.sleep(0.05)
    assert coordinator.connection.sent == [{"D03102": 1}]  # the mode waits for the device
    coordinator.threadsafe_set_data(ONLINE)
    await call
    assert coordinator.connection.sent == [{"D03102": 1}, {"D0310C": 0}]


SCENES = ["warm", "dawn", "calm", "breath"]


@pytest.mark.parametrize(
    ("modelid", "scene", "options", "commands"),
    [
        (
            "AC3210/11",
            1,
            ["off", "air_quality", *SCENES],
            {
                "off": {"D03135": 0},
                "air_quality": {"D03135": 1},
                "warm": {"D03135": 2, "D03137": 1},
                "breath": {"D03135": 2, "D03137": 4},
            },
        ),
        (
            "HU5710/03",
            0,  # reported until a scene was used for the first time
            ["off", "humidity", *SCENES],
            {"humidity": {"D03135": 1}, "calm": {"D03135": 2, "D03137": 3}},
        ),
        (
            "AC3360/11",
            None,
            ["off", "air_quality", "ambient", "fire", "fun_purification"],
            {"ambient": {"D03135": 2}, "fire": {"D03135": 3}, "fun_purification": {"D03135": 4}},
        ),
    ],
)
async def test_lamp_commands(hass, setup, modelid, scene, options, commands):
    """One select as in the Philips app, which sends mode and scene together."""
    _, coordinator = await setup(modelid, {"D03135": 0, "D03137": scene})
    state = hass.states.get("select.dev_lamp")
    assert state.state == "off"
    assert state.attributes["options"] == options
    for option in commands:
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.dev_lamp", "option": option},
            blocking=True,
        )
    assert coordinator.connection.sent == list(commands.values())


@pytest.mark.parametrize(
    ("mode", "scene", "option"),
    [
        (0, 3, "off"),  # off and air quality keep the last scene
        (1, 3, "air_quality"),
        (2, 1, "warm"),
        (2, 2, "dawn"),
        (2, 3, "calm"),
        (2, 4, "breath"),
        (2, 0, "unknown"),
        (2, None, "ambient"),
        (9, 1, "unknown"),
    ],
)
async def test_lamp_state(hass, setup, mode, scene, option):
    await setup("AC4221/11", {"D03135": mode, "D03137": scene})
    assert hass.states.get("select.dev_lamp").state == option


async def test_lamp_is_not_changed_while_the_device_is_off(hass, setup):
    _, coordinator = await setup("AC3210/11", {"D03102": 0, "D03135": 0, "D03137": 1})
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.dev_lamp", "option": "warm"},
            blocking=True,
        )
    assert coordinator.connection.sent == []


@pytest.mark.parametrize(
    ("modelid", "reported"), [("AC3210/11", {}), ("HU4209/10", {"D03135": 1})]
)
async def test_no_lamp_without_the_code_or_an_app_control(hass, setup, modelid, reported):
    entry, _ = await setup(modelid, reported)
    assert "select.lamp" not in unique_ids(hass, entry)


@pytest.mark.parametrize(
    ("modelid", "error", "missing", "empty"),
    [
        ("HU5710/03", 0, "off", "off"),
        ("HU5710/03", 0xC100, "off", "on"),
        ("HU4209/10", 0xC400, "on", "off"),
        ("AC3420/10", -0x8000, "on", "off"),
        ("AC3737/10", 0xC100, "off", "on"),
    ],
)
async def test_water_tank(hass, setup, modelid, error, missing, empty):
    _, coordinator = await setup(modelid, {"D03240": error})
    assert hass.states.get("binary_sensor.dev_water_tank_missing").state == missing
    assert hass.states.get("binary_sensor.dev_water_tank_empty").state == empty
    coordinator.threadsafe_set_data({**ONLINE, "D03240": 0})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.dev_water_tank_missing").state == "off"
    assert hass.states.get("binary_sensor.dev_water_tank_empty").state == "off"


@pytest.mark.parametrize(
    ("modelid", "reported"), [("AC3210/11", {"D03240": 0}), ("HU5710/03", {})]
)
async def test_no_water_tank_sensor(hass, setup, modelid, reported):
    entry, _ = await setup(modelid, reported)
    assert not {"binary_sensor.tank_missing", "binary_sensor.tank_empty"} & unique_ids(hass, entry)


async def test_invalid_filter_values_are_unknown(hass, setup):
    await setup("AC3210/11", {"D0540E": 65535, "D05408": 4800, "D0520D": 300, "D05207": 720})
    assert hass.states.get("sensor.dev_hepa_filter_remaining").state == "unknown"
    assert hass.states.get("sensor.dev_hepa_filter_life").state == "unknown"


@pytest.mark.parametrize(
    ("modelid", "code", "hours"),
    [("CX3120/01", 1, 0.5), ("CX3120/01", 2, 1), ("CX3550/01", 1, 0), ("AMF765/10", 1, 0.5)],
)
async def test_half_hour_timer(hass, setup, modelid, code, hours):
    await setup(modelid, {"D03110": code})
    assert float(hass.states.get("number.dev_timer_duration").state) == hours


@pytest.mark.parametrize(("modelid", "code"), [("CX3120/01", 1), ("CX3550/01", 0)])
async def test_half_hour_timer_can_be_restored(hass, setup, modelid, code):
    _, coordinator = await setup(modelid, {"D03110": 0})
    for value in (0.5, 0, 1):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": "number.dev_timer_duration", "value": value},
            blocking=True,
        )
    assert coordinator.connection.sent == [{"D03110": code}, {"D03110": 0}, {"D03110": 2}]


@pytest.mark.parametrize(
    ("modelid", "reported", "lock"),
    [
        ("HU5600/03", {"D03138": 0}, True),
        ("HU1509/00", {}, False),
        ("HU5710/03", {}, True),
        ("HU4209/00", {"D03138": 0}, False),
    ],
)
async def test_humidifier_child_lock(hass, setup, modelid, reported, lock):
    entry, _ = await setup(modelid, reported)
    assert ("switch.child_lock" in unique_ids(hass, entry)) is lock


@pytest.mark.parametrize(
    ("modelid", "presets", "step", "entities"),
    [
        ("AC0850/11", ["auto", "sleep", "turbo"], None, set()),
        (
            "AC0950/10", ["auto", "sleep", "medium", "turbo"], None,
            TIMER | {"switch.child_lock", "select.display_brightness"},
        ),
        (
            "AC3737/10", ["auto", "sleep", "turbo"], 50,
            {"switch.child_lock", "select.display_brightness"},
        ),
        ("AMF765/10", ["auto", "sleep", "turbo"], 10, TIMER | {"switch.child_lock"}),
    ],
)
async def test_models_added_in_0_6(hass, setup, modelid, presets, step, entities):
    entry, coordinator = await setup(modelid, {"D0310C": 17, "D03135": 0})
    assert unique_ids(hass, entry) == DIAGNOSTIC | {"fan.fan", "switch.beep"} | entities
    attributes = hass.states.get("fan.dev").attributes
    assert attributes["preset_modes"] == presets
    assert attributes["preset_mode"] == "sleep"
    assert attributes.get("percentage_step") == step
    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.dev", "preset_mode": "turbo"}, blocking=True
    )
    expected = [{"D0310C": 18}]
    if step:
        await hass.services.async_call(
            "fan", "set_percentage", {"entity_id": "fan.dev", "percentage": 100}, blocking=True
        )
        expected.append({"D0310C": 100 // step})
    assert coordinator.connection.sent == expected


SETTINGS = {
    "D03134": "standby_sensors",
    "D03133": "standby_temperature",
    "D03112": "display",
    "D0313C": "continue_humidification",
    "D03115": "allergy_sleep",
    "D03138": "auto_quick_dry",
}


async def test_reported_settings(hass, setup):
    """The app shows these settings on any model that reports the code."""
    entry, coordinator = await setup("HU5710/03", {code: 0 for code in SETTINGS})
    registry = er.async_get(hass)
    for code, key in SETTINGS.items():
        entity_id = registry.async_get_entity_id("switch", DOMAIN, f"dev1_{key}")
        on, off = (0, 1) if code == "D03112" else (1, 0)  # the display code is inverted
        assert hass.states.get(entity_id).state == ("on" if on == 0 else "off")
        coordinator.connection.sent.clear()
        for service in ("turn_on", "turn_off"):
            await hass.services.async_call(
                "switch", service, {"entity_id": entity_id}, blocking=True
            )
        assert coordinator.connection.sent == [{code: on}, {code: off}]


async def test_settings_are_not_created_unless_reported_or_twice(hass, setup, caplog):
    entry, _ = await setup("CX7550/01", {"D03133": 1})
    ids = unique_ids(hass, entry)
    assert "switch.standby_temperature" in ids  # from the CX7550 profile
    assert not {f"switch.{key}" for key in SETTINGS.values()} - {"switch.standby_temperature"} & ids
    assert "does not generate unique IDs" not in caplog.text


async def test_auto_priority(hass, setup):
    _, coordinator = await setup("AC3420/10", {"D0313E": 1})
    entity_id = "select.dev_auto_mode_priority"
    assert hass.states.get(entity_id).state == "air_quality"
    await hass.services.async_call(
        "select", "select_option", {"entity_id": entity_id, "option": "humidity"}, blocking=True
    )
    assert coordinator.connection.sent == [{"D0313E": 2}]


@pytest.mark.parametrize(
    ("power", "error", "sent"),
    [
        (1, 0xC100, [{"D03139": 1}]),
        (0, 0xC100, []),  # off
        (1, 0, []),  # water in the tank
        (1, 0xC500, []),  # no tank
        (1, 0xC800, []),  # switched off because of the empty tank
    ],
)
async def test_quick_dry(hass, setup, power, error, sent):
    _, coordinator = await setup(
        "HU5710/03", {"D03102": power, "D03139": 0, "D0313A": 0, "D03240": error}
    )
    assert hass.states.get("sensor.dev_quickdry_progress").state == "0"
    call = hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.dev_quickdry"}, blocking=True
    )
    if sent:
        await call
    else:
        with pytest.raises(ServiceValidationError):
            await call
    assert coordinator.connection.sent == sent
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.dev_quickdry"}, blocking=True
    )
    assert coordinator.connection.sent == [*sent, {"D03139": 0}]


@pytest.mark.parametrize(
    ("modelid", "reported", "sent"),
    [
        ("AC3420/10", {}, [{"D03128": 60}]),
        ("AC3420/10", {"D0310A": 2}, [{"D03128": 60}]),
        ("AC3737/10", {"D0310A": 4}, [{"D03128": 60}]),
        ("AC3737/10", {"D0310A": 2}, []),  # no tank
        ("AC3737/10", {}, []),  # the app locks it without the code, too
        ("AC3420/10", {"D03102": 0}, []),
    ],
)
async def test_target_humidity_of_purifiers(hass, setup, modelid, reported, sent):
    _, coordinator = await setup(modelid, {"D03128": 50, **reported})
    state = hass.states.get("number.dev_target_humidity")
    assert state.state == "50"
    assert [state.attributes[key] for key in ("min", "max", "step")] == [40, 70, 10]
    call = hass.services.async_call(
        "number", "set_value", {"entity_id": "number.dev_target_humidity", "value": 60},
        blocking=True,
    )
    if sent:
        await call
    else:
        with pytest.raises(ServiceValidationError):
            await call
    assert coordinator.connection.sent == sent


async def test_classic_purifier_and_shared_filter_log(hass, setup):
    from homeassistant.helpers.storage import Store

    load = Store.async_load

    async def slow_load(self):
        await asyncio.sleep(0)  # as with real disk I/O, let the other platform run
        return await load(self)

    with patch.object(Store, "async_load", slow_load):
        entry, coordinator = await setup(
            "AC2889/10", {"pwr": "1", "mode": "M", "om": "2", "pm25": 4, "cl": False}
        )
    assert hass.states.get("fan.dev").attributes["percentage"] == 60
    assert hass.states.get("sensor.dev_pm2_5").state == "4"
    assert not {"switch.beep", "number.timer_hours"} & unique_ids(hass, entry)

    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.dev", "preset_mode": "auto"}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.dev_child_lock"}, blocking=True
    )
    assert coordinator.connection.sent == [{"pwr": "1", "mode": "P"}, {"cl": True}]

    # The button and the sensor come from different platforms but share one log.
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.dev_hepa_filter_changed"}, blocking=True
    )
    assert float(hass.states.get("sensor.dev_hepa_filter_in_use").state) == 0


CLASSIC_SPEED_CASES = [
    # model, firmware, percentage, sent
    ("AC2889/10", None, 20, [{"pwr": "1", "mode": "M", "om": "s"}]),
    ("AC1214/10", None, 100, [{"mode": "M"}, {"om": "t"}]),
    ("AC2729/10", None, 25, [{"mode": "M", "om": "1"}]),
    ("AC3829/10", None, 75, [{"mode": "M", "om": "3"}]),
    ("AC4558/50", None, 50, [{"om": "1"}]),
    ("AC4236/10", "Ms4408", 50, [{"mode": "M", "om": "1"}]),
]


@pytest.mark.parametrize(("modelid", "firmware", "percentage", "sent"), CLASSIC_SPEED_CASES)
async def test_classic_speeds(hass, setup, modelid, firmware, percentage, sent):
    _, coordinator = await setup(modelid, {"pwr": "1", "mode": "P"}, swversion=firmware)
    await hass.services.async_call(
        "fan", "set_percentage", {"entity_id": "fan.dev", "percentage": percentage}, blocking=True
    )
    assert coordinator.connection.sent == sent
    reported = {key: value for values in sent for key, value in values.items()}
    coordinator.threadsafe_set_data({**ONLINE, "mode": "AG", **reported, "pwr": "1"})
    await hass.async_block_till_done()
    state = hass.states.get("fan.dev")
    assert state.attributes["percentage"] == percentage
    assert state.attributes["preset_mode"] is None


@pytest.mark.parametrize(
    ("modelid", "firmware", "preset", "mode"),
    [
        ("AC1214/10", None, "night_sense", "N"),
        ("AC2729/10", None, "sleep", "S"),
        ("AC2939/10", "Ms2105", "gentle", "GT"),
        ("AC3858/50", "Ms4305", "turbo", "T"),
        ("AC4236/10", "Ms4408", "allergy_sleep", "AS"),
    ],
)
async def test_classic_modes_are_presets(hass, setup, modelid, firmware, preset, mode):
    _, coordinator = await setup(modelid, {"pwr": "1", "mode": "P"}, swversion=firmware)
    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.dev", "preset_mode": preset}, blocking=True
    )
    assert coordinator.connection.sent == [{"mode": mode}]
    coordinator.threadsafe_set_data({**ONLINE, "pwr": "1", "mode": mode, "om": "s"})
    await hass.async_block_till_done()
    state = hass.states.get("fan.dev")
    assert state.attributes["preset_mode"] == preset
    assert state.attributes.get("percentage") is None


async def test_classic_wifi_version_adds_the_slider_later(hass, setup):
    reported = {"pwr": "1", "mode": "M", "om": "2"}
    _, coordinator = await setup("AC3858/50", reported, swversion="Ms4305")
    assert "percentage" not in hass.states.get("fan.dev").attributes
    coordinator.threadsafe_set_data(
        {**ONLINE, **reported, "WifiVersion": "AWS_Philips_AIR@62.1"}
    )
    await hass.async_block_till_done()
    attributes = hass.states.get("fan.dev").attributes
    assert (attributes["percentage"], attributes["percentage_step"]) == (100, 50)


async def test_ac4236_presets_and_filters(hass, setup):
    entry, coordinator = await setup(
        "AC4236/10", {"pwr": "1", "mode": "AG", "ddp": "0", "rddp": "2", "tvoc": 1,
                      "fltsts1": 1200, "flttotal1": 4800, "flttotal2": 2400},
        swversion="Ms4408",
    )
    state = hass.states.get("fan.dev")
    assert state.attributes["preset_modes"] == ["auto", "sleep", "turbo", "allergy_sleep"]
    assert state.attributes["preset_mode"] == "auto"
    assert hass.states.get("select.dev_display").state == "gas"
    assert hass.states.get("sensor.dev_gas_index").state == "1"
    assert hass.states.get("sensor.dev_hepa_filter_life").state == "25"
    ids = unique_ids(hass, entry)
    assert "switch.purifier_cl" in ids
    assert not [key for key in ids if "carbon" in key or "fltsts2" in key]
    assert not {"select.purifier_mode", "humidifier.purifier_humidifier"} & ids  # one program
    for preset in ("allergy_sleep", "auto"):
        await hass.services.async_call(
            "fan", "set_preset_mode", {"entity_id": "fan.dev", "preset_mode": preset},
            blocking=True,
        )
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": "select.dev_light_brightness", "option": "off"}, blocking=True,
    )
    assert coordinator.connection.sent == [
        {"mode": "AS"}, {"mode": "AG"}, {"uil": "0", "aqil": 0},
    ]


async def test_ac4558_speed_a_means_auto(hass, setup):
    _, coordinator = await setup("AC4558/50", {"pwr": "1", "mode": "F", "om": "1"})
    state = hass.states.get("fan.dev")
    assert (state.attributes["preset_mode"], state.attributes["percentage"]) == (None, 50)
    assert hass.states.get("select.dev_auto_program").state == "gas"
    await hass.services.async_call(
        "fan", "set_preset_mode", {"entity_id": "fan.dev", "preset_mode": "auto"}, blocking=True
    )
    assert coordinator.connection.sent == [{"mode": "F", "om": "a"}]
    coordinator.threadsafe_set_data({**ONLINE, "pwr": "1", "mode": "F", "om": "a"})
    await hass.async_block_till_done()
    assert hass.states.get("fan.dev").attributes["preset_mode"] == "auto"


async def test_classic_mode_waits_until_the_device_is_on(hass, setup):
    _, coordinator = await setup("AC3829/10", {"D03102": None, "pwr": "0", "mode": "P"})
    call = hass.async_create_task(
        hass.services.async_call(
            "fan", "turn_on", {"entity_id": "fan.dev", "preset_mode": "auto"}, blocking=True
        )
    )
    await asyncio.sleep(0.05)
    assert coordinator.connection.sent == [{"pwr": "1"}]
    coordinator.threadsafe_set_data({"ConnectType": "Online", "pwr": "1", "mode": "P"})
    await call
    assert coordinator.connection.sent == [{"pwr": "1"}, {"mode": "P"}]


async def test_purifier_with_humidifier(hass, setup):
    reported = {"D03102": None, "pwr": "1", "mode": "P", "func": "P", "rhset": 50, "rh": 43, "temp": 21,
                "wicksts": 4800, "err": 0x8000}
    _, coordinator = await setup("AC3829/10", reported)
    entity_id = "humidifier.dev_humidifier"
    state = hass.states.get(entity_id)
    assert state.state == "off"
    assert [state.attributes[key] for key in ("min_humidity", "max_humidity", "humidity")] == [
        40, 70, 50,
    ]
    assert hass.states.get("sensor.dev_humidity").state == "43"
    assert float(hass.states.get("sensor.dev_temperature").state) == 21
    assert hass.states.get("binary_sensor.dev_water_tank_missing").state == "on"
    assert hass.states.get("binary_sensor.dev_water_tank_empty").state == "off"
    for service, data in (("turn_on", {}), ("set_humidity", {"humidity": 62}), ("turn_off", {})):
        await hass.services.async_call(
            "humidifier", service, {"entity_id": entity_id, **data}, blocking=True
        )
    sent = [{"func": "PH"}, {"func": "PH", "rhset": 60}, {"func": "P"}]
    assert coordinator.connection.sent == sent
    coordinator.threadsafe_set_data({**ONLINE, **reported, "pwr": "0", "func": "PH"})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "off"
    await hass.services.async_call(
        "humidifier", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    assert coordinator.connection.sent == sent  # already off
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "humidifier", "set_humidity", {"entity_id": entity_id, "humidity": 50}, blocking=True
        )
    call = hass.async_create_task(
        hass.services.async_call("humidifier", "turn_on", {"entity_id": entity_id}, blocking=True)
    )
    await asyncio.sleep(0.05)
    assert coordinator.connection.sent == [*sent, {"pwr": "1"}]
    coordinator.threadsafe_set_data({"ConnectType": "Online", **reported})
    await call
    assert coordinator.connection.sent == [*sent, {"pwr": "1"}, {"func": "PH"}]


async def test_reported_firmware_wins_over_the_device_list(hass, setup):
    entry, coordinator = await setup("AC3858/50", {"pwr": "1", "mode": "AG"}, swversion="Ms4407")
    assert "switch.purifier_cl" not in unique_ids(hass, entry)
    for _ in range(2):
        coordinator.threadsafe_set_data({**ONLINE, "pwr": "1", "mode": "AG", "swversion": "Ms4408"})
        await hass.async_block_till_done()
    assert "switch.purifier_cl" in unique_ids(hass, entry)
    assert "allergy_sleep" in hass.states.get("fan.dev").attributes["preset_modes"]


async def test_ac2889_entities_are_unchanged(hass, setup):
    entry, _ = await setup("AC2889/10", {"pwr": "1", "mode": "P"})
    sensors = {"pm25", "iaql", "fltsts0", "fltsts1", "fltsts2", "dtrs", "err"}
    filters = ("hepa", "carbon", "prefilter")
    assert unique_ids(hass, entry) == (
        DIAGNOSTIC
        | {"fan.fan", "switch.purifier_cl", "switch.purifier_uil"}
        | {f"select.purifier_{key}" for key in ("mode", "aqil", "ddp", "dt")}
        | {f"sensor.purifier_{key}" for key in sensors}
        | {f"button.filterlog_{key}_changed" for key in filters}
        | {f"sensor.filterlog_{key}_{kind}" for key in filters for kind in ("in_use", "average")}
    )
    assert hass.states.get("fan.dev").attributes["preset_modes"] == ["auto"]


async def test_speed_waits_until_the_device_is_on(hass, setup):
    _, coordinator = await setup("CX7550/10", {"D03102": 0, "D0310C": 1})
    call = hass.async_create_task(
        hass.services.async_call(
            "fan", "turn_on", {"entity_id": "fan.dev", "percentage": 100}, blocking=True
        )
    )
    await asyncio.sleep(0.05)
    assert coordinator.connection.sent == [{"D03102": 1}]
    coordinator.threadsafe_set_data(ONLINE)
    await call
    assert coordinator.connection.sent == [{"D03102": 1}, {"D0310C": 82}]
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": "select.dev_display_brightness", "option": "off"}, blocking=True,
    )
    assert coordinator.connection.sent[-1] == {"D03105": 0}  # D03104 is a separate switch


@pytest.mark.parametrize(
    ("modelid", "entity_id"),
    [("CX3550/01", "fan.dev"), ("AC2889/10", "fan.dev"), ("HU5710/03", "humidifier.dev")],
)
async def test_state_is_unknown_until_the_device_reports(hass, setup, modelid, entity_id):
    """Showing "off" after a restart would trigger automations."""
    _, coordinator = await setup(modelid, {})
    coordinator.threadsafe_set_data({})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unknown"
    coordinator.threadsafe_set_data({"ConnectType": "Online", "D03102": None})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unknown"


async def test_classic_values_have_the_app_types_when_not_reported(hass, setup):
    _, coordinator = await setup("AC2889/10", {"pwr": "1"})
    for domain, service, data in (
        ("switch", "turn_on", {"entity_id": "switch.dev_child_lock"}),
        ("switch", "turn_off", {"entity_id": "switch.dev_button_lights"}),
        ("select", "select_option", {"entity_id": "select.dev_light_brightness", "option": "50"}),
    ):
        await hass.services.async_call(domain, service, data, blocking=True)
    assert coordinator.connection.sent == [{"cl": True}, {"uil": "0"}, {"aqil": 50}]


async def test_reload_and_unload(hass, setup):
    entry, _ = await setup("AC3210/11", {"D03221": 7})
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.data[DOMAIN]


async def test_diagnostics_are_redacted(hass, setup):
    entry, _ = await setup("CX3550/01", {"DeviceId": "dev1"}, activate_ip="203.0.113.9")
    dump = str(await async_get_config_entry_diagnostics(hass, entry))
    for secret in ("me@example.com", "uid", "dev1", "203.0.113.9", "aabb", "'Dev'"):
        assert secret not in dump.replace("unique_id", "")
