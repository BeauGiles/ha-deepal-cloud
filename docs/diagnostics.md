# Diagnostics

**Download diagnostics** on the device page gives one file for a bug report. VIN, plate, tokens, PIN, keys and account IDs are redacted, and so are the position, altitude, heading, GPS time and location hash. Vehicle data such as doors and charge level is not, so check before sharing.

## What's in the file

| Section | What it shows |
| --- | --- |
| `integration_version`, `vehicle` | The version, and the car as the cloud lists it (model, protocol, drive side) |
| `detection` | Which protocol the integration picked (`TLV` = S07, `MQTT` = S05, `SDA-MQTT` = E07), where the data comes from, and the cloud hosts for the account's region |
| `config_entry_data`, `config_entry_options` | The login (tokens, keys and IDs redacted) and your Configure settings |
| `refresh` | Whether the last poll worked, how many failed in a row, and the poll interval |
| `live_mqtt` | With **Keep a live MQTT connection** on: sessions completed, pushes received, the last push and the last error. A car that's asleep shows no recent pushes and no error (S07 keep-alives aren't counted) |
| `mapped_telemetry` | The car's data as the entities read it, after the poll and live pushes are merged |
| `raw_mqtt`, `raw_sda` | Every raw signal from the last MQTT push (S05, S07 with live MQTT) or SDA read (E07) |
| `unmapped_signals` | Raw signals no entity reads yet |
| `location_check` | S07 with live MQTT: how far the pushed position is from the polled one, in metres only (over 50 km shows as "over 50 km"), and the format of each |
| `mqtt_topics` | The MQTT topics the account is given, with the car's ID redacted |
| `ota`, `firmware_version` | S07: the OTA status and software version |
| `endpoint_probes` | The read-only probes below |
| `api_capture` | With **Enable redacted API logging** on: the last 300 REST and MQTT exchanges, redacted |

## Endpoint probes

Every **Download diagnostics** click also tries some read-only endpoints found in the official app (v1.12.0) that the integration doesn't otherwise use, under `endpoint_probes`. Nothing acts on the results. They are here to find out which endpoints return useful data on each car.

✅ returns data · ⚠️ fails (harmless; the error is in the file) · 🆕 never tried on a real car

**S07 (REST) and S05 (MQTT), called the same way.** The S07 column is from an Australian S07, the same in four downloads on 2026-12-11:

| Probe | S07 | S05 |
| --- | :---: | :---: |
| `function-config` (v1) | ✅ the app's feature list for the car | 🆕 |
| `function-config` (v2) | ⚠️ 404, doesn't exist | 🆕 |
| `vehicle/condition` (v2) | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `departure-plans/plan-list` | ✅ empty (no departure plan set) | 🆕 |
| `ota/check-latest-version` | ✅ installed version | 🆕 |
| `charge/plans` | ⚠️ `COMMON_1_1_01_001` | 🆕 |
| `car/detail` | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `car/get-vehicle-model` | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `car/setting` | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `shares/vehicle-permissions` | ✅ empty (car not shared) | 🆕 |

`vehicle/condition` v2 may be the MQTT side of the condition fetch, so only an S05 download can tell. `car/setting` probably needs a car-sharing ID. See [issue #74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74) for these and the write commands that used to be probed by mistake.

**E07 (SDA), a separate set over the SDA gateway:**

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
| `car/condition/latest/get` (field names and types only) | 🆕 |

Every E07 probe is untested: no diagnostics download with them has been shared yet (see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5)). The `ota/*` ones matter most: the software version only shows on the S07 today, and an OTA probe that returns a version on the S05 or E07 would let it show there too.

## Raw-signal sensors

The "SDA data" and "MQTT data" diagnostic sensors list every raw signal the car reports that no entity reads yet, live rather than once per download. They're enabled by default. Their attributes are normally kept out of history, since they change with every report. While **Enable redacted API logging** is on, they are recorded too, so you can look back over the last days (as long as Home Assistant keeps history, 10 days by default) to see how a signal changed on a drive or a charge.

| Car | Protocol | Raw-signal sensor | When it's created |
|---|---|---|---|
| S05 | `MQTT` | MQTT data | Always: the S05 gets its condition over MQTT on every poll |
| S07 | `TLV` | MQTT data | Only with **Keep a live MQTT connection** on, since the S07 otherwise polls over REST |
| E07 | `SDA-MQTT` | SDA data | Always: its condition comes from the SDA endpoint. The live option doesn't apply yet |
| Other cars | REST | None | Only the Raw condition data sensor (disabled by default) |

On an S07, changing the option reloads the integration, so the sensor appears or goes away straight away. It fills in after the first push (about 30 seconds while the car is awake) and stays unknown while the car sleeps. The diagnostics download's `live_mqtt` section tells a sleeping car apart from an error.
