"""Profiles of the classic-key purifiers (no Home Assistant import, like models.py).

Source: the Philips Air+ app 3.21.0, compared with kongo09/philips-airpurifier-coap. Only
the AC2889/10 was verified on a device.

The app picks the controls by model number, except for the series with the firmware names
Ms2xxx, Ms3xxx and Ms4xxx (AC29xx, AC30xx, AC38xx, AC42xx). There the firmware decides
which modes and speeds exist, so two units of one model can differ.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import re

# A slider step: the "om" value the device reports for it, and the values that select it.
SpeedStep = tuple[str, dict[str, str]]


def _manual(*speeds: str) -> tuple[SpeedStep, ...]:
    return tuple((om, {"mode": "M", "om": om}) for om in speeds)


@dataclass(frozen=True)
class ClassicProfile:
    """What a classic-key purifier supports, and the values it uses."""

    auto_programs: dict[str, str]  # option of the auto program select -> mode
    speeds: tuple[SpeedStep, ...]
    speeds_wifi_62: tuple[SpeedStep, ...] | None = None  # with WiFi firmware 62 or newer
    presets: dict[str, str] = field(default_factory=dict)  # presets besides auto -> mode
    auto_speed: str | None = None  # "om" value that means auto, if "mode" does not tell
    # Send the power together with mode and speed. The app never does that, but it is how
    # the AC2889 was verified. Others are switched on first.
    power_with_mode: bool = False
    speed_after_mode: bool = False  # send "om" on its own after "mode"
    light_with_brightness: bool = True  # send "uil" along with "aqil", as the app does
    display_key: str = "ddp"  # key that reports the display setting; written is always "ddp"
    gas: bool = False  # has a gas sensor
    carbon_filter: bool = True
    child_lock: bool = True
    humidifier: bool = False

    def speed_steps(self, wifi_version: object) -> tuple[SpeedStep, ...]:
        """Slider steps, which can depend on the reported WifiVersion."""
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


_SLEEP: SpeedStep = ("s", {"mode": "S"})
_TURBO: SpeedStep = ("t", {"mode": "T"})

COMFORT = ClassicProfile(  # AC28xx, AC3259
    auto_programs={"general": "P", "allergen": "A", "bacteria": "B"},
    speeds=_manual("s", "1", "2", "3", "t"),
    power_with_mode=True,
    light_with_brightness=False,
)
MICROCUBE = replace(COMFORT, gas=True, display_key="rddp")  # AC56xx

SIMBA = ClassicProfile(  # AC12xx, "N" is its night mode
    auto_programs={"general": "P", "allergen": "A"},
    speeds=(("s", {"mode": "N"}), *_manual("1", "2", "3", "t")),
    speed_after_mode=True,
)

MARIO = ClassicProfile(  # AC3829, purifier with humidifier
    auto_programs={"general": "P", "allergen": "A"},
    speeds=(_SLEEP, *_manual("1", "2", "3", "t")),
    humidifier=True,
)
MICROMARIO = replace(MARIO, display_key="rddp")  # AC27xx

O2 = ClassicProfile(  # AC45xx, the speed "a" means auto and "mode" only names the program
    auto_programs={"general": "AG", "pollution": "P", "allergen": "A", "gas": "F"},
    speeds=tuple((om, {"om": om}) for om in ("s", "1", "2", "t")),
    auto_speed="a",
    display_key="rddp",
    gas=True,
)

MARS_LIGHT = ClassicProfile(  # Ms2xxx
    auto_programs={"general": "AG"},
    speeds=(_SLEEP, ("gt", {"mode": "GT"}), _TURBO),
    display_key="rddp",
    carbon_filter=False,
)
_MARS_SPEEDS = (_SLEEP, *_manual("1", "2"), _TURBO)
MARS = replace(MARS_LIGHT, speeds=(_SLEEP, _TURBO), gas=True)
MARS_WIFI = replace(MARS, speeds_wifi_62=_MARS_SPEEDS)  # Ms33xx, Ms43xx
MARTE = replace(MARS, speeds=_MARS_SPEEDS, presets={"allergy_sleep": "AS"})  # Ms34xx, Ms44xx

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

# Used if the cloud does not name an Ms firmware (second source only).
_MARS_BY_NUMBER = {
    **dict.fromkeys(("AC2936", "AC2939", "AC2958", "AC2959"), MARS_LIGHT),
    **dict.fromkeys(("AC3836", "AC3854", "AC3858"), MARS_WIFI),
    **dict.fromkeys(
        ("AC3021", "AC3033", "AC3036", "AC3039", "AC3055", "AC3059", "AC4231", "AC4236"),
        MARTE,
    ),
}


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
    match = re.fullmatch(r"Ms(\d{4})", str(firmware or "").strip())
    profile = _mars_profile(int(match[1]), chinese="/0" in modelid) if match else None
    return profile or _MARS_BY_NUMBER.get(number)
