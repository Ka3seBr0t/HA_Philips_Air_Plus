"""Profiles of the classic-key purifiers (no Home Assistant import, like models.py).

Source: the Philips Air+ app 3.21.0, compared with kongo09/philips-airpurifier-coap. Only
the AC2889/10 was verified on a device.

The app picks the controls by model number, except for the series with the firmware names
Ms2xxx, Ms3xxx and Ms4xxx (AC29xx, AC30xx, AC38xx, AC42xx). There the firmware decides
which modes and speeds exist, so two units of one model can differ.

As Home Assistant asks for and as the app does, the slider only holds the speeds, and
modes such as sleep are presets. On the AC28xx, AC3259, AC45xx and AC56xx "sleep" is a speed.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import re


@dataclass(frozen=True)
class ClassicProfile:
    """What a classic-key purifier supports, and the values it uses."""

    auto_programs: dict[str, str]  # option of the auto program select -> mode
    speeds: tuple[str, ...]  # "om" value of each slider step, empty = no slider
    speeds_wifi_62: tuple[str, ...] = ()  # with WiFi firmware 62 or newer
    presets: dict[str, str] = field(default_factory=dict)  # presets besides auto -> mode
    auto_speed: str | None = None  # "om" value that means auto, if "mode" does not tell
    # Send the power together with mode and speed. The app never does that, but it is how
    # the AC2889 was verified. Others are switched on first.
    power_with_mode: bool = False
    speed_mode: str | None = "M"  # "mode" sent with a speed
    speed_after_mode: bool = False  # send "om" on its own after "mode"
    light_with_brightness: bool = True  # send "uil" with "aqil", as the app does
    display_key: str = "ddp"  # key that reports the display setting; written is always "ddp"
    gas: bool = False  # has a gas sensor
    carbon_filter: bool = True
    child_lock: bool = True
    humidifier: bool = False

    def available_speeds(self, wifi_version: object) -> tuple[str, ...]:
        """Speeds, which can depend on the reported WifiVersion."""
        if self.speeds_wifi_62 and _wifi_number(wifi_version) >= 62:
            return self.speeds_wifi_62
        return self.speeds

    @staticmethod
    def tank_missing(error: int) -> bool:
        """Whether the "err" value says that the water tank is not installed."""
        return error & 0xFFFF == 0x8000 or error & 0xC400 == 0xC400

    @classmethod
    def tank_empty(cls, error: int) -> bool:
        """Whether the "err" value asks to refill the installed water tank."""
        return not cls.tank_missing(error) and error & 0xC100 == 0xC100


def _wifi_number(version: object) -> float:
    """62.1 for "AWS_Philips_AIR@62.1" or "62.1@...", 0 if there is no number."""
    text = str(version or "")
    if "AWS_Philips_AIR" in text:
        text = text.partition("@")[2]
    try:
        return float(text.partition("@")[0])
    except ValueError:
        return 0


COMFORT = ClassicProfile(  # AC28xx, AC3259
    auto_programs={"general": "P", "allergen": "A", "bacteria": "B"},
    speeds=("s", "1", "2", "3", "t"),
    power_with_mode=True,
    light_with_brightness=False,
)
MICROCUBE = replace(COMFORT, gas=True, display_key="rddp")  # AC56xx

SIMBA = ClassicProfile(  # AC12xx
    auto_programs={"general": "P", "allergen": "A"},
    speeds=("1", "2", "3", "t"),
    presets={"night_sense": "N"},
    speed_after_mode=True,
)

MARIO = ClassicProfile(  # AC3829, purifier with humidifier
    auto_programs={"general": "P", "allergen": "A"},
    speeds=("1", "2", "3", "t"),
    presets={"sleep": "S"},
    humidifier=True,
)
MICROMARIO = replace(MARIO, display_key="rddp")  # AC27xx

O2 = ClassicProfile(  # AC45xx, the speed "a" means auto and "mode" only names the program
    auto_programs={"general": "AG", "pollution": "P", "allergen": "A", "gas": "F"},
    speeds=("s", "1", "2", "t"),
    speed_mode=None,
    auto_speed="a",
    display_key="rddp",
    gas=True,
)

MARS_LIGHT = ClassicProfile(  # Ms2xxx
    auto_programs={"general": "AG"},
    speeds=(),
    presets={"sleep": "S", "gentle": "GT", "turbo": "T"},
    display_key="rddp",
    carbon_filter=False,
)
MARS = replace(MARS_LIGHT, presets={"sleep": "S", "turbo": "T"}, gas=True)
MARS_WIFI = replace(MARS, speeds_wifi_62=("1", "2"))  # Ms33xx, Ms43xx
MARTE = replace(  # Ms34xx, Ms44xx
    MARS, speeds=("1", "2"), presets={**MARS.presets, "allergy_sleep": "AS"}
)

_BY_NUMBER_PREFIX = {
    "AC12": SIMBA,
    "AC27": MICROMARIO,
    "AC28": COMFORT,
    "AC3259": COMFORT,
    "AC3829": MARIO,
    "AC45": O2,
    "AC56": MICROCUBE,
}
# Sold in China only, with other modes than the rest of the AC56xx.
_NOT_SUPPORTED = ("AC5665",)

# Used if the cloud does not name an Ms firmware (second source only, as is the child lock).
_MARS_BY_NUMBER = {
    **dict.fromkeys(("AC2936", "AC2939", "AC2958", "AC2959"), MARS_LIGHT),
    **dict.fromkeys(("AC3836", "AC3854", "AC3858"), MARS_WIFI),
    **dict.fromkeys(
        ("AC3021", "AC3033", "AC3036", "AC3039", "AC3055", "AC3059", "AC4231", "AC4236"),
        MARTE,
    ),
}
_MARTE_MODEL_IDS = ("AC3854/51", "AC3858/51", "AC3858/83", "AC3858/86")
_NO_LOCK = ("AC3021", "AC3836")
_NO_LOCK_IDS = ("AC3854/50",)


def _mars_profile(firmware: int, chinese: bool) -> ClassicProfile | None:
    """Profile of an Ms firmware; only newer ones have a child lock."""
    series = firmware // 100
    if 2000 <= firmware < 3000:
        return replace(MARS_LIGHT, child_lock=firmware >= 2103)
    if not 3000 <= firmware < 5000:
        return None
    if series in (34, 44) and not chinese:
        return replace(MARTE, child_lock=3409 <= firmware < 4000 or firmware >= 4408)
    profile = MARS_WIFI if series in (33, 43) and not chinese else MARS
    return replace(profile, child_lock=3308 <= firmware < 3400 or 4308 <= firmware < 4400)


def find_classic_profile(modelid: str, firmware: object) -> ClassicProfile | None:
    """Profile for a model id ("AC4236/10") and firmware name ("Ms4408"), None if unknown."""
    number = modelid.partition("/")[0]
    if number in _NOT_SUPPORTED:
        return None
    for prefix, profile in _BY_NUMBER_PREFIX.items():
        if number.startswith(prefix):
            return profile
    chinese = "/0" in modelid
    match = re.fullmatch(r"Ms(\d{4})", str(firmware or "").strip())
    if match and (profile := _mars_profile(int(match[1]), chinese)):
        return profile
    return _mars_by_number(number, modelid, chinese)


def _mars_by_number(number: str, modelid: str, chinese: bool) -> ClassicProfile | None:
    """Profile without a firmware name; leaves out what may not exist on the unit."""
    profile = _MARS_BY_NUMBER.get(number)
    if profile is None or profile is MARS_LIGHT:
        return profile
    if chinese:
        return replace(MARS, child_lock=False)
    if modelid in _MARTE_MODEL_IDS:
        return MARTE
    return replace(profile, child_lock=modelid not in _NO_LOCK_IDS and number not in _NO_LOCK)
