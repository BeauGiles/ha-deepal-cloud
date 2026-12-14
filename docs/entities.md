# Entities and services

Entities are only created once your car reports the data they need, so you will see a subset of these.

| Platform | Examples |
| --- | --- |
| Sensor | State of charge, Estimated range, Odometer, Speed, Charging power, Battery power (S07 live: + driving, - regen or charging), Battery current, Charging status, Charging type (None, AC, DC), Charging current, Remaining charge time, Tyre pressures, Lowest tyre pressure, Inside temperature, Outside temperature (S05), Cabin humidity, Cabin climate mode, Power status, Vehicle status (In use, Parked), OTA status, Vehicle image URL. Diagnostic: MQTT data or SDA data, Cabin fan level (S07 live, beta), Raw condition data |
| Binary sensor | Any door, Any window, individual doors/windows, Boot, Driver/Passenger door locked, Charging cable, DC charge gun, Charging, Charging schedule enabled, Vehicle connected, lights, Seat heater/ventilation on, Tyre pressure warnings, Low tyre pressure, Bonnet, Front boot, Fog lamps, Dashboard warning lights (S05) |
| Lock | Door lock (S07, opt-in S05) |
| Climate | Cabin climate (control on S07, read-only elsewhere) |
| Number | Charge limit, Seat heater/ventilation level (S07 only) |
| Switch | Charging schedule enabled, Steering wheel heater (S07 only), Front defrost (experimental, only when the car's app offers defrost; not the S07) |
| Time | Charging schedule start/end (S07 only) |
| Button | Refresh vehicle data, Flash lights, Honk horn, Lower/Raise windows, Open/Close boot |
| Image | Vehicle image (falls back to the Deepal logo when the picture is unavailable) |
| Device tracker | Location (S05 and S07, with **Vehicle location** on - see [Location](../README.md#location)) |
| Update | Firmware update (S07 only, read-only): installed and latest version, release notes, dates and upgrade progress |

VIN is used as the device serial number. The car's firmware version shows as the device's Firmware/software version (REST/S07 only). On the S07, a **Firmware update** entity (the Home Assistant `update` domain, built on the 2.0 vota OTA backend) shows the installed and latest firmware versions, release notes, install and issue dates, estimated install time and live upgrade progress. It is read-only and never starts an install. An OTA status sensor is created where the car provides one, and stays as the fallback where vota does not answer. Remaining charge time is available both as minutes and as an `H:MM` sensor for dashboards. Entity names follow Home Assistant's sentence-case convention.

**Low tyre pressure.** The Lowest tyre pressure sensor and Low tyre pressure binary sensor are built in on every vehicle that reports any tyre pressure (not just the per-wheel warning flags, which come from the S05 and from S07 live MQTT) - the same thing a `min_max` + `threshold` helper pair would do by hand. The warning threshold defaults to 230 kPa and is configurable per vehicle under **Configure**.

**`deepal.set_charge_window` service.** Sets the Charging schedule start and end times in one call, without disturbing whether each is currently on or off (the plain switch and the Time entities always set both together). Target the Charging schedule switch entity. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

**`deepal.send_test_ac_command` service (experimental, REST/S07 only).** Sends a raw, guessed `command` value to the air-conditioner control endpoint, keeping everything else the same as a normal AC-on command. For testing undocumented command strings found in the official app's code - `rapid_cool`/`rapid_warm`-style rapid cooling/warming, pre-defrost, air purification - that this integration has not confirmed do anything. Target the Cabin climate entity. Nothing in the integration sends anything other than the proven `"air"` command on its own; this is purely a tool for finding out what else the endpoint accepts. Please share what you find (or don't) in an issue.
