# Diagnostics

**Download diagnostics** on the device page gives one file for a bug report. VIN, plate, tokens, PIN, keys and account IDs are redacted, and so are the position, altitude, heading, GPS time and location hash. Vehicle data such as doors and charge level is not, so check before sharing.

## What's in the file

| Section | What it shows |
| --- | --- |
| `integration_version`, `vehicle` | The version, and the car as the cloud lists it (model, protocol, drive side) |
| `detection` | Which protocol the integration picked (`TLV` = S07, `MQTT` = S05, `SDA-MQTT` = E07), where the data comes from, and the cloud hosts for the account's region |
| `config_entry_data`, `config_entry_options` | The login (tokens, keys and IDs redacted) and your Configure settings |
| `refresh` | Whether the last poll worked, how many failed in a row, and the poll interval |
| `live_mqtt` | With **Keep a live MQTT connection** on: sessions completed, failures, how long the last and longest connections stayed open, pushes received, the last push and the last error. A car that's asleep shows no recent pushes and no error (S07 keep-alives aren't counted) |
| `mapped_telemetry` | The car's data as the entities read it, after the poll and live pushes are merged |
| `raw_mqtt`, `raw_sda` | Every raw signal from the last MQTT push (S05, S07 with live MQTT) or SDA read (E07) |
| `unmapped_signals` | Raw signals no entity reads yet |
| `feature_list` | The car's feature codes (`codes`), when they were last read (`read_at`, Unix time), and which controls they turn on (`offered`). `offered` is empty when the list couldn't be read, and then every control is created. `codes` is the `confList` the integration is using, read at `read_at`; the `function_config` probe below reads it again at download time, so if the two differ the car's list has changed since and the controls will follow at the next reload. See [Which controls you get](entities.md#which-controls-you-get) |
| `location_check` | S07 with live MQTT: how far the pushed position is from the polled one, in metres only (over 50 km shows as "over 50 km"), and the format of each |
| `mqtt_topics` | The MQTT topics the account is given, with the car's ID redacted |
| `ota`, `firmware_version` | S07: the OTA status and software version |
| `endpoint_probes` | The read-only probes below |
| `api_capture` | With **Enable redacted API logging** on: the last 2000 REST and MQTT exchanges, redacted |

## Endpoint probes

Every **Download diagnostics** click also tries some read-only endpoints found in the official app (v1.12.0 and the 2.0 build) that the integration doesn't otherwise use, under `endpoint_probes`. Nothing acts on the results. They are here to find out which endpoints return useful data on each car.

Which set runs depends on the car:

- **The S07 (REST) and S05 (MQTT) run the same REST set.** So the S05 does probe the 2.0 endpoints too, including the **vota** firmware backend that drives the S07's firmware update entity. Every verdict below is from an Australian S07; the S05 column stays 🆕 until an S05 owner shares a download.
- **The E07 (SDA) runs a separate set** over the SDA gateway, with its own `car-info-api` OTA endpoints, **not** vota. See the table further down.

✅ returns data · ⚠️ fails (harmless; the error is in the file) · 🆕 never tried on a real car

### Shared REST set (S07, S05)

The S07 column was steady across downloads on an Australian S07 (2026-12-11 to 14).

| Probe | S07 (AU) | S05 |
| --- | :---: | :---: |
| `function-config` (v1) | ✅ the app's feature list for the car | 🆕 |
| `function-config` (v2) | ⚠️ 404, doesn't exist | 🆕 |
| `app-func-config` | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `condition` (v2) | ✅ a 342-attribute superset of the poll; encodings match the live MQTT, not REST (see below) | 🆕 |
| `departure-plans/plan-list` (v1) | ✅ empty (no departure plan set) | 🆕 |
| `departure-plans/plan-list` (v2) | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `ota_vota` firmware (by VIN) | ✅ drives the firmware update entity | 🆕 |
| `ota/check-latest-version` | ✅ installed version | 🆕 |
| `ota_cmd_result` (by VIN) | ⚠️ `FAIL` / `40001` (no OTA running; path works) | 🆕 |
| `charge/plans` | ⚠️ `COMMON_1_1_01_001` | 🆕 |
| `car/detail`, `car/get-vehicle-model`, `car/setting` | ⚠️ `COMMON_1_1_01_005` | 🆕 |
| `shares/vehicle-permissions` | ✅ empty (car not shared) | 🆕 |
| `vot_tuid` | ⚠️ structure only; its `condition_latest` and `getStrategy` sub-calls both error | 🆕 |
| `health-check` | ⚠️ 404 on the AU cluster (real path unknown) | 🆕 |
| `messages`, `unread` | ⚠️ the message lists error (`COMMON_1_1_01_001` / `_005`), unread empty; an earlier download returned counts, so maybe transient | 🆕 |
| `vot_strategy_list` | ⚠️ `APIGW_1_1_01_008 illegal parameter userId` | 🆕 |
| `cloud_profile` (`profile_v4`) | ✅ field names and types only; sometimes `40005 System busy` | 🆕 |
| `cma_app_reads` (vehicle model, manual, message tags) | ✅ links to the 3D car model and the owner's manual, and an empty tag list; no telemetry | 🆕 |
| `ota_upgrade_status`, `ota_current_version` | not run (S07 reads these directly) | 🆕 S05 only |

