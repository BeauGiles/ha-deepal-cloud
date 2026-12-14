# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

## Before 0.5.0

- [x] Run the betas on the AU S07 for a few days: unplug after a charge, a couple of drives, overnight sleep. Charging status, Charging power and Vehicle status were right (beta27, 11 to 14 Dec). The tracker wasn't, so it ships as experimental.
- [x] Add a 0.5.0 (Unreleased) changelog entry summing up the 0.4.7 betas, with an **Upgrading from 0.4.6** section.
- [ ] Refresh the login token outside the poll. Commands, the PIN check (`security-code/get-status`), the test services and the diagnostics probes fail with `APP_1_1_02_004` once the token expires, and only the poll refreshes it. With live MQTT on the poll rarely meets the error, so this can last minutes (seen 14 Dec, 10:02 to 10:05 UTC, beta29). On `APP_1_1_02_004` / `APP_1_1_02_005`, refresh and store the token as the poll does (`_async_refresh_and_persist_tokens`) and retry once; fall back to the re-login prompt if the refresh fails.
- [ ] Bump the version to 0.5.0 and date the changelog entry.
- [ ] Check the README feature table still matches TESTING.md.

## S07

- [ ] Use the live boot, rear lock and seat heating values once their encodings are known (see TESTING.md).
- [ ] Find the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters.
- [ ] Find where the one-off location jumps come from (a day of redacted API logging). On beta27 the parked car still flicked Home / Away / unknown about every 30 minutes overnight (11 to 12 Dec), and since 14 Dec the live pushes send 0,0 with no satellites, which leaves the tracker unknown instead of keeping the last position.
- [x] Review the new 2.0 probes (beta27 download, 2026-12-14). Results are in TESTING.md: condition v2 works but adds nothing usable, and the other 2.0 `/appgw` endpoints 404 or fail on the AU cluster, so there's nothing for `gating.py` or Commute / Long Trip yet.
- [ ] Find which token the `/user-apigw/` endpoints want. Every probe there (vota OTA, smart trips, cloud profile, health check, strategy list) is refused with `invalided token`, while the tuid-keyed ones get through.
- [ ] Find the `strategyCode` that `vot-api-server/api/strategy/getStrategy` wants (it may come from the strategy list, once that endpoint accepts our token).
- [ ] Try the MQTT `properties/get` request as the vehicle refresh: the car sent a full 54-signal report about 11 seconds after one, which could replace the REST `condition-inquiry` wake.
- [ ] Try `deepal.send_test_mqtt_command` on the S07 (see TESTING.md). If the car acts on it, MQTT could reach what REST can't: power saving (`Cnr_RemPwrUpSet`), camp mode (`Cnr_ActCamp*`), the discharge limit (`Cnr_DchaSocLimitSet`) and find car (`Cnr_Sys_RKESeekCar`). First AU attempt (beta29, 2026-12-14) never reached MQTT: `_mqtt_command_exchange` runs the control-PIN flow first, and `security-code/get-status` failed with `APP_1_1_02_004 Operation failed` (the same gate as the REST door/window/trunk commands). OTA, function-config, getConnConf (commands topics present) and the auth token all succeeded before it.
- [ ] Add a skip-PIN option to `deepal.send_test_mqtt_command` (e.g. `skip_pin: true`). The published MQTT command is signed with the per-session `secret_key` from the broker handshake, not the control PIN or rcToken, so the `check_control_code` precondition in `_mqtt_command_exchange` is not needed to send one. Skipping it lets the harness fire a harmless command (the wake `Cnr_ReWakeup` / `TxWakeup`, or lock-while-locked) and watch for a `commands/res`, to find out whether the S07 acts on MQTT without a working control PIN. Open question: the car may still require an unlocked (rcToken) session before it acts, even though our publish does not carry it.
- [ ] Firmware update entity from the 2.0 OTA backend (vota, `/app-apigw/ota-service/.../vota/v1/firmware/changan`, SDA host, by VIN), which works on the AU S07 from beta29: installed and latest version, install and issue dates, estimated install time, upgrade state and progress, and release notes in en-AU, en-GB and zh-CN. Keep the current OTA status sensor as the fallback when vota fails. Check whether vota answers for the S05 and E07 too.
- [ ] Retry `vot_strategy_list` (`/app-apigw/vot-api-server/strategy/list`) with `userId` in the body (beta29: `illegal parameter userId`), and pass any strategy codes it returns to `getStrategy`.
- [ ] Fix the other beta29 `/app-apigw` probes: `health_check` is a 404 (wrong path), `smart_trips` returns `500012` (body), cloud profile v4 `40005` and guest `1003` (parameters).
- [ ] Remove the `condition_v2_fetch_type` probe: it returns the same as `condition_v2`.
- [ ] Front/rear defrost: the earlier `control/defrost` try was rejected (`HW_1_1_01_001`), but the 2.0 app uses the command `FRONT_DEFROST` (and a rear variant), not `"defrost"`. Retry with `deepal.send_test_command` before wiring a switch. The beta27 feature list still has no defrost entry, so it will probably be rejected again.

## Backburner

- [ ] Charge plan validity ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): the S07's charging plan always reads `isValid: 0`, and the Charging schedule switch never sends the signed `charge/validity` command. Check in the app whether turning the schedule on changes `isValid` before building anything.
- [ ] OTA install appointment (`control/fota-plan`, [#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): it schedules a real firmware install. Leave it until the app actually offers scheduling an update.

## S05

- [ ] Get a diagnostics download from an S05 owner, then check the MQTT charging-state mapping, commands and live session against it.
- [ ] OTA: the S05's diagnostics now probe `ota/get-upgrade-status` and `ota/current-version` (`ota_upgrade_status`, `ota_current_version`). If an S05 download shows they work, drop the MQTT skip in `_async_ota_info` so the S05 gets the OTA status sensor and the software version on its device page.

## E07

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Review the new 2.0 read-only probes once a download shows what they return: car online status, condition v2, the new OTA task, parking photo, car profile. An "Online" binary sensor and an OTA status sensor are the obvious first wins.
- [ ] Listen-only MQTT probe: the **Test MQTT listen** button is in (diagnostic, E07 only). Get an E07 owner to press it and send a download, then read `sda_mqtt_probe`: whether the broker accepted the login, the message frame, and which `Et_*` events arrive (condition, location, OTA). The first version may only prove the connection works.
- [ ] Remote controls: the overseas 2.0 app adds an HTTP control channel (`car-control-encrypt` + poll `car-control-result`) alongside the MQTT broker, authorised by a digital-PIN control token, with a gzip/AES/base64 payload. See the 2.0 section of [docs/sda-app-findings.md](docs/sda-app-findings.md). Still needs one captured command to confirm the AES mode and parameter layout before anything is built.

