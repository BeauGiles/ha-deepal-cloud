# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

## Before 0.5.0

- [x] Run the betas on the AU S07 for a few days: unplug after a charge, a couple of drives, overnight sleep. Charging status, Charging power and Vehicle status were right (beta27, 11 to 14 Dec). The tracker wasn't, so it ships as experimental.
- [x] Add a 0.5.0 (Unreleased) changelog entry summing up the 0.4.7 betas, with an **Upgrading from 0.4.6** section.
- [x] Refresh the login token outside the poll (beta30). `_post` now refreshes once and retries on `APP_1_1_02_004` / `APP_1_1_02_005` (a lock coalesces concurrent refreshes), and the new token is persisted via the coordinator's `save_refreshed_tokens`, so commands, the PIN check, the test services and the diagnostics probes recover instead of failing until the next poll.
- [ ] Bump the version to 0.5.0 and date the changelog entry.
- [ ] Check the README feature table still matches TESTING.md.

## S07

- [ ] Use the live boot, rear lock and seat heating values once their encodings are known (see TESTING.md).
- [ ] Find the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters.
- [ ] Find where the one-off location jumps come from (a day of redacted API logging). On beta27 the parked car still flicked Home / Away / unknown about every 30 minutes overnight (11 to 12 Dec). The separate 0,0 / no-satellite push issue (since 14 Dec) is fixed in beta30: a no-fix push no longer overwrites the last position, so the tracker keeps it instead of going unknown.
- [x] Review the new 2.0 probes (beta27 download, 2026-12-14). Results are in TESTING.md: condition v2 works but adds nothing usable, and the other 2.0 `/appgw` endpoints 404 or fail on the AU cluster, so there's nothing for `gating.py` or Commute / Long Trip yet.
- [x] Re-point the 2.0 user-service probes from `/user-apigw` (CA host) to `/app-apigw` (SDA host, composite token), beta29 ([#122](https://github.com/BeauGiles/ha-deepal-cloud/pull/122)). This cleared the `invalided token` refusals; the beta29 download (`-6`, 2026-12-14) shows each probe's new state, folded into the items below.
- [x] Feed a `strategyCode` into `getStrategy` (beta30). `vot_strategy_list` now sends `userId` and passes any `strategyCode` it returns to `getStrategy` on `/app-apigw` (the `vot_tuid` probe keeps the older tuid-keyed `/user-apigw` call). A download will show whether the chain returns anything.
- [ ] Try the MQTT `properties/get` request as the vehicle refresh: the car sent a full 54-signal report about 11 seconds after one, which could replace the REST `condition-inquiry` wake.
- [x] Try `deepal.send_test_mqtt_command` on the S07 (see TESTING.md). **Answered (beta31, 2026-12-14): the S07 does not act on MQTT commands.** With `skip_pin: true` past the control-PIN gate, both the wake (`Cnr_ReWakeup` / `TxWakeup`) and lock-while-locked (`Cnr_RR_ObjDrv` / `Door_Lock`) published successfully but returned `MQTT command timed out without a correlated response` on the `commands/res` topic. The S07's MQTT carries telemetry only (the `properties/report` 54-signal `car_condition`); control stays on REST (`/appgw`). So the MQTT-only ideas above (power saving, camp mode, discharge limit, find car) are not reachable this way. A timeout proves no correlated reply, not strictly that the car ignored it, but combined with the S07 being a TLV/REST car this closes the question. First AU attempt (beta29) never reached MQTT because `_mqtt_command_exchange` ran the control-PIN flow first and `security-code/get-status` failed with `APP_1_1_02_004`; beta30's `skip_pin` got past that gate for the test.
- [x] Add a skip-PIN option to `deepal.send_test_mqtt_command` (`skip_pin: true`), beta30. The published MQTT command is signed with the per-session `secret_key` from the broker handshake, not the control PIN or rcToken, so the `check_control_code` precondition in `_mqtt_command_exchange` is not needed to send one. Skipping it lets the harness fire a harmless command (the wake `Cnr_ReWakeup` / `TxWakeup`, or lock-while-locked) and watch for a `commands/res`, to find out whether the S07 acts on MQTT without a working control PIN. Open question: the car may still require an unlocked (rcToken) session before it acts, even though our publish does not carry it.
- [x] Firmware update entity from the 2.0 OTA backend (vota, `/app-apigw/ota-service/.../vota/v1/firmware/changan`, SDA host, by VIN). Shipped for the S07: installed and latest version (with the `Deepal OS` prefix trimmed), install and issue dates, estimated install time, upgrade state and progress, and release notes in en-AU, en-GB and zh-CN. Read-only; the OTA status sensor stays as the fallback when vota fails.
- [ ] Check whether the vota backend answers for the S05 and E07 too, and add the firmware update entity there if it does.
- [ ] Add an install action to the firmware update entity (the `upgrade` write), the modern replacement for the `control/fota-plan` appointment in [#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74). Needs the vota upgrade call confirmed and a safe guard before it is wired.
- [x] Finesse the `/app-apigw` probes from the beta29 download (beta30):
  - `ota_vota` works (it feeds the firmware update entity above) and `ota_cmd_result`'s path works too (`FAIL` / `40001` only because no OTA is in progress); both left as they are.
  - `smart_trips` **dropped (beta32)**: the beta30 download still returned `500012` (no trips set) even with `userId`, so the probe is gone. `vot_strategy_list` now sends `userId` but still fails `APIGW_1_1_01_008 illegal parameter userId`; the gateway wants a different field or placement, so it is left until an app capture of the `strategy/req` payload shows the real shape.
  - `guest_profile` dropped (`1003` parameter error, low value); `profile_v4` kept (`40005 System busy`, may answer on retry).
  - `condition_v2_fetch_type` removed (same answer as `condition_v2`).
  - `health_check` kept despite its 404 on the AU cluster, in case another market or firmware answers it; the real path is still unknown.
- [ ] Front/rear defrost: the earlier `control/defrost` try was rejected (`HW_1_1_01_001`), but the 2.0 app uses the command `FRONT_DEFROST` (and a rear variant), not `"defrost"`. Retry with `deepal.send_test_command` before wiring a switch. The beta27 feature list still has no defrost entry, so it will probably be rejected again.

## Backburner

- [ ] Charge plan validity ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): the S07's charging plan always reads `isValid: 0`, and the Charging schedule switch never sends the signed `charge/validity` command. The beta29 download now surfaces a real `planId` (`chargePlanList[0].planId`) to test a `charge/validity` service against, but it is still the always-invalid plan; the `charge/plans` list endpoint still fails (`COMMON_1_1_01_001`). Check in the app whether turning the schedule on changes `isValid` before building anything.
- [ ] OTA install appointment ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): prefer the 2.0 **vota** backend over the old unsigned `control/fota-plan`. vota works on the AU S07 (beta29), and `ota_check_latest_version` returns `existLatest` plus a `taskId` and `estimatedInstallTime`, so the firmware update entity (S07 list above) is the place to add an install action later. Still schedules a real firmware install, so leave the write until the entity is in and we understand the vota upgrade/appointment call.

## S05

- [ ] Get a diagnostics download from an S05 owner, then check the MQTT charging-state mapping, commands and live session against it.
- [ ] OTA: the S05's diagnostics now probe `ota/get-upgrade-status` and `ota/current-version` (`ota_upgrade_status`, `ota_current_version`). If an S05 download shows they work, drop the MQTT skip in `_async_ota_info` so the S05 gets the OTA status sensor and the software version on its device page.

## E07

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Review the new 2.0 read-only probes once a download shows what they return: car online status, condition v2, the new OTA task, parking photo, car profile. An "Online" binary sensor and an OTA status sensor are the obvious first wins.
- [ ] Listen-only MQTT probe: the **Test MQTT listen** button is in (diagnostic, E07 only). Get an E07 owner to press it and send a download, then read `sda_mqtt_probe`: whether the broker accepted the login, the message frame, and which `Et_*` events arrive (condition, location, OTA). The first version may only prove the connection works.
- [ ] Remote controls: the overseas 2.0 app adds an HTTP control channel (`car-control-encrypt` + poll `car-control-result`) alongside the MQTT broker, authorised by a digital-PIN control token, with a gzip/AES/base64 payload. See the 2.0 section of [docs/sda-app-findings.md](docs/sda-app-findings.md). Still needs one captured command to confirm the AES mode and parameter layout before anything is built.

