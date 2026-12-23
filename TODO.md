# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

Findings from work already done live in the docs, not here:

- Read-only endpoint probes and what each returns per car (which set runs for the S07, S05 and E07, and why the S05 probes the vota firmware backend but the E07 does not): [docs/diagnostics.md](docs/diagnostics.md).
- How each car uses MQTT, including the confirmed result that the **S07 does not act on MQTT commands** (control stays on REST): [docs/mqtt-app-findings.md](docs/mqtt-app-findings.md).
- The E07 SDA interface and its 2.0 HTTP control path: [docs/sda-app-findings.md](docs/sda-app-findings.md).
- Which values come from the poll or live MQTT: [docs/polling-and-data-sources.md](docs/polling-and-data-sources.md).

## S07

- [ ] Use the live boot, rear lock and seat heating values once their encodings are known (see TESTING.md). The S07's live-MQTT seat gears use a different encoding from REST, so they are not mapped; the REST seat values are, with a parked car's `-1` (no reading) now held at the last real value (beta31/32).
- [ ] Find the CA hosts for the Middle Eastern, Saudi and CIS clusters. Latin America's now comes from Sunek0/ha-deepal-alternative (untested).
- [ ] Settle whether the MQTT `properties/get` request makes the car report at all, before testing it as the vehicle refresh. In the beta27 test, a full 54-signal report arrived about 11 seconds after a request. On 2026-12-18 (beta12) the car was awake and pushing every 30 s, and it answered with an empty `get/res` after 1.01 s. Nothing else came in the 18 s listen, which ended before the next scheduled push. So the beta27 report was most likely the regular 30 s push landing in the window. One clean test settles it: on an awake car, press **Test MQTT condition request** 15 to 20 s after a live push (watch `latestDate` on the MQTT data sensor), so the window closes before the next push is due, then download diagnostics. Any report in `mqtt_request_test.messages` after `get/res` is then a reply. If none comes, drop the idea: the request can't replace the REST `condition-inquiry` wake, and the sleeping-car test isn't needed.
- [x] End-of-charge check: done 2026-12-17 on beta11. REST polled every minute and agreed with live; resuming and unplugging showed at once; the solar pauses showed late until the `batteryChargeStatus` 3 fix.
- [ ] Watch `batteryChargeStatus` in future downloads. Seen on an AU S07 (2026-12-17): 0 not charging (plugged-in idle or unplugged), 1 charging, 3 for 30 s to 3 min right after every stop (solar pause, charger stop, unplug), then 0. 3 is read as not charging. The Deepal-platform labels in Sunek0/ha-mazda-6e-cx6e say 2 is completed and 4 is waiting. To confirm 4, plug in with the car's own charging schedule on, outside its window, and download diagnostics (the S05's equivalent, `ChrgSts` 8, means waiting for the schedule); to confirm 2, let a charge reach the car's limit while plugged in. Also check that a 3 always follows a 1.
- [ ] Add an install action to the firmware update entity (the `upgrade` write), the modern replacement for the `control/fota-plan` appointment in [#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74). Needs the vota upgrade call confirmed and a safe guard before it is wired. (The read-only firmware update entity itself shipped for the S07.)
- [ ] `vot_strategy_list` still fails `APIGW_1_1_01_008 illegal parameter userId`. Capture the app's real `strategy/req` payload before trying again; until then the probe is left as is.
- [ ] Mine `condition_v2` (`getCarConditionByCarId`): it returns a large superset of the poll, and its encodings match the **live MQTT** signals, not REST (65 of 65 shared populated fields were identical in the beta32 download), so the live-MQTT decoders apply and it could back entities over REST even on an S07 without live MQTT on. Outside temperature is not a win here: `environmentalTemp` sits at a constant `155` sentinel (the same reason it was dropped in beta16). The real unmapped targets are **front/rear defrost** (`frontDefrostStatus`, `frontDefrosterSwitch`, `AC_RearDefrosterSwitch`) and **AC air direction and level**; some populated fields are placeholders (`chargDeltMins` `8191`, `airConditioningSetTime` `31`), so each needs a known-state capture (defrost on, then off) to tell a real value from a sentinel. The full field list is in [docs/s07-condition-v2-fields.md](docs/s07-condition-v2-fields.md); background in [docs/diagnostics.md](docs/diagnostics.md). This is the likely source for the defrost task below.
- [ ] Front/rear defrost: the earlier `control/defrost` try was rejected (`HW_1_1_01_001`), but the 2.0 app uses the command `FRONT_DEFROST` (and a rear variant), not `"defrost"`. Retry with `deepal.send_test_command` before wiring a switch. The beta27 feature list still has no defrost entry, so it will probably be rejected again.

## Backburner

- **Entity-name translations: not doing.** Home Assistant builds a new entity's ID from its translated name, so a translated `entity` block would give non-English installs different entity IDs from the README, docs and example cards. `tests/test_translations.py` enforces English-only entity names; the config and options flow stay translated.
- [ ] Charge plan validity ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): the S07's charging plan always reads `isValid: 0`, and the Charging schedule switch never sends the signed `charge/validity` command. The beta29 download surfaces a real `planId` (`chargePlanList[0].planId`) to test a `charge/validity` service against, but it is still the always-invalid plan; the `charge/plans` list endpoint still fails (`COMMON_1_1_01_001`). Check in the app whether turning the schedule on changes `isValid` before building anything. Since the release after 0.5.1-beta15 the switch reads On if `isValid` is 1, but a 0 still leaves it to the start and end switches.
- [ ] OTA install appointment ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): prefer the 2.0 **vota** backend over the old unsigned `control/fota-plan`. vota works on the AU S07, and `ota_check_latest_version` returns `existLatest` plus a `taskId` and `estimatedInstallTime`, so the firmware update entity is the place to add an install action. Still schedules a real firmware install, so leave the write until the entity is in and we understand the vota upgrade/appointment call.

