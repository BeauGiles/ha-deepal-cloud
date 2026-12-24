# To do

Open work only. What needs checking on a real car is in [TESTING.md](TESTING.md), and finished work is in the [changelog](CHANGELOG.md).

## Help wanted from owners

A **Download diagnostics** file from any of these cars would settle several items below:

- [ ] **S05**, electric or hybrid
- [ ] **S07 hybrid or range extender**
- [ ] **E07**

## S07

- [ ] **Install firmware from Home Assistant** ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)). The Firmware entity is read-only. This needs the app's upgrade request confirmed and a safeguard, since it starts a real install.
- [ ] **Charge schedule validity** ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)). The plan always reads `isValid: 0`, and the integration never sends the app's `charge/validity` command. First check whether turning the schedule on in the app changes `isValid`.
- [ ] **Live rear door locks.** The car sends 3, "no reading", so they come from the poll.
- [ ] **More from `condition_v2`.** It has fields nothing else gives, such as the defrost state and air direction. Each needs a download with the feature on, then off. See the [field list](docs/s07-condition-v2-fields.md).
- [ ] **Live charging codes 2 and 4** (`batteryChargeStatus`). 0 is not charging, 1 is charging and 3 is just stopped. Another Changan integration says 2 is complete and 4 is waiting for the schedule.
- [ ] **Strategy list.** `vot_strategy_list` is refused (`illegal parameter userId`). It needs a copy of the app's own request.

## S05

- [ ] **Firmware sensors.** If a download shows `ota_upgrade_status` and `ota_current_version` work, turn on the OTA status sensor and software version (the MQTT skip in `_async_ota_info`).
- [ ] **Hybrid fuel.** Confirm the fuel fields and their names.

## E07

- [ ] **More sensors.** Tyre pressures, outside temperature and humidity, once a download shows their names.
- [ ] **Online and firmware sensors.** The new endpoints to read are already in the download. See [Diagnostics](docs/diagnostics.md#e07-sda-a-separate-set-over-the-sda-gateway).
- [ ] **Listen to MQTT.** Read what the **Test MQTT listen** button collects.
- [ ] **Remote controls.** Needs one captured command from the 2.0 app. See [what to capture](docs/sda-app-findings.md#what-one-capture-needs-to-contain-for-an-e07-owner).

## Regions

- [ ] **Live MQTT addresses** for the Gulf, Saudi and CIS clusters. They use the European one for now.

## Decided against

- **Remote defrost on the S07.** The cloud refuses it.
- **MQTT commands on the S07.** The car doesn't answer them, so control stays on REST.
- **Asking the S07 for fresh data over MQTT.** The answer is empty, so the REST refresh stays.
- **Translated entity names.** They would change entity IDs between languages.
- **Endpoints that returned nothing useful.** They are listed in [Diagnostics](docs/diagnostics.md#shared-rest-set-s07-s05).
