"""Constants for the Philips Air+ integration."""
from __future__ import annotations

from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfTime,
)

try:
    from homeassistant.const import UnitOfDensity
except ImportError:  # older Home Assistant versions
    from homeassistant.const import (
        CONCENTRATION_MICROGRAMS_PER_CUBIC_METER as MICROGRAMS_PER_CUBIC_METER,
    )
else:
    MICROGRAMS_PER_CUBIC_METER = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER

DOMAIN = "philips_airplus"

# Config entry data keys
CONF_USER_ID = "user_id"  # the OneID/gaoda user id (hex), PHILIPS:<user_id> is the signing username
CONF_MSECRET = "msecret"  # gaoda HMAC signing secret, extracted from the user's own APK
CONF_EMAIL = "email"  # Philips account email (display only; user_id is what's used at runtime)
CONF_DEVICES = "devices"  # optional explicit device ids; auto-discovered if absent

# Defaults / limits
JWT_REFRESH_MARGIN = 24 * 3600  # refresh the 7-day JWT when <1 day remains

# ---- D-code property map (verified against a physical CX3550/01, 2026-06-27) ----
# Shadow reported/desired codes. See notes/properties.md §3e.
D_POWER = "D03102"        # power flag  0=off / 1=on
D_SPEED = "D0310D"        # fan level   0..3  (manual speed)
D_MODE = "D0310C"         # mode preset 1/2/3=stufe, 17=sleep, 130=natural (echoes -126)
D_OSCILLATE = "D0320F"    # oscillation 23040=on / 0=off
D_BEEP = "D03130"         # key-beep    0=off / 100=on
D_TIMER_ACT = "D03110"    # timer: 0=off, else hours+1 (2=1h .. 13=12h)
D_TIMER_MIN = "D03211"    # timer remaining minutes (READ-ONLY countdown)
D_LOCK = "D03103"         # child / pet lock: 0=off / 1=on
D_DISPLAY = "D03105"      # display brightness (AC/HU): 0=off, 115=low, 123=bright, 101=auto
D_HUMIDITY_TARGET = "D03128"  # target humidity in % (humidifiers)

# Sensors that only some models report; the entities appear once the code does.
D_TEMPERATURE = "D03224"  # room temperature in tenths of a degree C (e.g. CX3120, AC3360)
D_HUMIDITY = "D03125"     # relative humidity in %
D_PM25 = "D03221"         # PM2.5 in µg/m³
D_ALLERGEN = "D03120"     # indoor allergen index
D_GAS = "D03122"          # gas level, unitless (the app shows L1..L4)
D_PREFILTER = "D0520D"    # hours until pre-filter cleaning; total in D05207
D_PREFILTER_TOTAL = "D05207"
D_HEPA = "D0540E"         # hours left on the NanoProtect HEPA filter; total in D05408
D_HEPA_TOTAL = "D05408"
D_WICK = "D05213"         # hours left on the humidifier wick; total in D05212
D_WICK_TOTAL = "D05212"

# Device meta codes (reported only)
D_NAME = "D01S03"
D_TYPE = "D01S04"
D_MODEL = "D01S05"
D_SERIAL = "D01S0D"
D_SWVERSION = "D01S12"
D_RSSI = "rssi"
D_RUNTIME = "Runtime"
D_FREE_MEMORY = "free_memory"
D_CONNECT_TYPE = "ConnectType"

# Oscillation: the device REPORTS 23040 (=0x5A00 = 90<<8) when swinging and 0
# when still, but to TURN IT ON you must WRITE the angle in degrees (90). Writing
# 23040 is rejected (reported snaps back to 0). 0 writes to off. Read = != 0.
OSC_ON_WRITE = 90
OSC_OFF = 0
OSC_ON_REPORTED = 23040  # read-back value when oscillating (90 deg)
BEEP_ON = 100
BEEP_OFF = 0
TIMER_ON = 2   # writing D03110=2 = a 1h timer (the device's "just activate" default)
TIMER_OFF = 0
# Timer DURATION is encoded directly in D03110: code = hours + 1 (2=1h .. 13=12h),
# 0 = off. Verified by shadow write + read-back 2026-07-04 (D03110=13 -> D03211=720
# min; D03211 = 60*(D03110-1)). The remaining-minutes countdown D03211 is read-only;
# the duration is set only through D03110.
TIMER_HOURS_MIN = 0    # 0 h = off
TIMER_HOURS_MAX = 12   # firmware accepts more (24 -> 23h), but the app caps at 12h
TIMER_CODE_OFFSET = 1  # D03110 = hours + TIMER_CODE_OFFSET  (for hours >= 1)

