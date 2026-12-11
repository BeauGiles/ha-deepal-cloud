# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

## Before 0.5.0

- [ ] Run beta12 on the AU S07 for a few days: unplug after a charge, a couple of drives, overnight sleep. Watch Charging status, Charging power, Vehicle status and the tracker.
- [x] Add a 0.5.0 (Unreleased) changelog entry summing up the 0.4.7 betas, with an **Upgrading from 0.4.6** section.
- [ ] Bump the version to 0.5.0 and date the changelog entry.
- [ ] Check the README feature table still matches TESTING.md.

## S07

- [ ] Use the live boot, rear lock, seat heating and steering wheel heating values once their encodings are known (see TESTING.md).
- [ ] Confirm or fix the Outside temperature scale.
- [ ] Find the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters.
- [ ] Find where the one-off location jumps come from (a day of redacted API logging).

## Backburner

- [ ] Charge plan validity ([#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): the S07's charging plan always reads `isValid: 0`, and the Charging schedule switch never sends the signed `charge/validity` command. Check in the app whether turning the schedule on changes `isValid` before building anything.
- [ ] OTA install appointment (`control/fota-plan`, [#74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74)): it schedules a real firmware install. Leave it until the app actually offers scheduling an update.

## S05

- [ ] Get a diagnostics download from an S05 owner, then check the MQTT charging-state mapping, commands and live session against it.

## E07

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Remote controls: the app uses a separate MQTT broker that isn't implemented.

