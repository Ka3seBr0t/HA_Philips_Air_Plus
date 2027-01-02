"""Every referenced translation exists, and the languages agree."""
import json
from pathlib import Path

from custom_components.philips_airplus import classic_models as classic, models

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
    for key, fan in entity["fan"].items():
        presets = fan["state_attributes"]["preset_mode"]["state"]
        assert set(icons["fan"][key]["state_attributes"]["preset_mode"]["state"]) == set(presets)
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


def test_d_code_models_are_not_classic():
    assert models.is_classic_purifier({"modelid": "AC2889/10"})
    for modelid in ("AC3210/11", "AC3360/11", "AC0850/11", "AC1715/10", "CX3550/01", None):
        assert not models.is_classic_purifier({"modelid": modelid})


def test_classic_profile_follows_the_app():
    """By model number, then firmware name. Without one, the second source decides."""
    cases = {
        ("AC2889/10", None): classic.COMFORT,
        ("AC3259/10", "Ms4408"): classic.COMFORT,
        ("AC5660/10", None): classic.MICROCUBE,
        ("AC1214/10", None): classic.SIMBA,
        ("AC2729/10", None): classic.MICROMARIO,
        ("AC3829/10", None): classic.MARIO,
        ("AC4558/50", None): classic.O2,
        ("AC4236/10", None): classic.MARTE,
        ("AC3858/50", "unknown"): classic.MARS_WIFI,
        ("AC3858/51", None): classic.MARTE,
        ("AC2939/10", None): classic.MARS_LIGHT,
        ("AC5665/00", None): None,
        ("AC1715/10", "0.1.0"): None,
        ("AC3210/11", "Ms4408"): None,  # a D-code model stays one
        ("", "Ms1234"): None,
    }
    for (modelid, firmware), profile in cases.items():
        assert models.get_classic_profile({"modelid": modelid, "swversion": firmware}) == profile
    for modelid in ("AC4236/00", "AC3021/00", "AC3858/00"):  # Chinese variants
        found = models.get_classic_profile({"modelid": modelid})
        assert (found.speeds, found.speeds_wifi_62, found.child_lock) == ((), (), False)
        assert list(found.presets) == ["sleep", "turbo"]
    assert not models.get_classic_profile({"modelid": "AC3854/50"}).child_lock
    assert models.is_classic_purifier({"modelid": "AC2889/10", "type": "Pluto"})
    assert models.get_classic_profile({"type": "Unicorn", "swversion": "Ms4408"}) is None
    assert models.get_classic_profile(None) is None


def test_mars_firmware_decides_modes_and_child_lock():
    def find(firmware, modelid="AC3858/50"):
        return models.get_classic_profile({"modelid": modelid, "swversion": firmware})

    light, full = find("Ms2105"), find("Ms4408")
    assert (light.available_speeds(None), list(light.presets)) == ((), ["sleep", "gentle", "turbo"])
    assert full.available_speeds(None) == ("1", "2")
    assert full.presets == {"sleep": "S", "turbo": "T", "allergy_sleep": "AS"}
    chinese = find("Ms4408", "AC4236/00")
    assert (chinese.available_speeds(None), list(chinese.presets)) == ((), ["sleep", "turbo"])
    for wifi, expected in (
        (None, ()),
        ("AWS_Philips_AIR@61.9", ()),
        ("AWS_Philips_AIR@62.1", ("1", "2")),
        ("62.1@x", ("1", "2")),
        ("AWS_Philips_AIR", ()),
    ):
        assert find("Ms4305").available_speeds(wifi) == expected
    assert find("Ms4101").available_speeds("AWS_Philips_AIR@70") == ()
    locks = {"Ms2102": False, "Ms2103": True, "Ms3307": False, "Ms3308": True, "Ms3408": False,
             "Ms3409": True, "Ms4307": False, "Ms4308": True, "Ms4407": False, "Ms4408": True}
    assert {firmware: find(firmware).child_lock for firmware in locks} == locks


def test_classic_water_tank_bits():
    cases = {  # err: (missing, empty)
        0: (False, False), 0x8000: (True, False), -0x8000: (True, False),
        0xC400: (True, False), 0xC100: (False, True), 0xC001: (False, False),
    }
    for error, expected in cases.items():
        assert (classic.MARIO.tank_missing(error), classic.MARIO.tank_empty(error)) == expected


def test_classic_options_have_translations():
    entity = json.loads((ROOT / "strings.json").read_text())["entity"]
    programs = entity["select"]["auto_program"]["state"]
    presets = entity["fan"]["purifier"]["state_attributes"]["preset_mode"]["state"]
    for profile in vars(classic).values():
        if isinstance(profile, classic.ClassicProfile):
            assert set(profile.auto_programs) <= set(programs)
            assert set(profile.presets) <= set(presets)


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
