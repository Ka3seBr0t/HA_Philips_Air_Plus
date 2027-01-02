# Philips Air+ for Home Assistant

🇬🇧 English | [🇩🇪 Deutsch](README.de.md)

<img src="https://raw.githubusercontent.com/Ka3seBr0t/HA_Philips_Air_Plus/main/brand/logo.png" alt="Philips Air+ integration icon" width="96" height="96">

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Ka3seBr0t&repository=HA_Philips_Air_Plus&category=integration)

A Home Assistant custom integration for devices in the **Philips Air+ app**:
fans, air purifiers, humidifiers and heaters. It was built for and verified on
the **CX3550/01** ("Series 3000" stand fan). See
[Other models](#other-models) for what works on which device.

It talks to the Philips cloud (an AWS IoT device shadow over MQTT-over-WSS,
behind Philips' client-signed *air-matters/gaoda* auth chain), so it needs an
internet connection. Many of these devices can also be controlled without the
cloud, for example with
[philips-airpurifier-coap](https://github.com/kongo09/philips-airpurifier-coap).
This integration does not support that yet.

> **Not** the upstream Versuni/HomeID integration (e.g.
> `ShorMeneses/philips-airplus-homeassistant`). That one returns "no devices
> found" for the CX3550 because it targets a different Philips backend. If one
> of the two does not find your device, try the other. Remove the first one before:
> both use the folder `philips_airplus`, so they cannot be installed together.

## Disclaimer

*Unofficial, not affiliated with Philips/Versuni. Trademarks are used only to
identify compatible devices. This integration performs
reverse engineering solely for interoperability with your own device (EU
UrhG §§69e, 69g; Directive 2009/24/EC Art. 6 & 8; GeschGehG §3). No app
constants, no decompiled APK, and no personal data are published or
distributed. Each user extracts the signing value from their own, lawfully
acquired copy of the app.* This is **not legal advice**.

## Why you need to provide an APK

The Philips Air+ cloud requires a client-side HMAC signing value
(`mSecret`) that is only contained in the Philips app. We know of no other way to
get it.

This repository **does not contain that value**. During setup you upload a copy of
the app (APK) to your own Home Assistant. The integration reads the value from it
and stores it only there. Neither the APK nor the value is sent anywhere else. The
code for this is short:
[`apk_extract.py`](custom_components/philips_airplus/apk_extract.py).

## Setup

### 1. Install from the Marketplace

The integration is in the Home Assistant Marketplace. You do not need to add a
custom repository:

1. Open **Settings → Marketplace** and search for "Philips Air+", or click the badge
   above.
2. Download it.
3. Restart Home Assistant.

The Marketplace also shows you new versions.

**Home Assistant 2026.10 or older:** the Marketplace is the former HACS and only
built in since 2026.11. On older versions, use HACS the same way.

**By hand:** copy `custom_components/philips_airplus/` into your HA
`config/custom_components/` folder and restart Home Assistant.

### 2. Add the integration

**Settings → Devices & Services → Add integration → "Philips Air+"**, then:

1. **Upload the Philips Air+ APK** (`com.philips.ph.homecare`). There are two ways
   to get it:
   - **From your own Android phone** (most trustworthy):
     `adb shell pm path com.philips.ph.homecare`, then `adb pull <path>`.
   - **As a download** (easier): pick the latest version on
     [APKMirror](https://www.apkmirror.com/apk/versuni-netherlands-b-v/philips-air/).
     Tested with 3.21.0. The integration only searches the file for the signing
     value and never runs it.
   - **iPhone users:** the APK is only a file you upload once. No Android
     device is needed: download it in a browser on any computer, and keep
     using the iOS app with the same Philips account.
2. **Enter your Philips account email.** You'll get a 6-digit code by email.
3. **Enter the code.** The integration signs in, discovers your bound
   devices, and creates the entry.

You do not need a password or any device ids.

## What it gives you (CX3550)

| Entity | Platform | Controls / shows |
|---|---|---|
| Fan | `fan` | on/off, speed 1/2/3 (percentage), presets **sleep** / **natural**, oscillate |
| Key beep | `switch` | key-tone on/off (config) |
| Timer | `switch` | auto-off timer on/off (config) |
| Timer duration | `number` | auto-off timer length, 0–12 h in 1 h steps (config); the button on the fan only offers 1, 2, 3, 4, 8 and 12 h |
| Timer remaining | `sensor` | countdown minutes (read-only) |
| Signal strength | `sensor` | WiFi RSSI dBm (diagnostic, off by default) |
| Uptime | `sensor` | device runtime seconds (diagnostic, off by default) |
| Free memory | `sensor` | free heap bytes (diagnostic, off by default) |

All control writes are verified against a physical CX3550/01: power, speed
1/2/3, sleep/natural presets, oscillate, beep, timer on/off and duration.

## Other models

Other devices bound to the Air+ app are detected by their model id:

| Models | Main entity | Status |
|---|---|---|
| CX3550 | `fan` | verified |
| CX7550 | `fan`: 12 speeds, presets auto / sleep / natural, oscillate; fan level select (1–12), display indicator, temperature colour and standby temperature | verified on CX7550/01 (firmware 0.2.9) |
| CX3120, CX5120 heaters | `fan` with on/off only, key beep, timer, room temperature, child lock (CX3120) | temperature verified on CX3120/01; no heating control yet |
| AC3360 | `fan`: 8 presets and a matching slider | verified on AC3360/11 (firmware 0.2.1) |
| AC2210, AC2220, AC2221, AC3210, AC3220, AC3221, AC3420, AC3421, AC4220, AC4221 | `fan`: 5 speeds, presets auto / sleep / medium / turbo | sensor values and most controls confirmed on an AC3210, other models **not verified yet** |
| AC0850 (newer firmware), AC0950, AC0951 | `fan` with presets only: auto / sleep / turbo, AC095x also medium | **not verified yet** |
| AC3737 | `fan`: 2 speeds, presets auto / sleep / turbo | **not verified yet** |
| AMF765 | `fan`: 10 speeds, presets auto / sleep / turbo | **not verified yet** |
| HU5710, HU5600, HU1509, HU1510, HU4209, HU4210 | `humidifier`: target 30–70 % (40–70 % on some), modes auto / sleep / medium / high | **not verified yet** |
| AC2889, AC3259, AC5659, AC5660 | `fan` + filter log, see "Classic air purifiers" | read-out verified on AC2889/10, controls lightly tested |
| AC2729, AC3829 | `fan`: 4 speeds, modes auto / sleep, plus a `humidifier` (40 to 70 %) | **not verified yet** |
| AC1214 | `fan`: 4 speeds, modes auto / night sensing | **not verified yet** |
| AC4550, AC4558 | `fan`: 4 speeds (sleep / 1 / 2 / turbo), mode auto | **not verified yet** |
| AC2936, AC2939, AC2958, AC2959 | `fan`: modes auto / sleep / gentle / turbo | **not verified yet** |
| AC3021, AC3033, AC3036, AC3039, AC3055, AC3059, AC3836, AC3854, AC3858, AC4231, AC4236 | `fan`: 2 speeds, modes auto / sleep / turbo, some also allergy sleep. Chinese variants and some units with an older firmware have no speeds | **not verified yet** |
| anything else | `fan` with on/off only, key beep and timer, unless the cloud reports a known device type or the model belongs to an older series (AC12xx, AC27xx, AC28xx, AC45xx, AC56xx, firmware name Ms2xxx to Ms4xxx) | please report your model |

The "not verified yet" rows use the codes documented by
[philips-airpurifier-coap](https://github.com/kongo09/philips-airpurifier-coap).
The Philips Air+ app 3.21.0 uses the same values, but it does not name the
AC22xx and AC32xx models. An HU5710 was tried: on/off and reading the
values work, changing the mode did not in v0.5.0. Whether it works or not, please report it:
[How to test a device and send a log](#how-to-test-a-device-and-send-a-log).

Depending on the model you also get a child/pet lock switch, a display
brightness select, and sensors for PM2.5, allergen index, gas index,
temperature, humidity and remaining filter hours. These sensors appear as soon
as the device reports the value.

**Lamp:** the AC2210 to AC4221 models in the table, the AC3360, HU5710, HU5600,
HU1509 and HU1510 get a **lamp** select with the same choices as the Philips
app: off, air quality (humidity on humidifiers) and the scenes warm, dawn, calm
and breath. Devices that do not report a scene have ambient instead. The AC3360
also has fire and fun purification. As in the app, the lamp can only be changed
while the device is on. **Not verified yet.**

**Settings:** standby sensors, standby temperature, display, continue humidifying above
70 %, allergy sleep mode, auto mode priority and automatic QuickDry appear if the device
reports them. Humidifiers that report QuickDry also get a switch and the progress; it
only starts with an empty tank. The AC3420, AC3421 and AC3737 get a **target humidity**
(40 to 70 %). **Not verified yet.**

**Water tank:** the HU models, AC3420, AC3421 and AC3737 get two sensors, **water tank
missing** and **water tank empty**, if the device reports its error code. **Not verified
yet.**

**AC3360:** presets and slider are the same setting. Slider positions
1/10/20/35/50/60/85/100 % select auto, sleep, low, medium, high, eco, turbo and
pet hair boost. Measured on one unit: sleep 3.0 W, low 5.2 W, medium 9.8 W,
high 18.0 W, eco 27.0 W, turbo 51.0 W, pet hair boost 73.9 W.

## Classic air purifiers (AC2889 and similar)

Older AC-series purifiers use the classic Philips purifier keys (`pwr`, `mode`,
`om`, `pm25`, `iaql`, `fltsts*`, ...) instead of D-codes, so they get their own
entity set:

| Entity | Platform | Controls / shows |
|---|---|---|
| Purifier | `fan` | on/off, 5 speed steps (sleep / 1 / 2 / 3 / turbo; other models differ, see above), preset **auto** |
| Auto program | `select` | program used by *auto*: general / allergen / bacteria & virus, on the AC45xx pollution and gas. Not on models with one program |
| Humidifier | `humidifier` | AC2729 and AC3829: on/off and target 40 to 70 % |
| PM2.5 | `sensor` | µg/m³ |
| Allergen index | `sensor` | indoor allergen index 1–12 |
| Pre-filter / HEPA / active carbon | `sensor` | hours left according to the device |
| Child lock, button lights | `switch` | (config) |
| Light brightness, display, timer | `select` | (config) |
| Timer remaining, error code | `sensor` | (diagnostic) |
| *Filter changed* buttons | `button` | personal filter log, see below |
| *… in use* / *… average* | `sensor` | days since the last logged change / average interval |

**Why only one preset:** on the AC2889 sleep and turbo are speeds, not modes. Home Assistant's HomeKit bridge maps an `auto`
preset onto the Air Purifier *Auto / Manual* state, but turns every other
preset into an extra switch tile in Apple Home. Keeping the fan to `auto` +
speed and putting the auto program in a select keeps Apple Home clean.

**Filter log:** the device's own filter counters are often reset without an
actual filter change, just to get rid of the reminder. Press the matching
*filter changed* button when you really swap/clean a filter; the integration
stores the date locally (`.storage`) and shows how long the current filter has
been in use and your average replacement interval.

An example dashboard (gauges in the device's colour bands, history,
filter overview) is in [`examples/purifier_dashboard.yaml`](examples/purifier_dashboard.yaml).

## How to test a device and send a log

You do not need to know any code. If everything works, a short comment with your
model is enough. If something is wrong or missing:

1. Update to 0.4.0 or newer and restart Home Assistant. Older versions put
   personal data into the diagnostics file.
2. **Download the diagnostics:** Settings → Devices & Services → Philips Air+ →
   your device → *Download diagnostics*. This shows the current state of the device.
3. **Turn on debug logging:** Settings → Devices & Services → Philips Air+ → ⋮ →
   *Enable debug logging*.
4. **Change one thing at a time** on the device or in the Philips app: each speed,
   each mode, child lock, display and so on. Wait about 40 seconds after each step
   and write down the time and what you pressed, e.g. `14:02 speed 1`.
5. **Turn debug logging off again** in the same menu. Home Assistant then
   downloads the log.
6. Open the log in a text editor and copy **only the lines containing `D-code`**.
   They show which value changed, with ids and names masked. Other lines can
   contain device ids or data of other integrations.
7. [Open an issue](https://github.com/Ka3seBr0t/HA_Philips_Air_Plus/issues/new/choose)
   or answer in an existing one with your model, your list from step 4, the
   `D-code` lines and the diagnostics file. Issues are public, so look through
   everything first.

If the Philips app and Home Assistant keep disconnecting each other during
step 4, use the buttons on the device instead.

## Troubleshooting

- **"Could not find the signing value in that file"**: make sure you
  uploaded the Philips Air+ / Philips HomeCare APK itself, not a
  language/density-only split. The base APK (or a `.apkm`/`.xapk` bundle
  containing it) is what's needed.
- **"Could not sign in to the Philips cloud"**: check the internet connection of
  Home Assistant first and try again. If it still fails, use an APK from a
  different source.
- **The device keeps going unavailable for a moment:** close the Philips phone app.
  The app and Home Assistant can disconnect each other. Home Assistant reconnects
  by itself.
- **Home Assistant asks you to sign in again:** Philips refused the sign-in.
  Enter your email and the new code. If the cloud just cannot
  be reached, Home Assistant tries again by itself (0.5.0 and newer).

## Repository layout

```
custom_components/philips_airplus/   the integration (what the Marketplace installs)
examples/                            example dashboard
notes/                               development notes (no secrets or personal data)
scripts/                             development helpers, not needed for normal use
tests/                               automated tests
```

The decompiled app, reverse engineering tools and network captures used during
development are not part of this repository.

## License

MIT, see [LICENSE](LICENSE).