## PHEV and range extender (EREV)

- [ ] Get a diagnostics download from an S05 PHEV, S07 PHEV or EREV owner. REST fuel (`"fuel": "1"`) is asked of every car since 0.5.1-beta9 and mapped to the fuel sensors; a download shows whether the block arrives and its field names, the model code, the feature codes, and the live fuel signals.
- [ ] S05 PHEV charging schedule: built after 0.5.1-beta15 with Sunek0/ha-deepal-alternative's add-then-delete flow. Needs an owner to test it (steps in TESTING.md).

## S05

- [ ] Get a diagnostics download from an S05 owner. It settles several open questions at once: the MQTT charging-state mapping, commands and live session; whether the shared REST probes (including the **vota** firmware backend and `ota_check-latest-version`) answer for an S05; and the two S05-only OTA reads below.
- [ ] OTA: the S05's diagnostics probe `ota/get-upgrade-status` and `ota/current-version` (`ota_upgrade_status`, `ota_current_version`). If an S05 download shows they work, drop the MQTT skip in `_async_ota_info` so the S05 gets the OTA status sensor and the software version on its device page.

## E07

The E07 runs its own SDA probe set (not the S07/S05 REST set), with its own `car-info-api` OTA endpoints rather than vota. See [docs/diagnostics.md](docs/diagnostics.md).

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Review the new 2.0 read-only probes once a download shows what they return: car online status, condition v2, the new OTA task, parking photo, car profile. An "Online" binary sensor and an OTA status sensor are the obvious first wins. An OTA probe that returns a version would let the software version show on the E07 too.
- [ ] Listen-only MQTT probe: the **Test MQTT listen** button is in (diagnostic, E07 only). Get an E07 owner to press it and send a download, then read `sda_mqtt_probe`: whether the broker accepted the login, the message frame, and which `Et_*` events arrive (condition, location, OTA). The first version may only prove the connection works.
- [ ] Remote controls: the overseas 2.0 app adds an HTTP control channel (`car-control-encrypt` + poll `car-control-result`) alongside the MQTT broker, authorised by a digital-PIN control token, with a gzip/AES/base64 payload. See the 2.0 section of [docs/sda-app-findings.md](docs/sda-app-findings.md). Still needs one captured command to confirm the AES mode and parameter layout before anything is built.
