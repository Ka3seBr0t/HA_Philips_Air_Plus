"""Per-model profiles (no Home Assistant import, so they are unit-testable alone).

Two shadow dialects exist on the Air+ cloud:

* **D-codes** (``D03102``, ``D0310C``, ...): CX fans/heaters, newer AC purifiers
  and HU humidifiers. The codes are shared, but which values are valid differs
  per model, hence the profiles below.
* **classic keys** (``pwr``, ``mode``, ``om``, ...): older AC purifiers, handled
  in ``purifier.py``. The model number does not tell the dialect (AC3259 is
  classic, AC3210 and AC3360 use D-codes), so the classic models are listed
  explicitly. Unlisted models keep the CX3550 behaviour.

Sources: CX3550/01, AC3360/11 and AC2889/10 were verified on physical devices
through this integration. The AC22xx/AC32xx/AC42xx and HU values, and the other
classic models, come from the kongo09/philips-airpurifier-coap device tables
(same codes over the local API) and are not verified over the cloud.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Classic-key purifiers that share the AC2889's mode and speed values.
CLASSIC_PURIFIER_MODELS = ("AC2889", "AC3259", "AC5659", "AC5660")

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
    oscillation: bool = False
    timer: bool = True
    lock_key: str | None = None  # translation key of the D03103 lock switch
    display_options: dict[str, int] = field(default_factory=dict)  # D03105
    humidifier: bool = False

    def preset_for_mode(self, mode: int | None) -> str | None:
        return next((name for name, code in self.presets.items() if code == mode), None)

    def mode_for_percentage(self, percentage: int) -> int:
        """Nearest D0310C mode for a slider position > 0; ties pick the higher one."""
        return min(
            self.mode_percentages.items(),
            key=lambda item: (abs(item[1] - percentage), -item[1]),
        )[0]


CX3550 = ModelProfile(
    translation_key="cx3550",
    presets={"sleep": 17, "natural": 130},
    oscillation=True,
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
    display_options=DISPLAY_OPTIONS,
)

AC3210 = ModelProfile(
    translation_key="ac3210",
    presets={"auto": 0, "sleep": 17, "medium": 19, "turbo": 18},
    mode_percentages={1: 20, 2: 40, 3: 60, 4: 80, 5: 100},
    speed_count=5,
    lock_key="child_lock",
    display_options={**DISPLAY_OPTIONS, "auto": 101},
)

_HU_MODES = {"auto": 0, "sleep": 17, "medium": 19, "high": 65}

HU5710 = ModelProfile(
    translation_key="humidifier",
    presets=_HU_MODES,
    lock_key="child_lock",
    display_options=DISPLAY_OPTIONS,
    humidifier=True,
)

HU_BASIC = ModelProfile(  # as HU5710, but without a child lock
    translation_key="humidifier",
    presets=_HU_MODES,
    display_options=DISPLAY_OPTIONS,
    humidifier=True,
)

# Model number without the region suffix ("/11") -> profile.
_PROFILES = {
    "AC3360": AC3360,
    **dict.fromkeys(
        ("AC2210", "AC2220", "AC2221", "AC3210", "AC3220", "AC3221", "AC4220", "AC4221"),
        AC3210,
    ),
    "HU5710": HU5710,
    **dict.fromkeys(("HU1509", "HU1510", "HU4209", "HU4210"), HU_BASIC),
}
_PROFILES_BY_TYPE = {"LavenderLite": AC3360}


def _model_number(device_info: dict | None) -> str:
    return str((device_info or {}).get("modelid") or "").split("/")[0].strip().upper()


def is_classic_purifier(device_info: dict | None) -> bool:
    """Whether the device's shadow uses the classic purifier keys."""
    return _model_number(device_info) in CLASSIC_PURIFIER_MODELS


def get_profile(device_info: dict | None) -> ModelProfile:
    """Profile of a D-code device; unknown models keep the CX3550 behaviour."""
    profile = _PROFILES.get(_model_number(device_info))
    if profile is None:
        profile = _PROFILES_BY_TYPE.get((device_info or {}).get("type"), CX3550)
    return profile