# Mode presets (D0310C) and speeds are model-specific, see models.py.

# MQTT shadow topics
TOPIC_GET = "$aws/things/{thing}/shadow/get"
TOPIC_GET_ACCEPTED = "$aws/things/{thing}/shadow/get/accepted"
TOPIC_GET_REJECTED = "$aws/things/{thing}/shadow/get/rejected"
TOPIC_UPDATE = "$aws/things/{thing}/shadow/update"
TOPIC_UPDATE_ACCEPTED = "$aws/things/{thing}/shadow/update/accepted"
TOPIC_UPDATE_REJECTED = "$aws/things/{thing}/shadow/update/rejected"
TOPIC_UPDATE_DOCUMENTS = "$aws/things/{thing}/shadow/update/documents"

# Manufacturer / model
MANUFACTURER = "Philips"
MODEL_CX3550 = "CX3550/01"

# Reconnect backoff (seconds)
RECONNECT_MIN = 2
RECONNECT_MAX = 300
CONNACK_TIMEOUT = 15  # seconds to wait for the broker to accept a connection

# Reconcile poll: republish shadow/get on this cadence so device-side changes
# (physical buttons on the unit, or a push missed while reconnecting) surface in HA.
# The device writes physical changes to its shadow reported state (the Philips app
# sees them) but doesn't reliably push /update/documents to us; a periodic get pulls
# the current reported state. ponytail: 30s reconcile knob — raise if laggy, lower to
# spare the cloud. Publishing get on the live socket is cheap (no re-auth, no new URL).
REFRESH_INTERVAL = 30

# Sensor native units
UNIT_TIMER_MIN = UnitOfTime.MINUTES
UNIT_TIMER_HOURS = UnitOfTime.HOURS
UNIT_SIGNAL = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
UNIT_DURATION = UnitOfTime.SECONDS

__all__ = [
    "DOMAIN", "CONF_USER_ID", "CONF_MSECRET", "CONF_EMAIL", "CONF_DEVICES", "JWT_REFRESH_MARGIN",
    "D_POWER", "D_SPEED", "D_MODE", "D_OSCILLATE", "D_BEEP",
    "D_TIMER_ACT", "D_TIMER_MIN", "D_LOCK", "D_DISPLAY", "D_HUMIDITY_TARGET",
    "D_TEMPERATURE", "D_HUMIDITY", "D_PM25", "D_ALLERGEN", "D_GAS",
    "D_PREFILTER", "D_PREFILTER_TOTAL", "D_HEPA", "D_HEPA_TOTAL", "D_WICK", "D_WICK_TOTAL",
    "D_NAME", "D_TYPE", "D_MODEL", "D_SERIAL", "D_SWVERSION",
    "D_RSSI", "D_RUNTIME", "D_FREE_MEMORY", "D_CONNECT_TYPE",
    "OSC_ON_WRITE", "OSC_OFF", "OSC_ON_REPORTED", "BEEP_ON", "BEEP_OFF", "TIMER_ON", "TIMER_OFF",
    "TIMER_HOURS_MIN", "TIMER_HOURS_MAX", "TIMER_CODE_OFFSET", "UNIT_TIMER_HOURS",
    "TOPIC_GET", "TOPIC_GET_ACCEPTED", "TOPIC_GET_REJECTED",
    "TOPIC_UPDATE", "TOPIC_UPDATE_ACCEPTED", "TOPIC_UPDATE_REJECTED",
    "TOPIC_UPDATE_DOCUMENTS",
    "MANUFACTURER", "MODEL_CX3550",
    "RECONNECT_MIN", "RECONNECT_MAX", "CONNACK_TIMEOUT", "REFRESH_INTERVAL",
    "UNIT_TIMER_MIN", "UNIT_SIGNAL", "UNIT_DURATION",
]
