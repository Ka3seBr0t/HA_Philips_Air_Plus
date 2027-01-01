# Philips Air+ for Home Assistant

A custom integration for devices in the **Philips Air+ app**, built for the
CX3550/01 ("Series 3000" stand fan). Devices are controlled via an **AWS IoT
device shadow over MQTT-over-WSS**, behind the Philips *air-matters / gaoda*
signed auth chain.

> This is **not** the upstream Versuni/HomeID integration. That one (see GitHub
> issue #21 on ShorMeneses/philips-airplus-homeassistant) returns "No devices
> found" for the CX3550 because it targets a different Philips backend.

## What it gives you (CX3550)

| Entity | Platform | Controls / shows |
|---|---|---|
| Fan | `fan` | on/off, speed 1/2/3 (percentage), presets **sleep** / **natural**, oscillate |
| Key beep | `switch` | key-tone on/off (config) |
| Timer | `switch` | auto-off timer activate (config) |
| Timer duration | `number` | auto-off timer length, 0–12 h in 1 h steps (config) |
| Timer remaining | `sensor` | countdown minutes (read-only) |
| Signal strength | `sensor` | WiFi RSSI dBm (diagnostic, off by default) |
| Uptime | `sensor` | device runtime seconds (diagnostic, off by default) |
| Free memory | `sensor` | free heap bytes (diagnostic, off by default) |

All control writes are **verified against a physical fan** (2026-06-27):
power, speed 1/2/3, sleep (D0310C=17), natural (D0310C=130), oscillate
(D0320F), beep (D03130), timer-activate (D03110). The timer-remaining field
(D03211) is read-only (the device sets it; writes are ignored).

Other models (AC purifiers, HU humidifiers, CX heaters) get a different entity
set, see the repo root [README](../../README.md#other-models).

## Setup

### 1. Install

The integration is in the Home Assistant Marketplace (HACS before 2026.11). Open
**Settings → Marketplace**, search for "Philips Air+", download it and restart
Home Assistant. You do not need to add a custom repository.

By hand: copy this folder to `config/custom_components/philips_airplus/` and
restart Home Assistant.

### 2. Add the integration

**Settings → Devices & Services → Add integration → "Philips Air+"**, then:

1. **Upload the Philips Air+ APK** (`com.philips.ph.homecare`). The
   integration reads the gaoda signing value (`mSecret`) from it (see
   [`apk_extract.py`](apk_extract.py)) and does not keep the APK. Where to get the
   APK and why it is needed is explained in the
   [main README](../../README.md#why-you-need-to-provide-an-apk).
2. **Enter your Philips account email.** You receive a 6-digit code.
3. **Enter the code.** The integration derives your account's gaoda
   `user_id` from the login response (see
   [`oneid_login.py`](oneid_login.py)), signs in (signed `getToken` → 7-day
   JWT), discovers your bound devices (`deviceList`), and creates the entry.
   All devices of the account appear.

You do not need a password or any device ids.

## How it works

- `iot_class: cloud_push`: one persistent MQTT-over-WSS connection **per device**.
  The device pushes shadow deltas. Changes made on the device itself are not
  always pushed, so the state is also requested every 30 s.
- Each (re)connect fetches `mqttInfo` again, because the signed WSS URL works for
  **one connection only** (within 1 h) and the `client_id` changes every time.
- Commands publish a `desired` patch to `$aws/things/<id>/shadow/update`; the
  device echoes `reported`, which updates the entity state.
- paho network thread ↔ HA asyncio loop bridged via `call_soon_threadsafe`.
- After a lost connection it retries, first after 2 s, later up to every 300 s.

## Notes / gotchas

- **Close the Philips phone app while HA is connected.** The two can disconnect
  each other.
- The JWT is valid for 7 days. A new one is fetched on the next connect once less
  than a day is left.
- If Philips refuses the sign-in while the integration starts, HA asks you to sign
  in again. You only need a new email code, the signing value is still stored. Only
  entries from before v0.2.0 also need the APK. If the cloud cannot be reached, HA
  tries again by itself.
