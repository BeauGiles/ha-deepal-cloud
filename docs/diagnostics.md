# Diagnostics

**Download diagnostics** on the device page gives one file with protocol detection, mapped and raw signals, which signals no entity reads yet and, with **Enable redacted API logging** on, the last 300 REST and MQTT exchanges (`api_capture`). VIN, plate, location and tokens are redacted, but check before sharing.

## Endpoint probes

Beyond the regular telemetry sensors, every **Download diagnostics** click also tries a handful of read-only endpoints found in the official app (v1.12.0) that this integration doesn't otherwise use, under `endpoint_probes` in the file. They're reported for visibility only - nothing in the integration acts on the result, and none of them ever change what you see in Home Assistant. This is the only way anything here gets upgraded from "found in the app binary" to "confirmed real data" - if you're on an S05 or E07 and willing to share a download, it directly helps close these gaps.

✅ confirmed to return data · ⚠️ confirmed to fail (reported why, harmless) · 🆕 untested, never tried against a real car

**REST (S07) and MQTT (S05) - same set, called the same way:**

| Probe | S07 | S05 |
| --- | :---: | :---: |
| `function-config` (v1) | ✅ | 🆕 |
| `function-config` (v2) | ⚠️ 404 - doesn't exist | 🆕 |
| `vehicle/condition` (v2) | ⚠️ generic server error | 🆕 |
| `departure-plans/plan-list` | ✅ (empty on every car seen so far) | 🆕 |
| `ota/check-latest-version` | ✅ | 🆕 |
| `charge/plans` | 🆕 | 🆕 |
| `car/detail` | 🆕 | 🆕 |
| `car/get-vehicle-model` | 🆕 | 🆕 |
| `car/setting` | 🆕 | 🆕 |
| `shares/vehicle-permissions` | 🆕 | 🆕 |

S05 probing is itself new - previously skipped entirely, since nobody had ever confirmed this fork works on a real S05 at all.

**SDA (E07) - a separate set, over the SDA gateway instead:**

| Probe | E07 |
| --- | :---: |
| `app-func/get-function` | 🆕 |
| `car-event/last` | 🆕 |
| `car-ctrl/get-mqtt-server-config` | 🆕 |
| `ota/get-task`, `ota/get-progress`, `ota/get-upgrade-history` | 🆕 |
| `res/ota/list` | 🆕 |
| `vin-charge/list`, `vin-charge/status` | 🆕 |
| `car/my-car-list`, `car/my-device-list` | 🆕 |
| `car-auth/get-car-auth-list` | 🆕 |
| `pin/get-pin-status` | 🆕 |

Every single E07 probe is untested - no diagnostics download with any of them has ever been shared (see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5)). The `ota/*` ones on both sides are of particular interest: the device's Firmware/software version only works on REST (S07) today (see [Entities and services](entities.md)), because that's the only vehicle type where an OTA version string has actually been confirmed. If `ota/check-latest-version` (S05) or any of the E07 OTA probes turn out to return a usable version too, that's the path to adding it there as well.

**Live, not just in a download:** the "SDA data" and "MQTT data" diagnostic sensors list every raw signal the car reports that no entity reads yet, live and continuously - not just once per diagnostics download. They're enabled by default while support for these cars is this early-stage. Their attributes are normally kept out of history, since they change with every report. While **Enable redacted API logging** is on, they are recorded too, so you can look back over the last days (as long as Home Assistant keeps history, 10 days by default) to see how a signal changed on a drive or a charge.

| Car | Protocol | Raw-signal sensor | When it's created |
|---|---|---|---|
| S05 | `MQTT` | MQTT data | Always: the S05 gets its condition over MQTT on every poll |
| S07 | `TLV` | MQTT data | Only with **Keep a live MQTT connection** on, since the S07 otherwise polls over REST |
| E07 | `SDA-MQTT` | SDA data | Always: its condition comes from the SDA endpoint. The live option doesn't apply yet |
| Other cars | REST | None | Only the Raw condition data sensor (disabled by default) |

On an S07, changing the option reloads the integration, so the sensor appears or goes away straight away. It fills in after the first push (about 30 seconds while the car is awake) and stays unknown while the car sleeps. The diagnostics download's `live_mqtt` section tells a sleeping car apart from an error.
