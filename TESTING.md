# Testing

What has been checked on a real car, and what still needs checking. If you can check anything in the **Needs checking** lists, a **Download diagnostics** file (with **Enable redacted API logging** on in **Configure**) is the most useful thing to send. See [Diagnostics](docs/diagnostics.md).

The automated tests (`pytest`) cover parsing, merging and every fix in the changelog, but they can only use values a real car has already sent. This page is about the real cars.

Last updated for 0.5.1-beta18 (2026-12-24).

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
- **Vehicle status (poll):** 1 (In use) on every drive over a week, 2 (Parked) otherwise. With live MQTT on, the poll's value rarely changes, because the vehicle refresh is skipped while pushes arrive.
- **Vehicle status means driving, not switched on:** on all 57 drives from 15 to 24 December, In use came with the first movement or in a live report before it, 17 seconds to about 4 minutes after Power status went on.
- **Position lamps blink at power on:** on and off about three times in the first 6 seconds. After beta18 the Position lamp sensor keeps its last reading for the first 10 seconds.
- **Fewer cloud calls (beta11):** about 1 call a minute with the defaults.
- **No outside temperature:** the live `environmentalTemp` read 155 in every download on 2026-12-11 while a weather station at the same place went from 16 to 35 °C, so it isn't mapped from beta16.
- **No remote defrost:** the app has no defrost control, the feature list has no defrost entry, and the cloud rejects both `defrost` (2026-12-11) and the 2.0 app's `FRONT_DEFROST` (2026-12-24) with `HW_1_1_01_001`. Front defrost isn't created on the S07 from beta14.
- **2.0 endpoints on the AU cluster (beta27, 2026-12-14):** condition v2 works, with 451 signals of which 88 had values, nearly all ones the poll or live pushes already give; the `fetchType` variant returns the same. Feature list v1 and the OTA latest-version check work, and departure plans v1 works but is empty. Feature list v2 is a 404; app feature config, departure plans v2, car detail, vehicle model and car setting return `COMMON_1_1_01_005`; charge plans and messages fail. Every `/user-apigw/` probe (vota OTA, smart trips, cloud profile, health check, strategy list, OTA command result) is refused with `APIGW_-1_7_01_004 invalided token`. The tuid-keyed ones get past the token check: `condition/latest` returns a system error and `getStrategy` asks for a `strategyCode`.
- **MQTT `properties/get` does not make the car report (settled 2026-12-24, beta18):** on an awake car, a request sent 4 seconds after a regular push got an empty `get/res` after 0.63 s, and no report followed before the next push was due. beta12 gave the same result on 2026-12-18. The full report seen 11 seconds after a request in beta27 was the regular 30-second push.
- **Climate signals arrive in bursts:** the 30-second live pushes carry the same 54 signals and no climate ones. Fan, set temperature, defrost, battery current and remaining time come in a burst right after any vehicle refresh or remote command, then the car pushes for about 4 minutes. After that it only sends a keep-alive (`latestDate` and `connectStatus`) about every 4 minutes, ignored from beta17.
- **Controls from Home Assistant (0.5.1-beta18, 2026-12-24):** on a parked AU S07 with live MQTT on, `climate.turn_on` and `climate.turn_off`, a target set while off (the climate stayed off, then started with it), heating and ventilation on both front seats, steering wheel heating and the charge limit all worked, each confirmed by the car's own reading. No failed updates or live connection errors.
- **Whole-degree climate targets:** 23.5 was reported back as 23 and 20.5 as 20, so the target moves in 1 °C steps after beta18.
- **Live seat signals:** `driverSeatHeatStatus`, `driverSeatAirStatus` and `passengerSeatHeatStatus`, `passengerSeatAirStatus` each follow their own Home Assistant control. 1 to 3 is the level (heating seen at 1, 2 and 3, ventilation at 1 and 3) and 6 is off. All four read 0 for a moment as the climate started with the seats off. Used for the seat entities after beta18.
- **Charge Complete at the limit (2026-12-22):** the battery reached its 90% limit at 14:00, the status went from Charging to Charge Complete at 14:07 with the cable in, and to Not Charging when it was unplugged 47 seconds later.
- **`energytrunk` is the rear boot:** all 9 times the poll showed the rear boot open (18 and 24 December), `energytrunk` had gone on at the same time or up to a minute earlier, and off before it. The field's own name (电动行李箱状态) means powered boot status. Up to beta18 it was shown as **Front boot**. After beta18 it feeds **Boot**, and Front boot is removed.
- **Sleep (night of 2026-12-23 to 24):** polls were 5 minutes apart while the car slept, and the normal interval came back within a second of it waking. Home Assistant woke it about every 31 minutes, the default parked refresh. The battery stayed at 86% all night. With Longer live connection off there were about 260 connections in 17.7 hours, 242 seconds each, and no failures.
- **Longer live connection, parked (0.5.1-beta19, night of 2026-12-24 to 25):** 20 connections in 10 hours, each 1803 to 1806 seconds, and no failures, so the broker allows 30 minutes. The car was awake from 03:36 to 04:38 and pushes kept coming about every 30 seconds, across two reconnects, with one push missed at the first. The battery stayed at 84%. The car does this for about an hour on some mornings with the switch off too (20, 21 and 22 December). Not tried on a drive yet.
- **Drives (2026-12-17 to 24):** about 30 drives had live speed and Battery power, from about -49 kW (regen) to +51 kW. From 22 December, when GPS came back, the tracker changed between Home and Away once per trip with no extra flips.

