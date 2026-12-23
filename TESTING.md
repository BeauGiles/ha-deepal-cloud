# Testing

What has been checked on a real car, and what still needs checking. If you can check anything in the **Needs checking** lists, a **Download diagnostics** file (with **Enable redacted API logging** on in **Configure**) is the most useful thing to send. See [Diagnostics](docs/diagnostics.md).

The automated tests (`pytest`) cover parsing, merging and every fix in the changelog, but they can only use values a real car has already sent. This page is about the real cars.

Last updated for 0.4.7-beta21 (2026-12-11).

## Deepal S07 (`TLV`)

Tested on an Australian S07 and a UK S07.

### Confirmed

- **Login:** email code, SMS code and password (email address, AU account).
- **Poll (REST):** state of charge, range, charge limit, charging status, cable, remaining charge time, doors, windows, boot, locks, cabin climate, inside temperature, humidity, tyre pressures, seat heating and ventilation, steering wheel heater, odometer, OTA status, vehicle image.
- **Controls:** lock and unlock, windows, boot open and close, flash lights, horn, cabin climate start and stop, target temperature, charge limit, charging schedule, seat heating and ventilation, steering wheel heater, manual refresh.
- **Live MQTT (opt-in):** connects on an AU account and pushes about every 30 seconds while the car is awake. Checked against the poll: doors, locks, windows, lights, tyre pressures, range, odometer (with tenths), state of charge, charge limit, remaining charge time, AC charging current, battery current, inside temperature, power status.
- **Speed:** 8.7, 40.2 and 21 km/h on one drive, 7.9 to 21 km/h on another, back to 0 when stopped.
- **Charging power:** about 10 kW and 4.7 kW on an AC wallbox; reads 0 for regenerative braking (stayed 0 through a whole drive on beta12).
- **Unplugging:** both live plug readings go to 0, and Charging status, cable and remaining time clear even though the poll still says charging. Still correct on the next drive.
- **Charge Complete only with a plug in (beta12):** the poll's "complete" with nothing plugged in now shows Not Charging.
- **Locks over live MQTT:** 0 = locked, 1 = unlocked. Unlocked on entry, auto-locked once moving, unlocked and locked again on exit.
- **Location tracker:** follows the car on a drive with live MQTT on. One-off jumps of about 74 km are held back, and a drive home switched Away to Home with no jumps.
- **GPS outage, 2026-12-14 to 2026-12-22:** the tracker went unknown at 15:19 on 14 December (Sydney time), when the car began sending `0,0` with no satellites, and came back by itself at 08:46 on 22 December, on beta12, with 7 to 10 satellites. It then followed two trips with no extra Home / Away changes. The cause is not known.
- **Location check in diagnostics (beta13, 2026-12-22):** `location_check` now compares the live position with the one REST sent. On a parked AU S07 they were 0 m and 0 s apart (closest `as_is`, 7 decimals each), so both use plain degrees. Not yet compared while driving.
- **Overnight run (beta13, 2026-12-22 to 23):** about 12 hours with live MQTT on and no failed updates or live connection errors (177 connection cycles). In the last 8.7 hours, which the API log covers, the login token expired about every 56 minutes (10 times) and was renewed within about a second each time. The battery stayed at 90% while parked. Two drives (6.5 and 6.7 km) were followed, and the odometer never stepped back.
- **Parked refresh wakes the car for about four minutes:** in the same log, all 14 vehicle refreshes sent while the car was quiet were followed within 5 seconds by nearly four minutes of live pushes. The car also woke by itself at 06:10 and 08:11. The effect on the 12 V battery has not been measured.
- **Vehicle status (poll):** 1 (In use) on every drive over a week, 2 (Parked) otherwise. With live MQTT on, the poll's value rarely changes, because the vehicle refresh is skipped while pushes arrive (see the live row below).
- **Fewer cloud calls (beta11):** about 1 call a minute with the defaults.
- **No outside temperature:** the live `environmentalTemp` read 155 in every download on 2026-12-11 while a weather station at the same place went from 16 to 35 °C, so it isn't mapped from beta16.
- **No remote defrost:** the app has no defrost control, the feature list has no defrost entry, and the cloud rejects the command with `HW_1_1_01_001` (2026-12-11). Front defrost isn't created on the S07 from beta14.
- **2.0 endpoints on the AU cluster (beta27, 2026-12-14):** condition v2 works, with 451 signals of which 88 had values, nearly all ones the poll or live pushes already give; the `fetchType` variant returns the same. Feature list v1 and the OTA latest-version check work, and departure plans v1 works but is empty. Feature list v2 is a 404; app feature config, departure plans v2, car detail, vehicle model and car setting return `COMMON_1_1_01_005`; charge plans and messages fail. Every `/user-apigw/` probe (vota OTA, smart trips, cloud profile, health check, strategy list, OTA command result) is refused with `APIGW_-1_7_01_004 invalided token`. The tuid-keyed ones get past the token check: `condition/latest` returns a system error and `getStrategy` asks for a `strategyCode`.
- **MQTT `properties/get` (beta27, beta12):** the car answers `get/res` within about a second with no signals. In beta27 a full 54-signal `properties/report` followed about 11 seconds later, but on 2026-12-18 (beta12, car awake) nothing followed within 18 seconds. The beta27 report was most likely the car's regular 30-second push, not a reply. See TODO.md for the test that settles it.
- **Climate signals arrive in bursts:** the 30-second live pushes carry the same 54 signals and no climate ones. Fan, set temperature, defrost, battery current and remaining time come in a burst right after any vehicle refresh or remote command, then the car pushes for about 4 minutes. After that it only sends a keep-alive (`latestDate` and `connectStatus`) about every 4 minutes, ignored from beta17.