`function-config` returns the feature codes under `confList`. The front defrost switch is only created when one of them contains "defrost". Code names differ between cars and regions (for example `FrontDefrostSW` or `#frontDefrost`), so the match ignores case and the exact name. The same list decides the other controls too: see [Which controls you get](entities.md#which-controls-you-get).

`vot_strategy_list` needs a captured `strategy/req` payload from the app before the gateway will accept it. `car/setting` probably needs a car-sharing ID. `smart_trips` was dropped in beta32 after returning `500012` (no trips set) on every download. See [issue #74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74) for these and the write commands that used to be probed by mistake.

**Tried and dropped (AU S07, 0.5.1-beta5, 2026-12-16).** These were probed and returned nothing usable, so they no longer run. Don't add them back without a new reason.

| Endpoint | Result | Removed in |
| --- | --- | --- |
| `intl-app-car-control/api/heating-plans/query/list` (battery preheat plans, from the Mazda app on the same Changan backend) | ⚠️ 404: not served by Deepal's gateway, while other reads through the same gateway answered | [#147](https://github.com/BeauGiles/ha-deepal-cloud/pull/147) |
| `intl-app-user/api/vital-signs/query-list` | ⚠️ 404 | [#147](https://github.com/BeauGiles/ha-deepal-cloud/pull/147) |
| `shares/list` and the other shared-user lists | ⚠️ `HW_1_1_01_001` or other errors | [#147](https://github.com/BeauGiles/ha-deepal-cloud/pull/147) |
| Latest message, `getProtocolTypeByCarId` | ⚠️ errors | [#147](https://github.com/BeauGiles/ha-deepal-cloud/pull/147) |
| The six energy-screen endpoints (`energy_stats`) | ⚠️ 404 under both `/app-apigw` and `/appgw` | [#147](https://github.com/BeauGiles/ha-deepal-cloud/pull/147) |

The heating-plans write calls (`add-plan`, `update-plan`, `plan-availability`) were never sent. Not tried yet: the condition read's `airConditionPlan` / `departurePlan` criteria (Mazda sends them as `"0"`), which might return a cabin pre-conditioning schedule. They're only worth trying once a schedule is set in the app, since `departure-plans/plan-list` is still empty.

`condition_v2` (`getCarConditionByCarId`) is the most promising of these. On the AU S07 it returned a `serviceConditionList` of 342 `car_condition` attributes (about 88 populated) plus `THU_Service`, `BDC_Service` and `BMS_Service` blocks, a superset of the REST poll. It holds signals the integration doesn't map: `frontDefrostStatus` / `frontDefrosterSwitch`, `constantTempCabinStatus`, air direction and level, sentry-mode attributes and insulation resistance. Its encodings match the **live MQTT** signals rather than the REST poll: all 65 shared populated fields were identical in the beta32 download (`driverSeatHeatStatus` reads `6`, the live gear code, and locks read `3` for no reading). So the live-MQTT decoders apply, and it could back entities over REST even on an S07 without live MQTT on. The genuinely unmapped, still-live targets are front and rear defrost (`frontDefrostStatus`, `frontDefrosterSwitch`, `AC_RearDefrosterSwitch`) and AC air direction and level, each needing a known-state capture to decode. A populated field is not always real, though: `environmentalTemp` (车外温度) sits at a constant `155` sentinel, so it is not a usable outside temperature (the same reason it was dropped in beta16), and `chargDeltMins` `8191` and `airConditioningSetTime` `31` look like placeholders too. The full field list is in [s07-condition-v2-fields.md](s07-condition-v2-fields.md).

The two `ota_*` probes at the bottom run only for the S05 (and MQTT-fallback) path: they are the REST reads behind the S07's OTA status sensor and software version, and whether an S05 answers them is the question an S05 download would settle (the S05 section of [TODO.md](../TODO.md)).

### E07 (SDA), a separate set over the SDA gateway

| Probe | E07 |
| --- | :---: |
| `app-func/get-function` | 🆕 |
| `car-event/last` | 🆕 |
| `car-ctrl/get-mqtt-server-config` | 🆕 |
| `ota/get-task`, `ota/get-progress`, `ota/get-upgrade-history`, `get-ota-task` | 🆕 |
| `res/ota/list` | 🆕 |
| `vin-charge/list`, `vin-charge/status` | 🆕 |
| `car/my-car-list`, `car/my-device-list` | 🆕 |
| `car-auth/get-car-auth-list` | 🆕 |
| `pin/get-pin-status` | 🆕 |
| `car-online/car-status` | 🆕 |
| `condition/latest/get`, `getCarConditionByCarId` (v2) | 🆕 |
| `parking-number/find-photo` | 🆕 |
| `userCarConf/getProfile` | 🆕 |

These use the SDA `car-info-api` OTA backend, **not** vota, so the E07 would not get the vota firmware entity even once a download confirms them. Every E07 probe is untested: no diagnostics download with them has been shared yet (see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5)). The `ota/*` ones matter most: the software version only shows on the S07 today, and an OTA probe that returns a version on the E07 would let it show there too.

## Raw-signal sensors

The "SDA data" and "MQTT data" diagnostic sensors list every raw signal the car reports that no entity reads yet, live rather than once per download. They're enabled by default. Their attributes are normally kept out of history, since they change with every report. While **Enable redacted API logging** is on, they are recorded too, so you can look back over the last days (as long as Home Assistant keeps history, 10 days by default) to see how a signal changed on a drive or a charge.

| Car | Protocol | Raw-signal sensor | When it's created |
|---|---|---|---|
| S05 | `MQTT` | MQTT data | Always: the S05 gets its condition over MQTT on every poll |
| S07 | `TLV` | MQTT data | Only with **Keep a live MQTT connection** on, since the S07 otherwise polls over REST |
| E07 | `SDA-MQTT` | SDA data | Always: its condition comes from the SDA endpoint. The live option doesn't apply yet |
| Other cars | REST | None | Only the Raw condition data sensor (disabled by default) |

On an S07, changing the option reloads the integration, so the sensor appears or goes away straight away. It fills in after the first push (about 30 seconds while the car is awake) and stays unknown while the car sleeps. The diagnostics download's `live_mqtt` section tells a sleeping car apart from an error.
