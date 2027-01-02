"""Every referenced translation exists, and the languages agree."""
import json
from pathlib import Path

from custom_components.philips_airplus import models

ROOT = Path(models.__file__).parent


def keys(value, path=()):
    if not isinstance(value, dict):
        return {path}
    return set().union(*(keys(v, (*path, k)) for k, v in value.items()))


def test_translations_match():
    strings = json.loads((ROOT / "strings.json").read_text())
    assert strings == json.loads((ROOT / "translations/en.json").read_text())
    assert keys(strings) == keys(json.loads((ROOT / "translations/de.json").read_text()))


def test_every_control_has_a_name_and_an_icon():
    entity = json.loads((ROOT / "strings.json").read_text())["entity"]
    icons = json.loads((ROOT / "icons.json").read_text())["entity"]
    for platform in ("binary_sensor", "number", "select", "switch"):
        assert set(icons[platform]) == set(entity[platform])
        for key, icon in icons[platform].items():
            if platform == "select" and "state" in icon:
                assert set(icon["state"]) <= set(entity[platform][key]["state"])
    assert set(icons["sensor"]) <= set(entity["sensor"])
    for key, *_ in models.REPORTED_SETTINGS:
        assert key in entity["switch"]


def test_profile_translations_exist():
    entity = json.loads((ROOT / "strings.json").read_text())["entity"]
    for profile in models._PROFILES.values():
        if not profile.presets:
            continue
        platform, attr = ("humidifier", "mode") if profile.humidifier else ("fan", "preset_mode")
        states = entity[platform][profile.translation_key]["state_attributes"][attr]["state"]
        assert set(states) == set(profile.presets)
        assert set(profile.display_options) <= set(entity["select"]["display_brightness"]["state"])
        assert profile.lock_key is None or profile.lock_key in entity["switch"]
        assert set(profile.indicator_options) <= set(entity["select"]["display_indicator"]["state"])
        assert all(key in entity["switch"] for key, *_ in profile.setting_switches)
        if profile.water_tank:
            assert set(entity["binary_sensor"]) == {"tank_missing", "tank_empty"}
        lamp_options = {*profile.lamp_modes, *models.LAMP_SCENES}
        assert lamp_options <= set(entity["select"]["lamp"]["state"])


def test_fan_levels_match_the_speeds():
    for profile in models._PROFILES.values():
        if profile.fan_levels and profile.mode_percentages is not None:
            # every level must be a speed the fan entity knows, in slider order
            pct = [profile.mode_percentages[code] for code in profile.fan_levels]
            assert pct == sorted(pct)
            assert len(profile.fan_levels) == profile.speed_count
    cx7550 = models._PROFILES["CX7550"]
    assert cx7550.level_for_code(81) == 11
    assert cx7550.level_for_code(82) == 12
    assert cx7550.level_for_code(55) is None
    assert cx7550.level_for_code(None) is None


def test_lamp_modes_follow_the_app():
    lamps = {name: list(profile.lamp_modes) for name, profile in models._PROFILES.items()}
    assert lamps["AC3210"] == ["off", "air_quality", "ambient"]
    assert lamps["HU5710"] == lamps["HU1509"] == ["off", "humidity", "ambient"]
    assert lamps["AC3360"] == ["off", "air_quality", "ambient", "fire", "fun_purification"]
    # The app has no lamp control for these.
    for name in ("HU4209", "HU4210", "CX3550", "CX7550", "CX3120"):
        assert lamps[name] == []


def test_classic_models_are_listed_explicitly():
    assert models.is_classic_purifier({"modelid": "AC2889/10"})
    for modelid in ("AC3210/11", "AC3360/11", "AC0850/11", "AC1715/10", "CX3550/01", None):
        assert not models.is_classic_purifier({"modelid": modelid})


def test_profile_is_chosen_by_model_then_type():
    assert models.get_profile({"modelid": "CX3550/01"}) is models.CX3550
    assert models.get_profile({"modelid": "HU5710/03", "type": "Stargazer"}) is models.HU5710
    assert models.get_profile({"modelid": "AC3600/10", "type": "Unicorn"}) is models.AC3210
    assert models.get_profile({"modelid": "AC0850/11"}) is models.AC0850
    assert models.get_profile({"modelid": "AC3737/10", "type": "Carnation"}) is models.AC3737
    # The AMF870 and AMF970 can heat, so their type must not select the AMF765 profile.
    for info in (
        {"modelid": "AC1715/10"}, {"modelid": "AMF870/15", "type": "Pegasus"},
        {"type": "Apollo"}, {}, None,
    ):
        assert models.get_profile(info) is models.BASIC


def test_water_tank_bits():
    hu, ac = models.HU5710, models.AC3420
    cases = {  # D03240: (missing, empty)
        0: (False, False),
        0xC100: (False, True),
        0xC100 - 0x10000: (False, True),  # the same bits as a signed number
        0xC400: (True, False),
        0xC500: (True, False),
        0xC800: (False, True),
        0xC020: (False, False),  # clean the wick
        0x0100: (False, False),  # one bit alone means nothing
    }
    for error, expected in cases.items():
        assert (hu.tank_missing(error), hu.tank_empty(error)) == expected, hex(error)
    for error in (0x8000, -0x8000):
        assert ac.tank_missing(error) and not ac.tank_empty(error)
        assert not hu.tank_missing(error)
    assert ac.tank_empty(0xC100) and not ac.tank_missing(0xC100)
