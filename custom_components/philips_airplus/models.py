"""Per-model profiles (no Home Assistant import, so they are unit-testable alone).

Two shadow dialects exist on the Air+ cloud:

* **D-codes** (``D03102``, ``D0310C``, ...): CX fans/heaters, newer AC purifiers
  and HU humidifiers. The codes are shared, but which values are valid differs
  per model, hence the profiles below.
* **classic keys** (``pwr``, ``mode``, ``om``, ...): older AC purifiers, handled
  in ``purifier.py`` with the profiles of ``classic_models.py``. The model number
  does not tell the dialect (AC3259 is classic, AC3210 and AC3360 use D-codes), so
  they are chosen by model number prefix or firmware name, as in the app.

A device is matched by model number, then by the type the cloud reports. Anything
else gets BASIC (on/off only): codes such as D0310C mean something different on a
heater, so CX3550 values must not be sent to an unknown device.

Sources: CX3550/01, CX7550/01, AC3360/11 and AC2889/10 were verified on physical devices
through this integration. The other D-code values are the same in the Philips Air+
app 3.21.0 and in kongo09/philips-airpurifier-coap (same codes over the local API).
The app picks the values by type and does not contain the numbers AC095x, AC22xx and AC32xx,
so for those only the second source applies. Of these, only the AC3210 is confirmed on a
device over the cloud.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .classic_models import ClassicProfile, find_classic_profile

DISPLAY_OPTIONS = {"off": 0, "low": 115, "bright": 123}


@dataclass(frozen=True)
class ModelProfile:
    """What a D-code model supports, and the values it uses."""

    translation_key: str
    presets: dict[str, int]  # preset / humidifier mode -> D0310C
    # D0310C -> percentage for models whose speeds are plain D0310C modes.
    # None = CX3550 style: level 1..3 written to both D0310D and D0310C.
    mode_percentages: dict[int, int] | None = None
    speed_count: int = 3
    # Send the power code together with speed and preset. The app never does that, but
    # it is verified on the CX3550 and AC3360. Others are switched on separately.
    power_with_mode: bool = False
    oscillation: int = 0  # D0320F value that turns it on (degrees), 0 = not supported
    timer: bool = True
    timer_half_hour: bool = False  # D03110 = 1 means 30 minutes
    water_tank: bool = False  # D03240 tells whether the water tank is missing or empty
    # The AC342x report a missing tank as exactly 0x8000, the others as bits 0xC400.
    tank_missing_exact: bool = False
    lock_key: str | None = None  # translation key of the D03103 lock switch
    lock_if_reported: str | None = None  # the lock only exists if this code is reported
    display_options: dict[str, int] = field(default_factory=dict)  # D03105
    # Write D03104 along with D03105, as the app does. Not for the CX7550, where
    # D03104 is a separate switch, and the AC3360 is verified without it.
    display_light: bool = False
    lamp_modes: dict[str, int] = field(default_factory=dict)  # D03135, empty = no lamp
    # D0310C/D0310D value of each manual speed, for the "fan level" select. Empty = no select.
    fan_levels: tuple[int, ...] = ()
    indicator_options: dict[str, int] = field(default_factory=dict)  # D0312A
    # (translation key, D-code, value for on, value for off) of extra CONFIG switches.
    setting_switches: tuple[tuple[str, str, int, int], ...] = ()
    humidifier: bool = False
    # Target humidity (minimum, step). The maximum is always 70 %.
    humidity: tuple[int, int] = (30, 5)
    # Same, for devices that do not report the quick-dry codes. None = no difference.
    humidity_without_quick_dry: tuple[int, int] | None = None
    target_humidity: bool = False  # purifier with a humidifier: 40 to 70 % in steps of 10
    # D0310A value the target humidity needs; the app locks it otherwise. None = always.
    target_humidity_function: int | None = None

    def preset_for_mode(self, mode: int | None) -> str | None:
        """Name of an unsigned D0310C value; the table may hold signed bytes."""
        return next((name for name, code in self.presets.items() if code & 0xFF == mode), None)

    def tank_missing(self, error: int) -> bool:
        """Whether the D03240 value says that the water tank is not installed."""
        if self.tank_missing_exact:
            return error & 0xFFFF == 0x8000  # also reported as a signed number
        return error & 0xC400 == 0xC400

    def tank_empty(self, error: int) -> bool:
        """Whether the D03240 value says that the installed water tank is empty.

        0xC100 asks for a refill, 0xC800 means the device switched off because of it.
        """
        if self.tank_missing(error):
            return False
        return any(error & bits == bits for bits in (0xC100, 0xC800))

    def quick_dry_ready(self, error: int) -> bool:
        """Whether the app lets QuickDry start: tank installed and asking for a refill."""
        return not self.tank_missing(error) and error & 0xC100 == 0xC100

    def level_for_code(self, code: int | None) -> int | None:
        """Manual speed (1-based) of a D0310C/D0310D value, None if it is no speed."""
        try:
            return self.fan_levels.index(code) + 1
        except ValueError:
            return None

    def mode_for_percentage(self, percentage: int) -> int:
        """Nearest D0310C mode for a slider position > 0; ties pick the higher one."""
        return min(
            self.mode_percentages.items(),
            key=lambda item: (abs(item[1] - percentage), -item[1]),
        )[0]


# D03137 values. The app offers them instead of a plain "ambient" (D03135 = 2) on every
# device with a lamp that reports the code.
LAMP_SCENES = {"warm": 1, "dawn": 2, "calm": 3, "breath": 4}
_PURIFIER_LAMP = {"off": 0, "air_quality": 1, "ambient": 2}

# Settings of the app (translation key, D-code, on, off) that it shows on every model,
# but only if the device reports the code.
REPORTED_SETTINGS = (
    ("standby_sensors", "D03134", 1, 0),
    ("standby_temperature", "D03133", 1, 0),
    ("display", "D03112", 0, 1),  # inverted
    ("continue_humidification", "D0313C", 1, 0),
    ("allergy_sleep", "D03115", 1, 0),
    ("auto_quick_dry", "D03138", 1, 0),
)

BASIC = ModelProfile(translation_key="basic", presets={}, speed_count=0)

# Heaters use BASIC: heating and target temperature are not supported yet.
CX3120 = replace(BASIC, lock_key="child_lock", timer_half_hour=True)

CX3550 = ModelProfile(
    translation_key="cx3550",
    presets={"sleep": 17, "natural": 130},
    oscillation=90,
    power_with_mode=True,
)

_CX7550_SPEEDS = (*range(1, 11), 81, 82)  # D0310C values of speeds 1 to 12

CX7550 = ModelProfile(
    translation_key="cx7550",
    presets={"auto": 0, "sleep": 17, "natural": -126},
    mode_percentages={code: round(i * 100 / 12) for i, code in enumerate(_CX7550_SPEEDS, 1)},
    speed_count=12,
    oscillation=80,
    display_options=DISPLAY_OPTIONS,
    fan_levels=_CX7550_SPEEDS,
    # Verified on a CX7550/01 (fw 0.2.9) by switching each setting in the app:
    indicator_options={"fan_speed": 7, "temperature": 5},
    setting_switches=(
        ("temperature_color", "D03104", 100, 0),
        ("standby_temperature", "D03133", 1, 0),
    ),
)

AC3360 = ModelProfile(
    translation_key="ac3360",
    presets={
        "auto": 0,
        "sleep": 17,
        "low": 1,
        "medium": 2,
        "high": 3,
        "eco": 16,
        "turbo": 18,
        "pet_hair_boost": 49,
    },
    mode_percentages={0: 1, 17: 10, 1: 20, 2: 35, 3: 50, 16: 60, 18: 85, 49: 100},
    # HA derives the slider step as 100 / speed_count; the positions are irregular.
    speed_count=100,
    timer=False,
    lock_key="pet_lock",
    power_with_mode=True,
    display_options=DISPLAY_OPTIONS,
    lamp_modes={**_PURIFIER_LAMP, "fire": 3, "fun_purification": 4},
)

AC3210 = ModelProfile(
    translation_key="ac3210",
    presets={"auto": 0, "sleep": 17, "medium": 19, "turbo": 18},
    mode_percentages={1: 20, 2: 40, 3: 60, 4: 80, 5: 100},
    speed_count=5,
    lock_key="child_lock",
    display_options={**DISPLAY_OPTIONS, "auto": 101},
    display_light=True,
    lamp_modes=_PURIFIER_LAMP,
)

# AC3210 with a humidifier.
AC3420 = replace(AC3210, water_tank=True, tank_missing_exact=True, target_humidity=True)

# Small models: modes only, no numbered speeds and no lamp.
AC0950 = replace(AC3210, mode_percentages=None, speed_count=0, lamp_modes={})

# The AC0850 exists with two firmwares. Only the newer one uses D-codes; the older
# one ("D03-12" keys) is not supported.
AC0850 = ModelProfile(
    translation_key="purifier_basic",
    presets={"auto": 0, "sleep": 17, "turbo": 18},
    speed_count=0,
    timer=False,
)

# Purifier with humidifier.
AC3737 = replace(
    AC0850,
    mode_percentages={1: 50, 2: 100},
    speed_count=2,
    lock_key="child_lock",
    display_options={"off": 0, "low": 50, "bright": 100},
    water_tank=True,
    target_humidity=True,
    target_humidity_function=4,  # 4 = humidifying
)

# Purifier and fan. The other AMF models can heat, so they stay on BASIC.
AMF765 = replace(
    AC0850,
    mode_percentages={level: level * 10 for level in range(1, 11)},
    speed_count=10,
    timer=True,
    timer_half_hour=True,
    lock_key="child_lock",
)

_HU_MODES = {"auto": 0, "sleep": 17, "medium": 19, "high": 65}

HU5710 = ModelProfile(
    translation_key="humidifier",
    presets=_HU_MODES,
    lock_key="child_lock",
    display_options=DISPLAY_OPTIONS,
    display_light=True,
    lamp_modes={"off": 0, "humidity": 1, "ambient": 2},
    humidifier=True,
    water_tank=True,
)

# As HU5710, but the app decides by the quick-dry codes which humidity steps it offers
# and whether there is a child lock.
HU1509 = replace(HU5710, lock_if_reported="D03138", humidity_without_quick_dry=(40, 10))
# The app has no lamp control for the HU4209.
HU4209 = replace(HU5710, lock_key=None, humidity=(30, 10), lamp_modes={})

# Model number without the region suffix ("/11") -> profile.
_PROFILES = {
    "CX3550": CX3550,
    "CX7550": CX7550,
    "CX3120": CX3120,
    "CX5120": BASIC,
    "AC3360": AC3360,
    **dict.fromkeys(
        (
            "AC2210", "AC2220", "AC2221", "AC3210", "AC3220", "AC3221",
            "AC4220", "AC4221",
        ),
        AC3210,
    ),
    **dict.fromkeys(("AC3420", "AC3421"), AC3420),
    "AC0850": AC0850,
    **dict.fromkeys(("AC0950", "AC0951"), AC0950),
    "AC3737": AC3737,
    "AMF765": AMF765,
    "HU5710": HU5710,
    **dict.fromkeys(("HU1509", "HU1510", "HU5600"), HU1509),
    **dict.fromkeys(("HU4209", "HU4210"), HU4209),
}
# The type names the app uses to choose the controls.
_PROFILES_BY_TYPE = {
    "Trident": CX3550,
    "Babel": CX7550,
    "Prometheus": CX3120,
    "LavenderLite": AC3360,
    "Unicorn": AC3210,
    "Cobra": AC3210,
    "Carnation": AC3737,
    "Pluto": AC0850,
    "Stargazer": HU1509,
    "Marigold": HU4209,
}


def _model_id(device_info: dict | None) -> str:
    return str((device_info or {}).get("modelid") or "").strip().upper()


def _model_number(device_info: dict | None) -> str:
    return _model_id(device_info).split("/")[0].strip()


# The app checks these types before the classic model numbers, all others after them.
_TYPES_BEFORE_CLASSIC = ("Cobra", "Unicorn", "LavenderLite")


def get_classic_profile(device_info: dict | None) -> ClassicProfile | None:
    """Profile of a purifier whose shadow uses the classic keys, None for other devices."""
    info = device_info or {}
    if _model_number(info) in _PROFILES or info.get("type") in _TYPES_BEFORE_CLASSIC:
        return None
    return find_classic_profile(_model_id(info), info.get("swversion"))


def is_classic_purifier(device_info: dict | None) -> bool:
    """Whether the device's shadow uses the classic purifier keys."""
    return get_classic_profile(device_info) is not None


def get_profile(device_info: dict | None) -> ModelProfile:
    """Profile of a D-code device; unknown models only get on/off."""
    profile = _PROFILES.get(_model_number(device_info))
    if profile is None:
        profile = _PROFILES_BY_TYPE.get((device_info or {}).get("type"), BASIC)
    return profile
