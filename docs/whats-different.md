# What this adds over danperks/ha-deepal

This integration is built on [danperks/ha-deepal](https://github.com/danperks/ha-deepal), which provided the account login, remote commands and S05 support. Both projects have kept moving since. This page is the short version of how they differ now. For renamed entities and how to switch, see [Moving from danperks/ha-deepal](migrating-from-danperks.md).

Compared from the code: danperks 0.5.0 (18 Dec 2026) and this integration at 0.5.1-beta26 (29 Dec 2026). Not everything here has been tried on a car: see [Testing](../TESTING.md).

## Added here

**Cars and regions**

- **E07:** telemetry, read-only.
- **S05 plug-in hybrid:** charging schedule control. Untested on a real car.
- **More than one car** on an account. Untested with two cars.
- **79 countries** at login, up from 8. Only Australia, Israel, Portugal and the UK are confirmed. See [regions](regions.md).
- **Password login** (experimental).

**S07**

- **Live MQTT, on by default.** Adds charging power, battery power, live speed and quicker charging, door and window updates.
- **Front doors and windows on the correct side** in right-hand-drive cars.
- **Firmware entity:** installed and latest version, with release notes. Read-only.
- **Lighter polling** while the car is parked or asleep.

**All cars, where the car reports it**

- **More entities:** Any window, Bonnet, fog lamps, dashboard warning lights, Low tyre pressure, Charge finish time, Vehicle image and others. See the [full list](migrating-from-danperks.md#entities-only-in-this-fork).
- **Parked address** (S05 and S07, off by default).
- **Controls that match the car:** only the ones its own feature list offers.
- **Download diagnostics,** with personal details redacted.
- **Setup screens** in Spanish, Portuguese, Italian and Dutch, as well as English.

## Done differently

- **Entity names** use Australian/UK wording, and keys follow the Deepal API fields where possible. This is the main breaking change.
- **Windows and boot** are buttons here and covers in danperks.
- **Controls** aren't created until remote commands are turned on with the control PIN.
- **Location** is off until you turn it on.

## Only in danperks

- **Front defrost switch,** on cars whose feature list includes it. It was removed here because Changan's cloud refused the command on an Australian S07.
- **Windows and Boot covers.**

## In both

Email and SMS login, S07 and S05 remote controls, S07 charge limit and charging schedule, S05 live MQTT (opt-in), S05 hybrid fuel sensors, location tracking and `deepal.set_charge_window`.
