# Entities and services

Entities are only created once your car reports the data they need, so you will see a subset of these.

| Platform | Examples |
| --- | --- |
| Sensor | State of charge, Estimated range, Odometer, Trip distance and Distance yesterday (only on cars that report them), Speed, Charging power, Battery power (S07 live: + driving, - regen or charging), Battery current, Charging status, Charging type (None, AC, DC), Charging current, Charge limit (E07, and the S07 while remote commands are off), Remaining charge time, Charge finish time, Tyre pressures, Lowest tyre pressure, Inside temperature, Outside temperature (S05), Sunroof position (S05, beta), Cabin humidity, Cabin climate mode, Power status, Vehicle status (In use, Parked), OTA status, Vehicle image URL, Parked address (S05 and S07, with **Look up parked address** on - see [Location](location.md#parked-address)). Diagnostic: MQTT data or SDA data, Cabin fan level (S05, and S07 live, beta), Raw condition data |
| Binary sensor | Any door, Any window, individual doors/windows, Boot, Driver/Passenger door locked, Charging cable, DC charge gun, Charging, Charge flap and Air recirculation (S05, beta), Vehicle connected, lights, Seat heater/ventilation on, Tyre pressure warnings, Low tyre pressure, Bonnet, Fog lamps, Dashboard warning lights (S05), Awake (S07 with live MQTT) |
| Lock | Doors (S07 and S05) |
| Climate | Cabin climate (control on the S07 and S05, read-only on the E07 and while remote commands are off) |
| Number | Charge limit (S07 only), Seat heater/ventilation level (S07 and S05) |
| Switch | Charging schedule (S07 and S05), Charging schedule until full (S05 PHEV), Steering wheel heating (S07 and S05), Longer live connection (S07 with live MQTT; a setting for Home Assistant, not the car) |
| Time | Charging schedule start/end (S07 and S05) |
| Button | Refresh vehicle data (all cars), Flash lights and Honk horn (S07), Lower/Raise windows and Open/Close boot (S07 and S05), Test MQTT listen (E07, diagnostic) |
| Image | Vehicle image (falls back to the Deepal logo when the picture is unavailable) |
| Device tracker | Location (S05 and S07, with **Vehicle location** on - see [Location](location.md)) |
| Update | Firmware (S07 only, read-only): installed and latest version, release notes, dates and upgrade progress |

VIN is used as the device serial number. The car's firmware version shows as the device's Firmware/software version (REST/S07 only). On the S07, a **Firmware** entity (the Home Assistant `update` domain, built on the 2.0 vota OTA backend) shows the installed and latest firmware versions, release notes, install and issue dates, estimated install time and live upgrade progress. It is read-only and never starts an install. An OTA status sensor is created where the car provides one, and stays as the fallback where vota does not answer. Remaining charge time is available both as minutes and as an `H:MM` sensor for dashboards, and **Charge finish time** gives the clock time, moving only when the estimate is out by 3 minutes or more. Entity names follow Home Assistant's sentence-case convention.

## Which controls you get

**Controls need remote commands.** Turn on **Enable remote commands** and enter your control PIN, during setup or under **Configure**. Until then the locks, numbers, control switches, times and control buttons aren't created, and Cabin climate only shows its state. Turning remote commands off again removes them from Home Assistant, so check any automation or dashboard that uses them. **Refresh vehicle data** always stays. The E07 has no controls.

Controls follow the car's feature list, the same list (`function-config`, `confList`) the official app reads to decide which buttons to show. So you only get the controls your car offers.

- **Two spellings.** Codes come as names like `DriverSeatHeaterSW` on some gateways and as `#driverSeatHeat` style codes on others, with or without the `#`. Both are matched, ignoring case and punctuation.
- **An unreadable list holds nothing back.** If the list can't be read, every control is created, as before the list was used.
- **A change to the list removes nothing.** A control the list doesn't offer is still kept if it's already in Home Assistant, so an update never takes away an entity in use.
- **Re-read daily.** The list is read when the integration loads, then every 24 hours, or an hour after a failed read. The last good list is kept if a read fails. New or removed controls take effect at the next reload.
- **Check it in diagnostics.** The `feature_list` section of [the diagnostics download](diagnostics.md) has the raw codes and which controls they turn on (`offered`).

| Control | Turned on by any of |
| --- | --- |
| Climate | `ACSW`, `#acOpen` |
| Door lock | `DoorLock`, `#lockControl` |
| Windows | `WindowSW`, `#windowControl` |
| Boot | `TrunkUnlock`, `TrunkAutoSW`, `#trunkControl` |
| Flash lights, Honk horn | `FlashHonk`, `#findCar` |
| Driver seat heater | a code starting `DriverSeatHeater` or `#driverSeatHeat` |
| Passenger seat heater | a code starting `FronSeatHeater` or `#passengerSeatHeat` |
| Driver seat ventilation | a code starting `DriverSeatVentilator` or `#driverSeatVent` |
| Passenger seat ventilation | a code starting `FronSeatVentilation` or `#passengerSeatVent` |
| Steering wheel heater | any code containing "steer" |
| Charging schedule | `BatteryChargingPlan`, `#chargingScheduleStartTime` |
| Charge limit | `BatteryMaxSoc`, `#chargeSet` |

An Australian S07 (2026-12-16) lists every control here.

**Low tyre pressure.** The Lowest tyre pressure sensor and Low tyre pressure binary sensor are built in on every vehicle that reports any tyre pressure (not just the per-wheel warning flags, which come from the S05 and from S07 live MQTT) - the same thing a `min_max` + `threshold` helper pair would do by hand. The warning threshold defaults to 230 kPa and is configurable per vehicle under **Configure**.

## Services

Run these from **Developer Tools → Actions** or an automation.

| Service | What it does | Cars |
| --- | --- | --- |
| `deepal.set_charge_window` | Sets the Charging schedule start and end times in one call | S07, S05 |
| `deepal.authorize_qr` | Allows location sharing from the car's QR code. See [Location](location.md) | S05 |
| `deepal.get_engineering_code` | Gives the daily code for the hidden engineering menu, at your own risk. See [Engineering menu code](engineering-code.md) | S07 (others return codes that probably won't work) |
| `deepal.send_test_ac_command` | Test tool: sends another `command` value to the climate endpoint | S07 |
| `deepal.send_test_command` | Test tool: sends one raw signed command to a control endpoint | S07 |
| `deepal.send_test_mqtt_command` | Test tool: sends one raw MQTT command | S05. An S07 doesn't act on them |

**`deepal.set_charge_window`** acts on the Charging schedule switch, so it is only there when that switch is. It leaves the start and end switches as they are. The exception is an S05 schedule that charges until full: giving it an end time also switches the end on. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

> [!CAUTION]
> The three test services send commands nobody has confirmed to a real car. The integration never uses them by itself. They need remote commands on, and don't check the car's feature list. The requests that are known to work are in [S07 REST API](s07-api.md). If you try one, please share the result in an issue.