### Needs checking

| What | How to check | What we know so far |
| --- | --- | --- |
| Low beam, high beam, turn signals at night | Drive at dusk with live MQTT on, then download diagnostics | The live value is 3 (no reading) in daylight, so these show unknown |
| Fog lamps | Turn them on with live MQTT on | Never seen on |
| Bonnet and front boot | Open each with live MQTT on | Only seen closed |
| Boot (live) | Open and close the boot with live MQTT on | Live sends 3 while the poll says 0 (closed), so the live value isn't used yet |
| Rear door locks (live) | Lock and unlock with live MQTT on | Live sends 3; not used yet |
| DC fast charging | Charge at a DC charger with live MQTT on | Plug readings, charging status, charging current and charging power not seen on DC. Charging current should match the battery current, without the minus sign |
| Longer live connection | Turn the switch on for a night and a drive, then download diagnostics and compare with a night off | Look at `longest_session_seconds` (about 1800 if the broker allows it), `failures`, and that pushes keep coming about every 30 seconds while driving |
| Slower polling asleep | Leave the car parked over 10 minutes, then unlock it or switch it on | Values should update within a few seconds of the car waking. While asleep, polls should be 5 minutes apart in the API log |
| Parked refresh interval | Set it to 0 or a few hours for a night | The car shouldn't be woken by Home Assistant; the Vehicle data timestamp stays old until it wakes by itself |
| Windows (live) | Open one window with live MQTT on; its sensor should change within about 30 seconds | The sensors only followed the poll until the fix after beta13 |
| Charge Complete | Let a charge reach the charge limit while plugged in | Not yet seen at the limit with a plug in |
| Seat heating and ventilation, driver vs passenger | From beta19, set the driver's seat and check that seat is the one that runs | The driver command changed REST `leftFront` and live `driverSeatAirStatus`; the passenger command changed `rightFront` and `passengerSeatHeatStatus`. Which physical seat ran has not been checked |
| Steering wheel heating (live) | From beta19, turn it on and off from Home Assistant; the switch should follow within seconds | Live 1 is off and 2 is on: it read 2 two seconds after the on command |
| Seat heating and ventilation (live) | Turn them on from Home Assistant with live MQTT on, then download diagnostics | Live seats read 6 or 0 while the poll said off; not used |
| Vehicle status (live) | Turn on redacted API logging, drive, then check Vehicle status history | `carStatus` read 1 at the end of a drive and 2 just after power-on; may mean driving rather than car on |
| Waking from sleep (live) | With the car parked for over 30 minutes, switch it on or plug it in, then check how soon Vehicle status or Charging cable changes | The parked refresh now waits 30 minutes, so this relies on the car pushing as soon as it wakes. On 2026-12-23 power on came over live MQTT 29 minutes after the last refresh and about 15 seconds before the poll showed it. Longer sleeps and plugging in are not checked yet |
| Battery power (live) | Drive, then check the Battery power graph | A drive read about +43 to -46 kW at 374 V; the sign follows totalCurrent |
| Cabin fan level and climate mode (live) | Start and stop the climate from Home Assistant, one press each; drive with the A/C off | In remote climate the fan read 1 within 4 s of starting, ramped to 6, and read 0 one second after stopping. From beta19 climate follows it both ways, and climate commands wait for that state (tested in code only). `frontReqWindLevel` also read 5 then 7 after power-on and 0 at power-off on a drive. Not yet seen with the A/C off while driving. `airConditioningHairRatings` reads 7 and then 0 within seconds in the same burst, so it isn't the fan speed |
| Tyre pressure warnings | Only if one happens | Never seen on; warnings wait 60 seconds before turning on |
| Dashboard warning lights | Only if the car sends them | Not seen on an S07 yet |
| Live MQTT token lifetime | Leave live MQTT on for several days | Recovers when the login expires; how long the token lasts is unknown |
| Location jump source | Leave redacted API logging on for a day | Two jumps on 2026-12-11, each right after a vehicle refresh |
| MQTT commands | With remote commands on, call `deepal.send_test_mqtt_command` with the S05 lock shape (`Cnr_RR_ObjDrv`, `Door_Lock`, `{"MotCtrl": 1}` to lock) while the car is locked, first encrypted, then with **Encrypted** off; watch the car and the log | Never tried. The broker config lists `commands/req` and `commands/res`, and the car answers an encrypted `properties/get/req` with an empty `get/res`; whether a report follows as a reply is still open (see TODO.md) |
| Other regions | Any non-AU S07 with live MQTT on | The CA host for Latin America comes from Sunek0/ha-deepal-alternative and is untested; those for the Middle East, Saudi and CIS are unknown |

