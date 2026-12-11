# To do

Open work, roughly in order. What needs checking on a real car is in [TESTING.md](TESTING.md).

## Before 0.5.0

- [ ] Run beta12 on the AU S07 for a few days: unplug after a charge, a couple of drives, overnight sleep. Watch Charging status, Charging power, Vehicle status and the tracker.
- [ ] Bump the version to 0.5.0 and add a 0.5.0 changelog entry that sums up the 0.4.7 betas, with an **Upgrading** section for the breaking changes:
  - Vehicle status reads In use / Parked instead of 1 / 2.
  - "DC charging current" is now "Battery current".
  - The Max charge limit and charging schedule mirror sensors are gone.
  - New setups have Vehicle location off.
- [ ] Check the README feature table still matches TESTING.md.

## S07

- [ ] Use the live boot, rear lock, seat heating and steering wheel heating values once their encodings are known (see TESTING.md).
- [ ] Confirm or fix the Outside temperature scale.
- [ ] Find the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters.
- [ ] Find where the one-off location jumps come from (a day of redacted API logging).

## S05

- [ ] Get a diagnostics download from an S05 owner, then check the MQTT charging-state mapping, commands and live session against it.

## E07

- [ ] Map tyre pressures, outside temperature and humidity once a diagnostics download shows them.
- [ ] Remote controls: the app uses a separate MQTT broker that isn't implemented.

