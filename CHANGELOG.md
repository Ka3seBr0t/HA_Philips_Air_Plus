# Changelog

All notable changes to this integration are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Lamp** select for the AC3210 family, AC3360, HU5710, HU5600, HU1509 and HU1510, with
  the modes and scenes of the Philips app (D03135, D03137). It appears if the device
  reports the lamp. Not yet tested on a device. (#1)
- **Water tank missing** and **water tank empty** sensors for the humidifiers, AC3420,
  AC3421 and AC3737 (D03240). Not yet tested on a device. (#8)
- Speeds and presets for the AC0850 (newer firmware), AC0950, AC0951, AC3737 and AMF765.
  Not yet tested on a device.
- Settings of the Philips app that were missing, each only if the device reports it:
  sensors in standby, temperature in standby, display, continue humidifying above 70 %,
  allergy sleep mode and auto mode priority. Not yet tested on a device.
- Humidifiers: **QuickDry** and **automatic QuickDry** switches and the progress in %, if
  the device reports them. QuickDry needs an empty tank, as in the app. Not yet tested.
- AC3420, AC3421 and AC3737: **target humidity** (40 to 70 %). Not yet tested on a device.
- Older purifiers with their own modes and speeds: AC1214, AC2729, AC2936, AC2939, AC2958,
  AC2959, AC3021, AC3033, AC3036, AC3039, AC3055, AC3059, AC3829, AC3836, AC3854, AC3858,
  AC4231, AC4236, AC4550 and AC4558. The AC2729 and AC3829 also get a humidifier, humidity,
  temperature and the water tank sensors. Not yet tested on a device.
- AC5659 and AC5660: gas as display value and the gas index, if the device reports it.
- Classic purifiers: remaining HEPA and active carbon filter life in %, if the device
  reports the full lifetime.
- Icons for all controls, for purifiers and for their modes.
- HU5600, HU1509 and HU1510: child lock, if the device reports the quick-dry setting.

### Changed
- The older purifiers listed above had only on/off before. Their former key beep and timer
  entities stay behind as unavailable and can be deleted.
- AC0850 and AC3737 no longer have timer entities, because these models have no timer in
  the Philips app. Entities that stay behind can be deleted.

### Fixed
- A filter value of 65535 means "not available" and is no longer shown as hours or %.
- CX3120: a 30-minute timer set in the Philips app is shown as 0.5 h instead of 0 h.

## [0.5.1] - 2027-01-01

### Added
- Remaining HEPA filter and humidifier wick life in %, as in the Philips app, if the
  device reports the full lifetime. (#1)
- CX7550: **fan level** select with one option per speed (1–12), which is easier
  to use in dashboards and automations than the 12-step slider. It shows the
  speed the device runs at (D0310D), also during a preset.
- CX7550: **display indicator** select (D0312A: fan speed in manual mode /
  always temperature), **show temperature colour** (D03104) and **show
  temperature in standby** (D03133) switches.
- Profiles can declare a fan level select (`fan_levels`), display indicator
  options and on/off setting switches, so other models need no new entity code.

### Fixed
- Humidifiers: an HU5710 ignored mode changes. The mode is now sent on its own,
  as the Philips app does. If the device is off, it is switched on first. Not yet
  confirmed on a device. (#8)
- CX7550 and the AC3210 family: speeds and presets are sent the same way.
  Verified on a CX7550/01. The commands for the CX3550 and AC3360 stay as they were
  verified.
- Display brightness on the AC3210 family and the humidifiers: D03104 is written
  too, as the Philips app does. Not yet tested on a device.
- CX3550: 1 to 16 % switched the fan off. It now runs at the lowest speed.
- CX3550: after switching on, the speed was often shown as 0 % although the fan was
  running. In a preset without a known speed, no percentage is shown.
- If Philips refuses the sign-in while Home Assistant is running, it now asks for a
  new sign-in. A token that became invalid early is replaced automatically.
- After a restart, a device showed as off until it had sent its state. It now shows
  as unknown, so automations do not react to it.
- A command that could not be sent now shows an error.
- Setup: a network problem while sending or checking the code no longer ends the
  dialog with an unknown error.
- An APK with several possible signing values no longer writes them to the debug log.
- Classic purifiers: child lock, light brightness and timer are sent in the right
  type if the device has not reported them yet.

### Changed
- README: installation through the Home Assistant Marketplace (formerly HACS),
  and corrected the claim that the CX3550 has no local API.
- CX7550: all controls are verified on a CX7550/01 (firmware 0.2.9).
  (#13, thanks @Jbde98)
- AC3210: the sensor values and most controls are confirmed on a device. (#1, thanks @Yann-J)

## [0.5.0] - 2026-12-31

### Added
- **CX7550** support: 12 speeds, presets auto / sleep / natural, oscillation and
  display brightness. Not yet verified on a device.
- Child lock for the CX3120. Not yet verified on a device.
- HU5600, AC3420 and AC3421 are recognised. Models that are not listed are
  matched by the device type the cloud reports, as the Philips app does.
- Guide "How to test a device and send a log" in the README, and issue forms
  for device reports and bugs.

### Changed
- **Heaters (CX3120, CX5120) and unknown models only get on/off, key beep and
  timer.** The room temperature stays. Before, they got the CX3550 speeds and presets, whose values the
  Philips app does not use for heaters.
- Humidifiers offer the same target humidity steps as the app: 10 % steps on
  the HU4209 and HU4210, and 40 to 70 % in 10 % steps on the HU1509, HU1510 and
  HU5600 unless the device has quick dry.
- READMEs describe all supported device types, not only the CX3550 fan.
- Clearer texts in the setup dialog. A failed sign-in no longer blames the APK
  region, it is often just the internet connection.
- Comments and docs reworded and checked against the code.

### Fixed
- Starting Home Assistant without internet no longer asks for a new sign-in. The
  integration now tries again by itself and only asks if Philips refuses the
  sign-in.
- The device name of classic purifiers is now masked in the debug log and in
  diagnostics.
- The disconnect log message showed paho's flags instead of the reason.
- README: signing in again is only requested when the integration starts, not
  while it is running. `rc 128` does not prove that the phone app disconnected HA.

## [0.4.0] - 2026-12-31

### Added
- **Humidifiers** (HU5710, HU1509, HU1510, HU4209, HU4210): `humidifier` entity
  with target humidity (30–70 %) and modes auto / sleep / medium / high, plus
  humidity sensor and, on the HU5710, a child lock. Replaces the CX3550-style
  `fan` entity these devices got before. Codes taken from
  philips-airpurifier-coap, not yet verified over the cloud. (#8)
- **AC3210 family** (AC2210, AC2220, AC2221, AC3210, AC3220, AC3221, AC4220,
  AC4221): 5 speeds, presets auto / sleep / medium / turbo, child lock, display
  brightness. Same source, not yet verified over the cloud. (#1)
- **AC3360** support, verified on an AC3360/11: 8 presets with a matching
  slider, pet lock, display brightness. (#2, thanks @Yooork)
- **Classic AC purifiers** (verified on an AC2889/10; AC3259, AC5659 and AC5660
  use the same values): fan with 5 speed steps and an `auto` preset, auto
  program, PM2.5, allergen index, filter hours, child lock, button lights, light
  brightness, display, timer, error code, and a personal filter-change log.
  Example dashboard in `examples/purifier_dashboard.yaml`. (#7, thanks @vsvito420)
- Room temperature sensor, e.g. for the CX3120 heater (verified on a
  CX3120/01). (#6, thanks @jochems)
- Sensors for humidity, PM2.5, allergen index, gas index and remaining filter
  hours on every D-code device that reports them.
- Debug log of every D-code change, with identifying values masked, to make
  mapping other models easy. (#5, thanks @Jbde98)
- Tests that set the integration up in Home Assistant, run in CI.

### Changed
- Entities that do not apply to a purifier or humidifier (oscillation, or the
  CX3550 `fan`, beep and timer entities on some models) are no longer created.
  Leftovers show as "no longer provided" and can be deleted in the UI.

### Fixed
- The 30 s reconcile poll never ran: the coordinator implemented
  `async_update_data` instead of `_async_update_data`, so HA logged
  `NotImplementedError: Update method not implemented` every 30 s and
  device-side changes (buttons, remote) did not reach HA. (#4, #5, thanks @Jbde98)
- Reconnecting gave up for good after a failed reconnect attempt, leaving the
  device unavailable until a reload or command. It now keeps retrying with
  backoff (2 s up to 5 min), and a missing broker reply times out after 15 s
  instead of blocking forever.
- Blocking call inside the event loop on connect (paho's `tls_set()`); the MQTT
  client now uses HA's shared SSL client context. (#5)
- Deprecation warning for the µg/m³ unit constant, which Home Assistant removes
  in 2027.8. Older Home Assistant versions keep working.
- Diagnostics leaked personal data: account email, entry unique_id, public IP at
  pairing time, device and product ids, device name. All are now redacted. (#5)

## [0.3.2] - 2026-07-06

### Fixed
- Physical / device-side state changes (speed, mode, power set on the unit
  itself) now sync to Home Assistant within ~30 s. The integration is a pure
  push model over the AWS IoT device shadow, and the Philips cloud doesn't
  reliably deliver `shadow/update/documents` pushes for physical changes; a
  periodic `shadow/get` reconcile poll was added to pull the current reported
  state. Push remains the primary path; the poll is a safety net.

## [0.3.1] - 2026-07-04

### Added
- HACS Action + hassfest CI validation (`.github/workflows/validate.yaml`),
  required for eventual `hacs/default` submission.

### Fixed
- `manifest.json` keys weren't alphabetically sorted (hassfest requirement:
  `domain`/`name` first, then alphabetical).
- Config flow description embedded raw URLs, which hassfest's translation
  linter rejects. Points to the README instead.

## [0.3.0] - 2026-07-04

### Added
- **12-hour auto-off timer** via a new `number` entity ("Timer duration",
  0–12 h). The duration is encoded directly in `D03110` as `hours + 1`
  (2 = 1 h … 13 = 12 h; 0 = off), verified by live shadow write + read-back
  (`D03110=13` → 720 min remaining; remaining = 60·(D03110−1)). Previously the
  only timer control was the on/off switch, which always wrote the 1 h default.
  The switch now reflects any running duration (on = `D03110 ≠ 0`) and the
  `number` entity sets the length; the read-only remaining-minutes sensor is
  unchanged.
- `brand/` folder: `icon.png`/`icon@2x.png`/`logo.png`/`logo@2x.png`
  (256²/512², transparent background) plus the original `source.png`. Shown
  at repo root for the README logo, and duplicated into
  `custom_components/philips_airplus/brand/` so the icon shows up directly
  in the Home Assistant UI (local brand images, supported since HA 2026.3.0,
  no `home-assistant/brands` submission needed).
- German README (`README.de.md`) alongside the English one, with a
  language-switcher link at the top of each.
- "Open in HACS" badge in the README for one-click repository setup.

### Changed
- Fan `preset_mode` display is now localized via `translation_key`. It shows
  "Sleep"/"Natural breeze" (EN) or "Schlafen"/"Natürliche Brise" (DE) in the
  UI while the underlying `preset_mode` values used in automations/scripts
  stay the stable `sleep`/`natural` strings.
- APK download link points directly to the current APKMirror version page
  (verified live) instead of only the generic overview page, with a documented
  fallback once that specific version page eventually 404s.

### Fixed
- **Intermittent connection failures from a transient `mqttInfo` error**: the
  Philips backend sporadically returns code `16002` "Not binding to the device"
  even for correctly-bound devices (`deviceList` confirms the binding). It now
  retries this like a 503 instead of treating it as a hard failure.
- **Config flow crash on start** (`AttributeError: property '_reauth_entry_id' of
  'PhilipsAirplusConfigFlow' object has no setter`): a newer Home Assistant
  Core version reserves `_reauth_entry_id` as a read-only property on the
  `ConfigFlow` base class. Renamed our own bookkeeping attribute to
  `_philips_reauth_id` to avoid the collision.
- **APK upload step failing**: `manifest.json` was missing the
  `file_upload` dependency required by any integration using a `FileSelector`
  in its config flow. Added `"dependencies": ["file_upload"]`.
- **Entities showed "available" but couldn't be controlled** when the
  physical fan itself was offline (only visible via the Philips app showing
  "not available"): `available` only checked whether *our own* MQTT socket
  reached the AWS IoT broker, which succeeds independently of whether the
  device itself is connected. Added `PhilipsAirplusCoordinator.device_available`,
  which additionally checks the shadow's own `ConnectType` field once a
  reported state has arrived; `fan`/`switch`/`sensor` entities and
  `diagnostics.py` now use it instead of the raw socket-connected flag.
- Integration README's "Notes / gotchas" still described the old
  `user_id`-only reauth flow (leftover from before the config flow rewrite);
  updated to describe the actual email+OTP reauth behavior.
- Grammar fix (comma splice) in the German APK-step description.

## [0.2.0] - 2026-07-02

Initial public release.

- Email + OTP setup flow: upload your own Philips Air+ APK (mSecret extracted
  locally via `apk_extract.py`, never committed to the repo), sign in with
  email + one-time code (`oneid_login.py` derives the gaoda `user_id` directly
  from the Gigya OTP login response, no OAuth/PKCE needed).
- `fan`, `switch` (beep, timer), `sensor` (timer remaining, RSSI, uptime,
  free memory) entities for the CX3550/01, driven by a persistent
  MQTT-over-WSS device-shadow connection.
- Repo hardened for publication: no decompiled APK, no RE tooling, no
  personal identifiers or account secrets in git history.