### Needs checking

| What | How to check | What we know so far |
| --- | --- | --- |
| Low beam, high beam, turn signals at night | Drive at dusk with live MQTT on, then download diagnostics | The live value is 3 (no reading) in daylight, so these show unknown |
| Fog lamps | Turn them on with live MQTT on | Never seen on |
| Bonnet | Open it with live MQTT on | Only seen closed |
| Boot (live) | On a version after beta18 with live MQTT on, open and close the rear boot and watch **Boot**. Then open only the bonnet (the frunk is under it) | Not yet run on the car. Boot should change within seconds and stay off for the bonnet |
| Seats (live) | On a version after beta18, change a seat level in the car, not from Home Assistant | The seat entity should follow within a second or two, and not jump back at the next poll |
| Position lamp at power on | On a version after beta18, switch the car on in daylight | Position lamp should not flick on and off in its history |
| Rear door locks (live) | Lock and unlock with live MQTT on | Live sends 3; not used yet |
| DC fast charging | Charge at a DC charger with live MQTT on | Plug readings, charging status, charging current and charging power not seen on DC. Charging current should match the battery current, without the minus sign |
| Longer live connection | Turn the switch on for a drive of more than 30 minutes, then download diagnostics (a parked night passed, see above) | Look at `failures`, and that pushes keep coming about every 30 seconds while driving |
| Parked refresh interval | Set it to 0 or a few hours for a night | The car shouldn't be woken by Home Assistant; the Vehicle data timestamp stays old until it wakes by itself |
| Windows (live) | Open one window with live MQTT on; its sensor should change within about 30 seconds | The sensors only followed the poll until the fix after beta13 |
| Seat heating and ventilation, driver vs passenger | From beta19, set the driver's seat and check that seat is the one that runs | The driver command changed REST `leftFront` and live `driverSeatAirStatus`; the passenger command changed `rightFront` and `passengerSeatHeatStatus`. Which physical seat ran has not been checked |
| Steering wheel heating (live) | From beta19, turn it on and off from Home Assistant; the switch should follow within seconds | Live 1 is off and 2 is on: it read 2 two seconds after the on command |
| Waking from sleep (live) | Plug the car in after it has been parked for over 30 minutes, then check how soon Charging cable changes | Power on and opening the boot showed within about a second of the car waking (2026-12-24). Plugging in is not checked. With the default refresh the car is woken every 30 minutes or so, so longer sleeps are not checked either |
| Cabin fan level and climate mode (live) | Start and stop the climate from Home Assistant, one press each; drive with the A/C off | In remote climate the fan read 1 within 4 s of starting, ramped to 6, and read 0 one second after stopping. From beta19 climate follows it both ways, and climate commands wait for that state (tested in code only). `frontReqWindLevel` also read 5 then 7 after power-on and 0 at power-off on a drive. Not yet seen with the A/C off while driving. `airConditioningHairRatings` reads 7 and then 0 within seconds in the same burst, so it isn't the fan speed |
| Tyre pressure warnings | Only if one happens | Never seen on; warnings wait 60 seconds before turning on |
| Dashboard warning lights | Only if the car sends them | Not seen on an S07 yet |
| Live MQTT token lifetime | Leave live MQTT on for several days | Recovers when the login expires; how long the token lasts is unknown |
| Location jump source | Leave redacted API logging on for a day | Two jumps on 2026-12-11, each right after a vehicle refresh |
| MQTT commands | With remote commands on, call `deepal.send_test_mqtt_command` with the S05 lock shape (`Cnr_RR_ObjDrv`, `Door_Lock`, `{"MotCtrl": 1}` to lock) while the car is locked, first encrypted, then with **Encrypted** off; watch the car and the log | Never tried. The broker config lists `commands/req` and `commands/res`, and the car answers an encrypted `properties/get/req` with an empty `get/res`, with no report after it (settled 2026-12-24) |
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
- Charging schedule, PHEV (opt-in, new in beta16): with the app's own schedule off, set the times in Home Assistant, switch it on, change a time, turn **Charging schedule until full** on and off, then switch the schedule off. The app should show one matching schedule each time. Then set one in the app: Home Assistant should show it as on and refuse to change it.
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
