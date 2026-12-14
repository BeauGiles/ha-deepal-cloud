# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

## Before 0.5.0

- [ ] Run beta12 on the AU S07 for a few days: unplug after a charge, a couple of drives, overnight sleep. Watch Charging status, Charging power, Vehicle status and the tracker.
- [x] Add a 0.5.0 (Unreleased) changelog entry summing up the 0.4.7 betas, with an **Upgrading from 0.4.6** section.
- [ ] Bump the version to 0.5.0 and date the changelog entry.
- [ ] Check the README feature table still matches TESTING.md.

## S07

- [ ] Use the live boot, rear lock and seat heating values once their encodings are known (see TESTING.md).
- [ ] Find the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters.
- [ ] Find where the one-off location jumps come from (a day of redacted API logging).
- [ ] Review the new 2.0 probes once a download shows what they return: `app-func-config` (could feed `gating.py`), departure plans v2 (may expose Commute / Long Trip), and the `ota-service` (vota) backend. On the AU `/appgw` cluster some may 404, as `function-config/v2` already does.
- [ ] Front/rear defrost: the earlier `control/defrost` try was rejected (`HW_1_1_01_001`), but the 2.0 app uses the command `FRONT_DEFROST` (and a rear variant), not `"defrost"`. Retry with `deepal.send_test_command` before wiring a switch.

## Backburner

- [ ] Charge plan validity ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): the S07's charging plan always reads `isValid: 0`, and the Charging schedule switch never sends the signed `charge/validity` command. Check in the app whether turning the schedule on changes `isValid` before building anything.
- [ ] OTA install appointment (`control/fota-plan`, [#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): it schedules a real firmware install. Leave it until the app actually offers scheduling an update.

## S05

- [ ] Get a diagnostics download from an S05 owner, then check the MQTT charging-state mapping, commands and live session against it.

## E07

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Review the new 2.0 read-only probes once a download shows what they return: car online status, condition v2, the new OTA task, parking photo, car profile. An "Online" binary sensor and an OTA status sensor are the obvious first wins.
- [ ] Remote controls: the overseas 2.0 app adds an HTTP control channel (`car-control-encrypt` + poll `car-control-result`) alongside the MQTT broker, authorised by a digital-PIN control token, with a gzip/AES/base64 payload. See the 2.0 section of [docs/sda-app-findings.md](docs/sda-app-findings.md). Still needs one captured command to confirm the AES mode and parameter layout before anything is built.