## Deepal S05 (`MQTT`)

Telemetry was used by upstream owners (Portugal, Israel). **Nothing in this fork has been checked on a real S05.**

### Needs checking

- Cabin humidity, steering wheel heater and front seat levels after the 2026-12-22 changes: compare each with the car, on and off.
- Every value in the S05 column of the README, with a diagnostics download.
- Charging status, cable and DC gun (the MQTT charging-state mapping).
- Wake and refresh.
- Lock and unlock, windows, boot (opt-in, needs the control PIN).
- Cabin climate, seat heating and ventilation, steering wheel heater (opt-in).
- Charging schedule, BEV (opt-in): the switch shows the same as the app, including a plan that charges until full. Switch it on and off and change a time, then check the app each time.
- Charging schedule, PHEV (opt-in, new after beta15): with the app's own schedule off, set the times in Home Assistant, switch it on, change a time, turn **Charging schedule until full** on and off, then switch the schedule off. The app should show one matching schedule each time. Then set one in the app: Home Assistant should show it as on and refuse to change it.
- Live MQTT session (opt-in).
- Location tracker.
- Dashboard warning lights (beta8). Airbag, ABS and power steering come from REST, read every 5 minutes while the car is on since beta16: check they appear after a drive and read off.
- Cabin fan level, Air recirculation, Sunroof position and Charge flap (beta16): compare each with the car. The sunroof is assumed to be a percentage and the flap to read 0 when closed. If the flap never appears, the car only sends 3 ("no reading").
- Charging schedule, BEV: switching it now waits up to 24 seconds for the car. Setting an end time on a schedule that charges until full should add the end in the app.

## Deepal E07 (`SDA-MQTT`)

Telemetry confirmed on an Australian E07. No remote controls.

### Needs checking

- Charging status: the mapping comes from one car charging at 7 kW. Needs a charge that finishes, and an unplug.
- Cable and DC gun connected, on AC and on DC. Since beta16 any code other than 0 or 1 counts as connected.
- Charge limit (beta16): compare it with the app.
- Tyre pressures, outside temperature and humidity (not mapped yet; a diagnostics download would show the raw signals).
- Vehicle data timestamp: from beta18 it moves only when the data changes. Check that it stays put while the car sleeps.
- MQTT: press **Test MQTT listen** (diagnostic) with the car awake, ideally while it charges or just after a remote action in the app, then download diagnostics. `sda_mqtt_probe` shows whether the broker accepted the login, which topics it lists and what arrived in two minutes, by structure only.

## Other models

SL03, L07 and others are untested. The integration picks its behaviour from the `protocolType` the car reports, so a diagnostics download from any other model is welcome.
