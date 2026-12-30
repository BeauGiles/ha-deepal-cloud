# Changelog

All notable changes to this fork are documented here. Dates are in `YYYY-MM-DD`.

## [Unreleased]

## [0.5.2] - 2026-12-31

### Fixed

- **S07: Battery power and Battery current go to 0 when an AC charge finishes.** The car's report at the end of a charge still carried the charge's last battery current, so a finished charge read -5.8 kW and -14.5 A for 83 seconds. Charging power and Charging current were already right. Checked against that car's recording, not yet on the car itself.

### Documentation

- **S07: Parked address and `parked_since` are confirmed on a car.** Over two days it showed the zone at home and the street elsewhere, and `parked_since` was blank while driving, set at switching off, and unchanged by switching on without driving or by reloading. Still not tried on an S05.

## [0.5.1] - 2026-12-31

Everything from the 0.5.1 betas (beta1 to beta26) since 0.5.0, in one place. The biggest changes are live MQTT on by default for the S07, a Parked address sensor, more reliable charging readings and many S05 fixes. The beta entries below have the full detail.

### Upgrading from 0.5.0

- **S07: live MQTT is now on by default.** If you unticked **Keep a live MQTT connection** before, it stays off.
- **S07: controls only appear once remote commands are enabled with the control PIN.** With remote commands off, the lock, numbers, control switches, times and control buttons are removed, and Cabin climate is read-only.
- **S07, right-hand drive: the front left and front right door and window sensors were on the wrong sides.** Check any automation or dashboard that uses them.
- **Removed:** the S07 Front boot sensor (use **Boot**), the Front defrost switch and the Test MQTT condition request button.
- **Charging status reads Paused, Waiting or Charge Complete from the car's own flag** (S07 live, S05). An automation that waits for Charge Complete no longer fires on a solar pause.
- **S07: Charging shows about 30 seconds after the car first reports it,** so short blips at the charge limit don't show.
- **Changing the temperature no longer turns the air conditioning on.** The target is used at the next turn-on.
- **"AC charging current" is now "AC charging current (all phases)".** The entity ID is the same.

### Added

- **S05 and S07: Parked address sensor, off by default,** with a `parked_since` attribute. Turn on **Look up parked address** under **Configure**. Outside your zones, the parked position is sent to OpenStreetMap to find the address. See [Parked address](docs/location.md#parked-address).
- **Charge finish time** sensor.
- **S07: Awake** (diagnostic), on while the car is sending live data.
- **S07: Parked refresh interval** under **Configure**, and a **Longer live connection** switch (trial).
- **More than one car on an account** can be set up. Not tested on an account with two cars.
- **S05:** Cabin fan level, Air recirculation, Sunroof position and Charge flap (beta), Distance yesterday, Trip distance and Key fob battery (unverified), car events (`deepal_car_event`), and charging schedule control on the PHEV.
- **PHEV and EREV fuel readings over REST,** and a Fuel tank capacity sensor. Not yet checked on a car.
- **E07: Charge limit** sensor.
- **Changan Connect account login** (experimental).
- **Controls follow the car's feature list,** so only what the car offers is created.

### Changed

- **S07: far less polling while the car sleeps,** every 15 minutes when live MQTT is working.
- **S07: Boot and seat heating and ventilation update live.**
- **Values are kept across a Home Assistant restart** while the car sleeps.
- **A deleted sensor stays away** until the car reports it.
- **Up to eight commands can wait their turn,** up from four.

### Fixed

- **S07: the 60-second poll keeps running while live MQTT is on.**
- **S07: charging shows sooner when it starts, and stops as soon as it ends,** including with the cable still in.
- **S07: Charging, Charging cable and Position lamp no longer flicker.**
- **S07: Battery power and Battery current go to 0 after parking.**
- **S07: opening a door no longer shows its window as open.**
- **The odometer and tyre pressures no longer step back** between live and polled readings.
- **Remote commands are never sent twice by themselves,** and a refused command is no longer reported as done.
- **No more needless "sign in again"** after a server or network error.
- **S05: REST fallback** when the car doesn't answer over MQTT, plus fixes to charging schedules, charging state, seats, steering wheel heater, humidity and cabin temperature.
- **E07:** DC charging shows as DC, and missing door and cable readings show as unknown.

## [0.5.1-beta26] - 2026-12-29

### Added

- **S05 and S07: Parked address has a `parked_since` attribute**, the time the car was switched off after its last drive. It is kept after a restart. Switching the car on without driving doesn't change it. Blank until the first drive after updating. See [Parked address](docs/location.md#parked-address). Not yet tried on a car.

## [0.5.1-beta25] - 2026-12-29

### Added

- **S05 and S07: a Parked address sensor, off by default.** It shows the Home Assistant zone or street address where the car was last parked. Turn on **Look up parked address** under **Configure**; it needs **Vehicle location** on. Outside your zones, the parked position is sent to OpenStreetMap to find the address, normally once each time the car parks. Nothing is sent while driving or inside a zone. See [Parked address](docs/location.md#parked-address). Not yet tried on a car.

## [0.5.1-beta24] - 2026-12-29

### Fixed

- **S05: Cabin temperature no longer shows 87.5 °C when the car has no reading.** It now shows as unknown. Reported on another integration ([Sunek0/ha-deepal-alternative#16](https://github.com/Sunek0/ha-deepal-alternative/issues/16)). Not yet tried on a car.
- **S07: Battery power and Battery current now go to 0 within about 30 seconds of switching off.** The beta23 fix missed most stops, because the live connection kept the drive's last current: on a car it took 2 and 21 minutes. Checked against that car's recording, not yet on the car itself.

## [0.5.1-beta23] - 2026-12-29

### Fixed

- **S07: Battery power and Battery current no longer stick at their last driving value after parking.** Once switched off, the car often stops sending the current, so the last one stayed (1.1 kW and 3 A on a parked car). Both now go to 0 when that happens. Not yet tried on a car.

### Changed

- **A deleted sensor stays away until the car reports it.** The integration kept its own list and brought deleted sensors and binary sensors back at the next start, even with nothing to show. Now one comes back only when the car sends a real value. Nothing is removed by updating.
- **S07: a sleeping car is polled every 15 minutes instead of 5.** In a night's recording, none of the polls made while it slept brought anything new. The first live update from the car, or a dropped live connection, still brings normal polling back straight away.

## [0.5.1-beta22] - 2026-12-28

### Fixed

- **S07: Charging no longer flicks on for a moment at the charge limit.** The car reports charging for a fraction of a second to 20 seconds at a time, so it now has to report it for 30 seconds before Charging and Charging status show it. A real charge shows about 30 seconds later than before. Charging still stops straight away. Not yet tried on a car.
- **Values are no longer lost when Home Assistant restarts while the car sleeps.** Battery, range, odometer, temperatures, climate, seat and steering wheel heating, tyre pressures, fuel, charge limit, charging schedule and dashboard warning lights are saved, and fill any gap in the car's first report until it sends them again. Doors, windows, locks, lamps, charging, speed and location are not saved. Idea from [manuelem1984/dec_deepal](https://github.com/manuelem1984/dec_deepal) (MIT). Not yet tried on a car.

## [0.5.1-beta21] - 2026-12-25

### Fixed

- **S07: Charging cable no longer drops out for a moment when the charger starts again.** The car briefly reports no cable, which happened 17 times in one day on a car sitting at its charge limit. The cable now has to be out for 5 seconds before Charging cable, DC charge gun and Charging type show it. Charging still stops straight away.

## [0.5.1-beta20] - 2026-12-25

### Added

- **More than one car on an account can be set up.** Setup asks which car to add, and skips cars that are already in Home Assistant. It used to always pick the first. Not tested on an account with two cars.
- **Spanish, Italian, Dutch and Portuguese: Cabin climate mode and Charging type show translated states.** Entity names stay in English on purpose, so entity IDs are the same in every language.

### Changed

- The diagnostic checks, errors and MQTT packet code have their own files instead of being part of `api.py`. Nothing works differently.
- **Documentation:** new pages for the [S07 REST API](docs/s07-api.md) and [development](docs/development.md), all six services listed in [Entities and services](docs/entities.md#services), and shorter [testing](TESTING.md) and [to do](TODO.md) pages. The example automations use the entity IDs a new install gets, and the lost connection and Live Activity examples now work.

### Fixed

- **No more needless "sign in again".** When the login expired and was renewed, an ordinary server error on the next read still asked you to sign in.
- **S07: a dropped live connection counts as working again soon after it reconnects.** With Longer live connection on it could take 30 minutes, during which Awake could show unknown and slower parked polling stayed off.
- **S07: an old speed or battery power no longer comes back** when the car wakes after going quiet during a long live connection.
- **Changing the temperature no longer starts the climate while its state is unknown.** It is kept for the next start, as it already was while off.
- **The target temperature no longer sticks after a restart.** Only a target you chose while the climate was off is kept; otherwise the car's own shows.
- **A new car picture is no longer missed** when its address changes during a download.
- **Location QR code: a network or server problem says so** instead of looking like a failed login or a bad code.
- **Signing in again no longer logs a Home Assistant warning** about how the integration reloads.
- **S07: tyre pressures and the odometer no longer swap between two versions of the same reading.** Live data has decimals (244.394 kPa) and the poll cuts them off (244), so the history filled with changes that weren't real. The decimals are now kept until the reading changes.

## [0.5.1-beta19] - 2026-12-24

### Changed

- **S07: Cabin climate's target moves in whole degrees.** The car drops the half: 23.5 °C came back as 23 °C.
- **S07: Boot updates live.** With live MQTT on, it changes as soon as the car reports it instead of at the next poll.
- **S07: seat heating and ventilation update live.** They used to wait for the next poll.
- **Up to eight commands can wait their turn**, up from four, so a scene can set the climate, seats and steering wheel together.

### Removed

- **S07: the Front boot sensor.** It was showing the rear boot, which **Boot** now covers. Anything that used Front boot should use Boot instead.
- **The Front defrost switch.** Changan's cloud refuses both known versions of the command on an S07, and no car is known to accept it. The S07 has not had the switch since 0.4.7-beta14.
- **S07: the Test MQTT condition request button.** The car answers the request with nothing, so there is nothing left to test.

### Fixed

- **The target temperature no longer jumps back for a few seconds when the climate starts.** The car's old target showed until it answered.
- **S07: Position lamp no longer flicks on and off when the car is switched on.** The car blinks the lamps as it starts, so the sensor waits 10 seconds.

## [0.5.1-beta18] - 2026-12-24

### Added

- **Charge finish time.** The clock time the car expects the charge to end, worked out from Remaining charge time. It only moves when the estimate is out by 3 minutes or more, and is unknown when the car isn't charging or has no estimate.
- **S07: Awake (diagnostic).** On while the car is sending live data, off at the first poll after 2 minutes without any. Needs live MQTT.

### Changed

- **S07: setup is faster.** The first poll no longer waits for the car to answer a refresh, which could take up to 30 seconds. The car is asked just after setup instead. The firmware details are also read together instead of one after the other.
- **Download diagnostics is quicker:** the extra checks run four at a time.
- **Live MQTT:** the TLS certificates are loaded once instead of at every reconnect.

### Fixed

- **`climate.turn_on` and `climate.turn_off` work on Cabin climate.** Home Assistant refused them because the entity didn't say it supports on and off. Setting the HVAC mode already worked.
- **A temperature chosen while the climate is off is kept if turning it on fails.** It went back to the car's own target.
- **Two parts of the integration can no longer renew the login at the same time,** which could send a refresh token that had just been used.
- **A renewed `cacToken` is saved,** so a restart doesn't go back to the old one. Australian accounts aren't sent one.

## [0.5.1-beta17] - 2026-12-24

### Fixed

- **S07: the front door and window sensors are on the correct side in right-hand-drive cars.** The car lists the driver's side first, which was read as the left. The windows were always swapped, and the doors swapped whenever the poll was newer than the live data. If an automation or dashboard uses a front left or front right sensor, check that it still names the side you want.
- **S07: opening a door no longer shows its window as open.** The glass drops slightly as a door opens, so each window keeps its last reading until its door has been shut for 15 seconds.

## [0.5.1-beta16] - 2026-12-23

### Added

- **E07: Charge limit sensor.** The S07 has it too while remote commands are off.
- **S05: Cabin fan level, Air recirculation, Sunroof position and Charge flap (beta).** The integration already read these but didn't show them. Each appears once the car reports a real value. Not yet checked on a real S05.
- **S05 PHEV: charging schedule control,** with remote commands on. The **Charging schedule** switch, the start and end times and `deepal.set_charge_window` now work on the plug-in hybrid, and a new **Charging schedule until full** switch leaves out the end time. The car won't edit a schedule, so a new one is added first and the old one is deleted once the car lists the new one. A schedule set in the Deepal app or on the car can't be changed from Home Assistant while it's on, and you're told to switch it off there. How the car behaves was worked out by Sunek0/ha-deepal-alternative. Not yet checked on a real S05.

### Changed

- **S07: controls only appear once remote commands are enabled with the control PIN,** as on the S05. Until then the lock, numbers, control switches, times and control buttons aren't created, and Cabin climate is read-only. If remote commands are off, those entities are removed when you update, so check any automation or dashboard that uses them. With remote commands on, nothing changes.

### Fixed

- **S07: Firmware update is no longer missing for hours.** If part of the firmware details failed to load, the gap was kept for 6 hours; it's now read again after 10 minutes. If they all failed at startup, the entity needed a reload; it's now added as soon as they load.
- **The door lock no longer shows unlocked when a front door's reading is missing.** It's unknown instead, unless the other door is unlocked.
- **S05: the front seat readings no longer go unknown after a live update.**
- **S05: Refresh vehicle data no longer hides the charging schedule** or shows a finished charge as charging when it wakes the car.
- **S05: one failed read after a command no longer hides the charging schedule.** The last one is kept.
- **S05: an end time set on a schedule that charges until full now takes effect.** It was sent with the end switched off.
- **S05: switching the charging schedule waits up to 24 seconds for the car** before reporting that it didn't change.
- **S05: the airbag, ABS and power steering lights work over MQTT.** Only REST has them, so it's read every 5 minutes while the car is on.
- **S05: a damaged MQTT message no longer fails the update.** It's skipped.
- **E07: DC charging shows as DC,** with DC charge gun on. It could show as AC.
- **E07: Charging cable is unknown when the car sends no plug signal,** instead of off.
- **S05: the Charging schedule switch follows the car's own on/off setting.** A schedule with no end time, which charges until full, always showed as off. Switching one on from Home Assistant also gave it a midnight end. On the S07 the switch now also shows on if the car reports the schedule as on; otherwise nothing changes there.
- **S05: a schedule change shows within a few minutes.** Since beta15, the plan was read once straight after a command, often before the car had applied it, and then not again for up to an hour. It's now read at every poll for 3 minutes.

## [0.5.1-beta15] - 2026-12-23

### Added

- **S07: Longer live connection (trial).** A new switch on the car's device page, off by default, that keeps each live MQTT connection open for 30 minutes instead of 4. That should mean about 4 sign-in calls an hour instead of about 12, and fewer gaps. It applies within a few seconds, without a reload, and turning it off goes back to 4 minutes the same way. Its attributes show how long connections last and how many failed, so on can be compared with off. A connection that stops answering is dropped and replaced after about 100 seconds.
- **S07: Parked refresh interval,** under **Configure**. Choose how long to wait between vehicle refreshes while the car is parked, off and unplugged (default 30 minutes), or 0 to turn them off. Each one wakes the car for about four minutes.

### Changed

- **S07: a sleeping car is polled every 5 minutes instead of every minute,** when live MQTT is on and working. The first live push, or a failed live connection, brings the normal interval back and polls straight away. A longer **Status poll interval** is kept.
- **S05: the charging plan is read once an hour instead of at every poll,** and again after any command or **Refresh vehicle data**. A schedule changed in the Deepal app can take up to an hour to show; press **Refresh vehicle data** to see it sooner.
- **Internal tidy-up:** the MQTT connect and login steps, the login pages and the four services now share their code. Nothing should behave differently.

### Fixed

- **S05: the charging schedule no longer goes unknown after a live update** until the next poll.

## [0.5.1-beta14] - 2026-12-23

### Fixed

- **A refused command is no longer reported as done.** For the horn, lights, charge limit and charging schedule, any new vehicle data ended the wait before the car's answer was checked, and on the S07 an old REST reading could count as new. These commands now wait for the car's answer, so they can take a little longer to finish.
- **S07: Charging current no longer reads 0 A on a DC charger.** It's worked out from the battery current there, which is negative while charging. Not yet checked at a DC charger.
- **Changing a charging schedule time keeps the schedule's switches as they were.** With only the start or only the end switched on, changing a time switched both off.
- **The control PIN can be cleared.** Emptying the field under **Configure** brought the old PIN back.
- **A live message that arrives in two parts no longer garbles the ones after it.** If the 5-second check fell between the parts, the rest of that connection could be misread.
- **S07: the window sensors follow live MQTT.** The live window positions arrived, but the sensors and buttons waited for the REST poll.
- **A web page instead of data from Deepal, such as during maintenance, counts as a normal failed update** instead of an unexpected error.
- **S05: a car that doesn't answer over MQTT falls back to REST.** Timeouts and dropped connections made the whole update fail. **Refresh vehicle data** can still wake the car, and if it sends only part of its data before going quiet, that part is used.
- **S05: a command no longer waits up to four minutes for the live connection** when a poll finishes just before it.
- **E07: doors, boot and bonnet are unknown when the car sends no reading,** instead of closed.

## [0.5.1-beta13] - 2026-12-22

### Fixed

- **Test MQTT condition request (S07): the end of the listen is no longer reported as an error.** When the car answered and then sent nothing more before the 18-second listen ended, the result read "error" with `TimeoutError`. It now reads **empty reply, no report** (the S07's usual answer), **reply** or **no reply**. A timeout while connecting or logging in, before the request is sent, is still an error.
- **S07: the location check in the diagnostics download compares the right positions again.** Since live pushes started moving the tracker, `location_check` compared the live position with itself, so it always read 0 m. It now uses the position REST sent. The GPS time difference also works with the text times the car sends (it was always empty), and is now `gps_time_difference_s`, in seconds.
- **S07: an unplugged car stays unplugged after a restart.** REST can keep saying "charging" long after the cable is out. The live "nothing plugged in" already overruled that, but a Home Assistant restart forgot it, so the old charge could come back until the car next woke. It's now saved, and ends when the car reports a cable or REST's charge data changes. From Sunek0/ha-deepal-alternative v1.10.0.
- **S05: Cabin humidity is worked out from absolute humidity.** The car sends tenths of g/m³, not a percentage, so readings jumped between values such as 97 % and 11.8 %. The percentage now comes from that and the cabin temperature, over MQTT and REST. Real S05 readings in Sunek0/ha-deepal-alternative and manuelem1984/dec_deepal settle the question left open in beta7. The `if_absolute_g_m3_percent` attribute is replaced by `absolute_humidity_g_m3`. The S07 sends a percentage and is unchanged.
- **S05: the steering wheel heater no longer reads on while it's off.** Over MQTT 2 is on, and 1 and 0 are off.
- **S05: a seat that is off no longer reads as level 6.** Over MQTT 6 means off.
- **S07: the Steering wheel heater sensor shows On.** It read Off even with the heater on, because the S07 sends no heat level. The switch was right. On both cars the sensor now reads On or Off.
- **Latin America: MQTT login uses the region's own host** (`m.mx.changanauto.link`) instead of the European one, as Sunek0/ha-deepal-alternative does. Not tested on a real account.

## [0.5.1-beta12] - 2026-12-18

### Fixed

- **The odometer no longer steps back after a restart.** The decimal from live MQTT was forgotten on a restart, so the first REST poll's whole kilometre (18540.7 to 18540) was recorded as a reset of a total-increasing sensor and logged a warning. The last reading is now restored and held within the same kilometre.
- **S07: Charging status now says why a plugged-in car isn't charging.** With live MQTT it reads **Paused**, **Waiting** or **Charge Complete** from the car's own charging flag, instead of the REST value, which read Charge Complete at every solar pause. The flag's values follow the Deepal-platform labels in Sunek0/ha-mazda-6e-cx6e (0 not charging, 1 charging, 2 completed, 3 paused, 4 waiting); 3 is confirmed on an AU S07, 2 and 4 not yet. All of them read as not charging. An automation that waits for Charge Complete no longer fires on a solar pause.
- **S05: Charging status shows Paused and Waiting too.** `ChrgSts` 5 (charge stopped with the cable in, seen with the wallbox switched off) reads **Paused**, and 8 (waiting for the charge schedule) reads **Waiting**, instead of Not Charging. The E07 is unchanged: its charging field has only shown idle and charging so far.
- **Remote commands are never sent twice by themselves.** A timeout or dropped connection used to resend a signed command (lock, windows, boot, climate, lights, horn), which could honk twice. Now the command is tried once and reported as "may or may not have run"; its result check shows what the car did. Found by Sunek0/ha-mazda-6e-cx6e.
- **A cabin temperature chosen while the climate is off survives a restart.** It's still sent with the next turn-on.
- **S07: a charge that stops now shows as Not charging straight away.** At the moment a charge stops, the car's live charging flag reads 3 (then 0 a little later), which wasn't recognised, so Charging stayed on until the next REST poll, up to a minute later. Seen at every pause of a throttled AC charge and when unplugging.

## [0.5.1-beta11] - 2026-12-17

### Fixed

- **S07: the 60-second REST poll now keeps running while live MQTT is on.** Each live push restarted Home Assistant's poll timer, and the car pushes every 30 seconds, so REST was never polled while the car was awake: no condition poll for 10 minutes or more during a charge. REST-only values (charge limit, schedule, tyre pressures, seat and climate states) only updated once the car went to sleep, and this caused most of the "REST lag" seen at the start of a charge. Live pushes now update the entities without moving the next poll.

## [0.5.1-beta10] - 2026-12-17

### Changed

- **Live MQTT is now on by default for every S07,** including existing installs that never changed the setting. Without it an S07 only has REST, which lagged about 15 minutes at the start of a charge, and has no charging power, battery power, speed or live warning lights. If you unticked **Keep a live MQTT connection** before, it stays off. The S05 stays opt-in; the E07 doesn't support it.
- **README:** the supported vehicles table now lists each car's protocol (`TLV`, `MQTT`, `SDA-MQTT`).

## [0.5.1-beta9] - 2026-12-17

### Added

- **Fuel readings over REST for a PHEV or range extender (EREV).** The REST request now asks for the car's fuel data, as Sunek0/ha-deepal-alternative does. Fuel level, Fuel volume and Fuel range now also come from REST, which is the S07's main source and the S05's fallback, and a new **Fuel tank capacity** diagnostic sensor reads the tank size. Range prefers the WLTP figure. Every car is asked: a BEV sends no fuel back (or only zeros), and no fuel entities are created without a real reading, so an S07 or S05 BEV sees no change. Not yet checked on a PHEV or EREV: a diagnostics download from one would confirm it.

### Fixed

- **A network or server failure while renewing the session no longer asks you to sign in again.** Only a rejected login does; anything else is retried at the next poll. Found by Sunek0/ha-deepal-alternative.
- **README and TODO updated** for the fuel sensors, the larger diagnostics capture and what still needs checking on a real car.
- **Download diagnostics keeps the last 2000 REST and MQTT exchanges, up from 300.** That's roughly 4 hours of charging or driving (300 covered about 40 minutes), so a download taken a while after something happened still includes it. The file is about 2 MB.
- **Removing the integration now deletes its saved lists of reported entities** instead of leaving them in Home Assistant's storage.
- **S05 PHEV: a 400 A charging-current glitch is dropped.** The S05 PHEV has published 400 A while charging at about 17 A; its real peak is about 200 A. PHEV readings above 250 A are now unknown. The S05 BEV keeps its 600 A limit. Found by Sunek0/ha-deepal-alternative.
- **S05: "not charging" (`ChrgSts 0`) now always means unplugged.** The raw cable field can stay at a stale "connected" after unplugging (for 25+ minutes of driving on a BEV and hours on a PHEV), which left Charging cable unknown or plugged in. Found by Sunek0/ha-deepal-alternative.
- **S05: a charging schedule shorter than 30 minutes is refused before anything is sent.** The official S05 app refuses one, but the cloud accepted it. Applies to the Charging schedule switch, its start and end times, and `deepal.set_charge_window`. Found by Sunek0/ha-deepal-alternative.
- **S05: switching the charging schedule on or off is only reported as done once the car shows it.** The S05's reply only means the command reached the car's broker; if the refresh after it still shows the old state, Home Assistant now says so instead of reporting success. Found by Sunek0/ha-deepal-alternative.
- **S05: a car waiting for its charging schedule shows as plugged in, not charging.** The S05 reports state 8 (AC cable in, waiting for the schedule), which was read as unknown, in both the live data and the REST fallback. Found by Sunek0/ha-deepal-alternative.

## [0.5.1-beta8] - 2026-12-17

### Changed

- **Remaining charge time (H:MM) is off by default for new installs.** It is a text copy of Remaining charge time, so Home Assistant logged every minute of the countdown in the logbook. Existing installs keep it; disable it under the entity's settings to stop the logbook entries.
- **Changing the temperature no longer turns the air conditioning on.** While the climate is off, the new target is kept and sent with the next turn-on. Idea from Sunek0/ha-deepal-alternative.
- **"AC charging current" is now "AC charging current (all phases)".** On a three-phase charger the car reports the current summed over all phases, not per phase. An AU S07 on an 11 kW wallbox read 43.5 A (about 14.5 A a phase) while the battery took 9.9 kW. The value is unchanged, and so is the entity id; only the name says what it measures. On a single-phase charger the total is the phase current.

### Fixed

- **S07: charging shows as soon as it starts.** The S07's REST data can lag a charge by a quarter of an hour: on an 11 kW AC charge it still said "not charging" 15 minutes after the live data showed 44 A flowing, so Charging, Charging status, Charging current and Charging power all read idle until then. The live connection's charging flag (`batteryChargeStatus`) now sets the charging status while a charging gun is connected, and holds over REST while live reports are fresh. Needs Live MQTT on.
- **S07: a charge that stops with the cable still in shows as stopped, and stays that way.** Whether the car reached its limit or the charger paused, the live "not charging" now holds after the car goes to sleep, until REST's own charge data changes. Before, REST's lagging "Charging" came back once live reports stopped, for up to a quarter of an hour, which could fire charging automations twice. Unplugging already worked this way.
- **Remaining charge time reads 0 as soon as charging stops.** When an S07 charge ends, the live report sends "no estimate", so the last figure (a few minutes) stayed on screen. Both Remaining charge time sensors now show 0 whenever the car isn't charging, and so does AC charging current, which could keep REST's last reading (about 44 A) after the car went to sleep.
- **The control PIN can be cleared in the options.** Emptying the field used to bring the old PIN back.
- **The PIN check says when it couldn't reach Changan,** instead of calling a good PIN wrong after a network, server or rate-limit failure.
- **A short network error after the car accepted a command no longer reports it as failed.** Checking on the command's result now retries a network, server or rate-limit hiccup until the usual wait is up, then lets the next update show the result. A real error from the car still fails the command. Idea from Sunek0/ha-deepal-alternative.
- **One bad live report no longer ends the live session.** A report that fails to decode is skipped and the next one carries on.
- **A startup when the server briefly lists no cars is retried** instead of setting the car up as an unknown model. Later, a list without the car keeps the last good one.
- **Diagnostics redact the account ID.** The `account` field (in the message-tags probe and the API log) was left in the download. It's now redacted like the other account IDs.

## [0.5.1-beta7] - 2026-12-16

### Added

- **Diagnostics show the car's feature list and what it offers.** A new `feature_list` section has the raw codes, when they were read, and which controls they offer (`offered`), so a missing control can be traced to the car's list. `offered` is empty when the list couldn't be read, in which case every control is created.
- **S05 Cabin humidity shows its raw value.** New attributes: `raw_value` (the car's unconverted `innerHumidity`), `cabin_temperature`, and `if_absolute_g_m3_percent`, the relative humidity the raw value would mean if it were absolute humidity. **S05 owners:** a screenshot of these attributes next to the car's own humidity reading (if it shows one) is enough to settle which interpretation is right.

### Changed

- **The feature list is re-read daily.** It used to be read only when the integration loaded. It's now re-read every 24 hours, or an hour after a failed read, keeping the last good list if a read fails. New or removed controls still take effect at the next reload.
- **"Changan Connect app" login option no longer says "ASEAN".** The app ID is the same; the label just stops implying it's region-specific.

### Fixed

- **The odometer no longer steps back between live and polled readings.** Live reports carry a fraction of a kilometre, and the cloud poll rounds down to whole kilometres, so the Odometer could drop from 18498.4 to 18498 and Home Assistant would record that as a reset. A lower reading within the same kilometre now keeps the last value. Idea from RaiAnsar/my-deepal (MIT).

## [0.5.1-beta6] - 2026-12-16

### Removed

- **Diagnostics: the `energy_stats` probe.** A 0.5.1-beta5 download from an AU S07 showed all six energy-screen endpoints returning 404 under both `/app-apigw` and `/appgw`, so Deepal's gateway doesn't serve them.
- **Diagnostics: the dead reads in the `cma_app_reads` probe.** Heating plans, vital signs, latest message, the four shares lists and `getProtocolTypeByCarId` returned 404 or an error on the same download. The vehicle model, vehicle manual and message tag reads answered and are kept.

### Docs

- **Shorter README.** Location, the engineering menu code, troubleshooting and known limitations moved to their own pages under `docs/`, the danperks switch-over steps joined the migration page, and the project history moved to `NOTICE.md`.

## [0.5.1-beta5] - 2026-12-16

### Added

- **Controls follow the car's feature list.** The integration now reads the same feature list (`function-config`, `confList`) the official app uses to decide which buttons to show, and only creates the climate, lock, window, boot, flash/horn, seat heating and ventilation, steering wheel heating, charge limit and charge schedule controls the car offers. Both spellings of each code are recognised (for example `#driverSeatHeat` and `DriverSeatHeaterSW`). If the list can't be read, every control is created as before, and a control that already exists is never removed. An AU S07's list offers every one of these controls, so nothing changes on an S07. The code mapping comes from RaiAnsar/my-deepal (MIT).
- **Option to log in with a Changan Connect account (experimental).** The login form now asks which official app the account belongs to. "Deepal app" is the default and behaves exactly as before; "Changan Connect app" sends the `changan` app ID that the ASEAN Changan Connect app uses instead of `ca`. Not yet confirmed with a real Changan Connect account. Reconfigure keeps the choice.
- **Distance yesterday, Trip distance and Key fob battery (S05, unverified).** Three new entities from the S05 report fields `totalMeterYesterday`, `igniteCumulativeMileage` and `keyLowPower`, read the same way RaiAnsar/my-deepal reads them on an S05. Each is created only once the car sends a real value for it. An AU S07 lists all three fields but leaves them empty, so it gets none of them. **S05 owners:** if these appear, please check them against the car and share a diagnostics download; if your fob battery is fine and Key fob battery never appears, that's useful to know too.
- **Car events on the S05, and a trial on the S07.** The live MQTT session now also subscribes to the car's own event topic (`server/event`), where the S05 sends notices such as charging status (`VehChrgDchaStsinfDisRep`) and a control unit that did not go to sleep (`AbnNotSleepEvent`). Each one fires a `deepal_car_event` in Home Assistant with `event_code`, `service_code`, `params`, `vehicle_id` and `device_id`, for use as an automation trigger. Identifiers and location are left out of `params`, and a repeat of the same event within 60 seconds fires once. On the S07 this is untested: if its broker sends nothing on that topic, nothing changes. Diagnostics count the events and list the last 10 under the live session status. Found in hrkvalvik/homey-deepal.
- **S05 live reports from the `troubleDiagonotics` service are now read.** It carries the dashboard warning lights; until now those reports were dropped.

### Fixed

- **S05: "Charging" no longer sticks after a charge finishes.** An S05 can keep reporting its charging state after the charge has ended (seen at 100 %, 0 A and 0 minutes left, and still reported after the car went to sleep). The charging state now follows the current. At 100 % with no current, the charge is done. Below 100 %, one reading with no current is treated as a blip while the previous reading showed current flowing, and as finished once a second reading agrees. Only applies to cars that report a charging current; the S07 is unaffected.
- **Turning climate off always sends a valid temperature and run time.** The gateway checks both even when switching off, so an off command now sends a whole degree between 18 and 32 °C (22 °C if the car's reading is unusable) and a run time of 5 to 60 minutes, instead of copying a fractional or odd reading.

### Needs testing

- **S05 cabin humidity: percentage or absolute humidity?** RaiAnsar/my-deepal treats the S05's `innerHumidity` as absolute humidity (g/m³) and converts it to a percentage using the cabin temperature. This integration treats it as a percentage (or tenths of one). It is unchanged for now, because a captured value of `453` only makes sense as 45.3 %: as 45.3 g/m³ the cabin would have to be around 37 °C and saturated. **S05 owners:** please compare the Cabin humidity sensor with the car's own display (if it shows humidity) and share a diagnostics download, so we can settle which is right.

## [0.5.1-beta4] - 2026-12-16

### Changed

- **Lamp sensors are only created once the car reports a real reading.** High beam, low beam, the fog lamps and the turn signals are sent as `3` ("no reading") for every lamp while the car is parked, which over cloud polling meant a shelf of permanently-Unknown entities. They now stay hidden until the car first reports a genuine on/off, at which point the existing gating adds them automatically and keeps them. Position lamp reports a real value and is unaffected. Entities already created on an existing install are not removed; delete them once to let the new rule govern.
- **Cabin fan level reports 0 when the car is parked and off** instead of going unavailable between live-MQTT pushes, matching the battery-power and charging-power sensors. This removes the gaps in its history while still showing the real fan activity when the climate runs. It stays unknown only when the car is awake but momentarily quiet.
- **Tidier display precision.** Cabin fan level (`0.0` to `0`), the four tyre pressures and lowest tyre pressure (`255.00 kPa` to `255 kPa`), and Speed (`0.00 km/h` to `0 km/h`) now show as whole numbers.
- **"Reported charging current" renamed to "Charging current" and reports 0 when the car isn't charging.** On the S07 its raw field tracks the battery pack current and sat non-zero while parked, so it looked like a stale duplicate of Battery current. It is now a clean headline charging-current reading, correct in both AC and DC modes, and sits at 0 whenever the charge status isn't "Charging". AC charging current (current drawn from the AC supply) and Battery current (HV pack current, negative while charging) are unchanged.

## [0.5.1-beta3] - 2026-12-16

### Changed

- **The `energy_stats` probe now tries two gateway prefixes.** A beta2 diagnostics download showed all six `/app-apigw/data-api` endpoints returning 404 on an AU S07, so each leaf is now also tried under this region's own gateway prefix (`/appgw` in that case) on the regular host. Each result is reported side by side (`app_apigw` and `appgw`) so a download shows which prefix, if either, serves the energy screens. Still read-only; nothing uses the answers yet.

## [0.5.1-beta2] - 2026-12-16

### Added

- **Energy-statistics probes in the diagnostics download** (`energy_stats`), for the S07, S05 and E07. They read six `/app-apigw/data-api` endpoints from the 2.0 app's energy screens (monthly, yearly and overall energy, the energy curve and mileage-energy info, plus a ranking reported as structure only). The request bodies are a guess, so a download is needed to see which answer and whether they could back monthly or yearly energy sensors. Read-only; nothing in the integration uses them yet.

### Changed

- **The Firmware update entity shows the firmware icon** instead of the Deepal logo.

### Added

- **Diagnostics: new read-only `cma_app_reads` probe** on the S05, S07 and E07. It tries list calls found in another app built on the same Changan backend: preconditioning (heating) plans, vital-signs alerts, the `vehicle/` model and manual reads, the shared-user lists, the latest message and message tags, and `getProtocolTypeByCarId` to compare against the vehicle list's `protocolType`. Shared users and messages are reported as structure only. No writes are sent: that app's `validity`, `plan-availability` and `fota-plan` calls are left out, since they switch plans or book an OTA install. A 404 means Deepal's gateway doesn't have that service.

## [0.5.1-beta1] - 2026-12-15

### Changed

- **Experiment: the MQTT auth token is cached for 5 minutes instead of 1** (`MQTT_TOKEN_TTL` 60s to 300s). The live MQTT session reconnects about every 4 minutes and re-fetched the token each time, which is the main source of `getAuthTokenByUserId` calls on an idle S07. A longer cache lets consecutive reconnects reuse one token and cut those calls, as long as the token is still valid at reconnect time. If it is not, the broker may reject a reused token and the live session reconnects more slowly until the cache expires; the regular poll is unaffected. Watch the next diagnostics download: fewer `getAuthTokenByUserId` records with no rise in `invalided token` means keep it, otherwise revert the one line.

## [0.5.0] - 2026-12-15

Everything from the 0.4.7 betas (beta1 to beta32) since 0.4.6, in one place. The biggest changes are live updates and a location tracker for the S07, password login, Reconfigure, and far fewer calls to Changan's cloud. The beta entries below have the full detail.

### Upgrading from 0.4.6

- **Vehicle status reads In use / Parked** instead of 1 / 2, and on an S07 with live MQTT on it now updates live. Update any automation that checks for `1` or `2`.
- **"DC charging current" is now "Battery current".** Only the name changed; the entity ID is the same.
- **The Max charge limit, Charging schedule start time and Charging schedule end time sensors are gone.** Use the Charge limit number and the Charging schedule start and end time entities instead, and remove the orphaned sensors from Settings → Devices & services → Entities.
- **Reauthenticate is now Reconfigure**, in the integration's three-dot menu. The "Reauthenticate now" tickbox in Configure is gone.
- **New setups have Vehicle location off.** Existing entries keep their tracker until you turn the new **Vehicle location** switch off in Configure.
- **"Vehicle data timestamp" is enabled by default** but stays out of history unless redacted API logging is on. **"Raw condition data" no longer writes its attributes to the recorder.**
- **Lamps with no reading show as unknown** instead of on (the car sends 3 for "no reading").
- **Right-hand-drive S07: the driver and front passenger seat entities swap seats**, because they were the wrong way round. Their earlier history belongs to the other seat.

### Added

- **Live MQTT updates for the S07 (opt-in).** Turn on **Keep a live MQTT connection** in Configure. The car pushes about every 30 seconds while it's awake, and the regular poll keeps running underneath. These update live, each checked against the poll on an Australian S07: doors, front locks, windows, lights, tyre pressures, range, odometer (with tenths), power status, state of charge, charge limit, remaining charge time, AC charging current, battery current, cabin temperature and humidity, and the climate set temperature. The session only listens; it never sends anything to the car.
- **Charging type** sensor (None, AC or DC).
- **Firmware update entity for the S07.** A proper Home Assistant `update` entity built on the 2.0 app's vota OTA backend: installed and latest firmware version, release notes (en-AU, en-GB, zh-CN), install and issue dates, estimated install time, and live upgrade progress. It is read-only and never starts an install; the OTA status sensor stays as the fallback where vota does not answer.
- **Firmware version shows as `2.5.2.1`** on the device page and the update entity, with the `Deepal OS` prefix trimmed.
- **New S07 sensors from the live pushes:** **Speed**, **Charging power** (W, 0 when not charging), **Battery power** (kW, driving and regen), **Cabin fan level** (beta, diagnostic), **Bonnet**, **Front boot**, **Front fog lamps**, **Rear fog lamp** and the four tyre pressure warnings.
- **Location tracker for the S07 (experimental, opt-in)**, from the poll, and moving with the live pushes when live MQTT is on. It stays experimental while it has only been run on one car; the parked Home / Away flicker seen in early betas is fixed, and it reads unknown when the car sends no GPS fix.
- **Vehicle location switch** in Configure (S05 and S07). While it's off there is no tracker and the position is dropped from every entity.
- **Password login (experimental)**, next to the email and SMS codes. Confirmed with an email address on an Australian account; mobile number and password is untested. The password is never stored.
- **Reconfigure** to log in again without losing entities or settings.
- **"Code sent" menu at login** to enter the code, resend it, or change the email address or mobile number.
- **Dashboard warning lights (beta).** Eleven sensors on the S05 (12 V battery, tyre pressure, brake fluid, brake, power limit, power system, low traction battery, coolant temperature, airbag, ABS, power steering), and on the S07 if it ever sends them. A light must stay lit for 60 seconds while the car is ready before the sensor turns on.
- **Experimental Front defrost switch**, only on cars whose app offers defrost. The S07 has no remote defrost, so it doesn't get one.
- **"MQTT data" sensor** for the S05, and for the S07 with live MQTT on: every raw signal no entity reads yet. It and the E07's "SDA data" sensor are enabled by default, and stay out of the Activity log.
- **Raw signal history while debugging:** with redacted API logging on, the MQTT data and SDA data sensors keep their raw signals in history, and the vehicle data timestamp is recorded too.
- **Download diagnostics additions:** an `api_capture` of the last 300 redacted REST and MQTT exchanges (with redacted API logging on), a `live_mqtt` health section, a `location_check` section, and more read-only endpoint probes, now run on the S05 as well.
- **The control PIN is checked with Changan** when you change it in Configure.
- **Documentation:** a shorter README, a separate-account guide, and new pages for [entities](docs/entities.md), [diagnostics](docs/diagnostics.md), [regions](docs/regions.md), [polling, calls and data sources](docs/polling-and-data-sources.md) and [MQTT findings](docs/mqtt-app-findings.md). [TESTING.md](TESTING.md) lists what has been checked on a real car, and [TODO.md](TODO.md) the open work.
- **Insulation resistance** sensor (S07, diagnostic, disabled by default): the HV battery insulation resistance, when the car reports it.
- **More read-only endpoint probes** in the diagnostics download, from reading the overseas 2.0 app (see the 2.0 section of [docs/sda-app-findings.md](docs/sda-app-findings.md)). S07: the new feature list (`app-func-config`), departure plans v2, and the new `ota-service` (vota) backend. E07: car online status, condition v2, the new OTA task, parking photo and the car-settings profile. All read-only and reported only; whether a given cluster or account exposes them is unknown until a real download returns something.
- **Two `tuid` probes** (`vot_tuid` in the diagnostics download). The 2.0 app keys the VOT condition call (`condition/latest/get`, which answered "System error" to every body tried so far) and the new charge-strategy call (`getStrategy`) on a `tuid`. Each MQTT device ID from `getConnConf` is tried as the `tuid`, reported by position only. The condition answer is cut down to its timestamp and signal names, with no values.
- **Five more read-only S07 probes from the 2.0 app** in the diagnostics download:
  - `health_check`: the vehicle health check (tyre pressures, states and recommended pressure).
  - `messages`: the app's inbox, as totals, unread counts and structure only, with no message text.
  - `vot_strategy_list`: never tried before.
  - `cloud_profile`: the car-settings profiles on the S07 host, structure only.
  - `ota_cmd_result`: the last OTA read the new OTA service has.

  Request bodies are best guesses. Nothing is written and nothing acts on the answers.
- **Test MQTT condition request button** (S07, diagnostic). Each press asks the car once for its condition over MQTT, the same `properties/get/req` the S05 uses, which the S07 path otherwise never sends. It records whether the car replied, how fast and with which signals, but no values. The result shows on the button's attributes and in the diagnostics download under `mqtt_request_test`. It changes no settings, and a live session cycle pauses for up to about 18 seconds while it runs.
- **Experimental `deepal.send_test_command` service (REST S07).** Sends one raw, signed command to any car-control endpoint, for probing undocumented REST commands from Home Assistant without a proxy, for example the corrected front defrost (`{"command": "FRONT_DEFROST"}` on `control/defrost`). Unconfirmed, never sent by the integration itself, and the car may reject or ignore it. The S05 (MQTT) and E07 (SDA) command paths are not reachable this way.
- **Experimental `deepal.send_test_mqtt_command` service (S05 and S07).** The MQTT counterpart: sends one raw `Cnr_*` command (method, service group and parameters) through the normal wake/sign/publish path, for probing the parameter shapes of codes the 2.0 app names but does not document, such as the charge target, discharge limit, power saving and camp mode. Needs remote commands enabled and a control PIN. Unconfirmed, never sent by the integration itself. It also works on the S07, whose broker config lists the same command topics, to find out whether the car acts on MQTT commands at all (its normal commands go over REST). An **Encrypted** option, on by default, can be turned off to send the plain JSON envelope the S07 pushes its reports in. The E07 (SDA) is not reachable this way.

### Changed

- **Far fewer calls to Changan's cloud.** An S07 with the defaults went from 4 calls a minute to 1, and with live MQTT on, from roughly 300 to 650 calls an hour to about 80 to 100.
- **Labels:** Cabin climate mode reads Off / On (the state is still `heat_cool`), and Power status treats 3 as On as well as 2.
- **S07 with live MQTT:** the vehicle refresh slows to every 30 minutes while parked, off and unplugged, and Cabin climate mode follows the live fan while driving.
- **Tyre warnings wait 60 seconds before turning on**, since the car can raise them briefly as it wakes.
- **Speed and Charging power go unknown** when live pushes stop for five minutes, instead of keeping a stale reading.
- **Configure only shows settings that apply to the car**, with shorter descriptions. The location QR field only shows on an S05 that needs it.
- **The login form starts on Australia**, and login method names are translated.
- **More location data is redacted** in logs and diagnostics: altitude, heading, GPS time and the location hash.
- **Redacted API-logging traces log at debug level**, not warning, so they no longer clutter the log or trip the custom-integration warning banner. They are still captured in the diagnostics download.
- **Licence notes corrected** for code from danperks/ha-deepal, kobizz/ha-deepal and DylanTusler/ha-deepal.
- **The 2.0-app user-service probes** (OTA vota, health check, cloud profile, vot-api-server strategy list) now use the `/app-apigw` gateway on the SDA host, the way the official app does, instead of `/user-apigw` on the CA host, which rejected the token with "invalided token" on an AU S07. Still read-only; whether each answers shows up in the diagnostics download.

### Fixed

- **S07 charging no longer sticks after unplugging.** With live MQTT on, the car's plug readings clear Charging status, cable and remaining time when the poll is stale.
- **Charging power ignores regenerative braking**, and **Charging status only says Charge Complete with a plug in.**
- **Location: jumps of about 74 km are held back**, including the ones that come as the parked car wakes, and the tracker keeps its last position when a wake-up has no GPS fix.
- **S07 Charge status no longer sticks on Not Charging** after plugging in with live MQTT on.
- **S07 Speed stays at 0 while parked** instead of flipping between 0 and unknown.
- **S07 live values no longer flip back** at each vehicle refresh or new MQTT session, and the odometer keeps its decimal.
- **Live MQTT sessions no longer drop after about 90 seconds** (S05 too), APAC accounts use the Singapore CA gateway, and live MQTT recovers straight away when the login expires.
- **"Too many attempts" at login is explained** instead of blaming the email address.
- **Redacted API logging hides the car's ID** in MQTT topics, command IDs and the command serial too.
- **S07 climate commands wait for the car to change state**, so on and off no longer need pressing twice.
- **S07 seat heater and ventilation no longer read on while the car is asleep.** A parked S07 reports `-1` (no reading) between wakes, and the last real value is held instead of being read as on.
- **Diagnostics probes no longer try three malformed car commands** (`fota_plan`, `charge_validity`, `departure_plans_validity`).

### Not confirmed yet

See [TESTING.md](TESTING.md). In short: lights at night, fog lamps, bonnet and front boot opening, DC fast charging, the outside temperature scale, and anything on a real S05.

## [0.4.7-beta32] - 2026-12-14

### Changed

- **API logging no longer floods the log at WARNING level.** With the API logging option on, every request, response and MQTT parse was logged at `WARNING`, which tripped Home Assistant's custom-integration warning banner and buried real warnings. These ten `Deepal API/MQTT debug` traces are now `DEBUG`; they are still captured for Download diagnostics regardless. To see them live, set the `custom_components.deepal` logger to `debug`.

### Removed

- **Dropped the `smart_trips` diagnostics probe.** It returned `500012` (no trips set) on every download even with `userId`, so it only added a guaranteed failure to each diagnostics capture.

## [0.4.7-beta31] - 2026-12-14

### Fixed

- **`deepal.send_test_mqtt_command` now accepts `skip_pin`.** beta30 added the option to the handler and the service form but not to the service's validation schema, so Home Assistant rejected the call with "not a valid option at 'skip_pin'". A test now keeps the schema and the service form in step.
- **Seat heater and ventilation no longer flip "on" when the car is asleep.** A parked S07 reports a seat heat/vent gear of `-1` (no reading) between wakes, which the "on" binary sensors read as on and the level numbers read as `-1`; a forced refresh read the real `0`. A negative gear is now treated as no reading: the last real gear is held across polls (the same as the all-zero tyre-pressure hold), and a `-1` with nothing real yet reads unknown rather than on.

## [0.4.7-beta30] - 2026-12-14

### Added

- **Firmware update entity for the S07.** A Home Assistant `update` entity built on the 2.0 app's vota OTA backend: installed and latest firmware version, release notes (en-AU, en-GB, zh-CN), install and issue dates, estimated install time, and live upgrade progress. It is read-only and never starts an install; the OTA status sensor stays as the fallback where vota does not answer.
- **`skip_pin` option on `deepal.send_test_mqtt_command`.** The published MQTT command is signed with the per-session key, not the control PIN, so this skips the control-PIN check (`security-code/get-status`) before publishing. It is for probing whether the S07 acts on MQTT when the PIN gate refuses; the car may still ignore a command sent without an unlocked session.

### Fixed

- **An expired login token is now refreshed outside the poll.** Commands, the control-PIN check, the test services and the diagnostics probes used to fail with `APP_1_1_02_004` until the next poll refreshed the token. They now refresh once and retry, and the new token is saved to the config entry.
- **The S07 location tracker keeps its last position when a live push has no GPS fix.** Since 2026-12-14 the car sends `0,0` with no satellites when it has no fix; that used to overwrite the last known position and leave the tracker unknown. A no-fix push is now ignored for location.

### Changed

- **Firmware version shows as `2.5.2.1`** on the device page and the update entity, with the `Deepal OS` prefix trimmed.
- **Diagnostics probe tidy-up from the beta29 download.** The strategy-list and smart-trips probes now send `userId` (they refused without it), and the strategy list feeds any `strategyCode` it returns to `getStrategy` on `/app-apigw`. The low-value guest profile probe and the duplicate `condition_v2_fetch_type` probe were dropped. The health-check probe is kept in case another market or firmware answers it.

## [0.4.7-beta29] - 2026-12-14

### Added

- **Test MQTT listen button (E07, diagnostic).** Each press reads the E07's MQTT broker settings, connects, subscribes and listens for two minutes, and never publishes. It records whether the broker accepted the login and, for each message, the topic (with ids removed), its size and its key names. Only the `serviceKey`, `methodType` and `encryptFlag` values are kept. The result is on the button's attributes and in the diagnostics download under `sda_mqtt_probe`. It's a first look at the E07's message format and events.
- **S05 OTA probes in the diagnostics download:** `ota_upgrade_status` and `ota_current_version`, the two reads behind the S07's OTA status sensor and software version. The S05 skips them in normal polling, so a download shows whether they work there before the sensor is turned on.

### Fixed

- **The 2.0-app user-service probes now use `/app-apigw` on the SDA host** (OTA vota, health check, smart trips, cloud profile, strategy list, OTA command result), the way the official app does, instead of `/user-apigw` on the CA host, which rejected the token with "invalided token" on an AU S07. Still read-only; a diagnostics download shows which services now answer.

## [0.4.7-beta28] - 2026-12-14

### Changed

- **`deepal.send_test_mqtt_command` works on the S07 too.** The S07's broker config lists the same command topics as the S05, so this finds out whether the car acts on MQTT commands at all (its normal commands go over REST). A new **Encrypted** option, on by default, can be turned off to send the plain JSON envelope the S07 pushes its reports in. The E07 (SDA) is still not reachable this way. Untested on a car; see TESTING.md for a safe first try.
- **The location tracker is marked experimental** in the README. On an Australian S07 it can still flick between Home and Away while parked, or stay unknown when the car sends no GPS fix.

## [0.4.7-beta27] - 2026-12-14

### Added

- **Experimental `deepal.send_test_mqtt_command` service (MQTT S05).** Sends one raw `Cnr_*` command (method, service group and parameters) through the normal wake/sign/publish path, for probing the parameter shapes of codes the overseas 2.0 app names but does not document, such as the charge target, discharge limit, power saving and camp mode. Needs remote commands enabled and a control PIN. Unconfirmed, never sent by the integration itself. REST (S07) and SDA (E07) command paths are unrelated and not reachable this way.
- **Test MQTT condition request button** (S07, diagnostic). Each press asks the car once for its condition over MQTT, the same `properties/get/req` the S05 uses, which the S07 path otherwise never sends. It records whether the car replied, how fast and with which signals, but no values (on the button's attributes and in the diagnostics download under `mqtt_request_test`). It changes no settings.
- **More read-only diagnostics probes from the overseas 2.0 app:** two `tuid`-keyed probes (`vot_tuid`: the VOT condition call and the new charge-strategy call), six further S07 probes, and a `condition_v2_fetch_type` probe (condition v2 read again with `fetchType: 1`, as the 2.0 app sends for TLV cars, so the two answers can be compared). All read-only and reported by shape or name only.

## [0.4.7-beta26] - 2026-12-14

### Added

- **Insulation resistance sensor (S07).** The high-voltage battery's insulation resistance, in kΩ. Diagnostic and disabled by default; enable it under the device if your car reports the signal.
- **`deepal.send_test_command` service (experimental, REST S07 only).** Sends one raw, signed command to any car-control endpoint, for trying undocumented commands from Home Assistant without a proxy, for example the corrected front defrost (command `FRONT_DEFROST` on `control/defrost`). Unconfirmed, never sent by the integration itself, and the car may reject or ignore it. The S05 (MQTT) and E07 (SDA) command paths are not reachable this way.
- **More read-only endpoint probes in the diagnostics download**, from reading the overseas 2.0 app. S07: the new feature list, departure plans v2, and the new OTA (vota) backend. E07: car online status, condition v2, the new OTA task, parking photo and the car profile. All read-only and reported only; whether a given cluster or account exposes them shows up in the download.

## [0.4.7-beta25] - 2026-12-13

### Changed

- **Vehicle data timestamp (`last_updated_at`) is enabled by default** for new installs so the vehicle card can show “Updated … ago” when telematics are stale. Existing installs that already have the entity disabled stay as they are — enable it under the device if you want it.
- **That timestamp stays out of history and the Activity log unless redacted API logging is on.** The live value still updates for the card; only the recorder is skipped. Turn on **Enable redacted API logging** when you want its history (same switch as MQTT data / SDA data).

## [0.4.7-beta24] - 2026-12-13

### Fixed

- **Speed flipped between 0 and unknown while parked (S07 with live MQTT).** Speed is only sent in the live pushes, so it is forgotten five minutes after the last one to avoid a parked car still "doing 60". That also threw away a last reading of 0, so the parked history was a row of gaps. A last speed of 0 is now kept; a speed above 0 is still cleared.

## [0.4.7-beta23] - 2026-12-12

### Fixed

- **Location still jumped about 74 km while parked.** The parked S07 wakes about every 30 minutes, and its first GPS fix is sometimes 40 arc-minutes of latitude out. Beta12 only held back moves faster than 300 km/h, and 74 km in the 30 minutes the car slept looked like 168 km/h, so on an AU S07 the tracker went Away for about 30 seconds several times a night. That slip, and any move of over 1 km while the car has stayed parked and off, now needs a minute of readings at the new place before the tracker follows. A real drive still moves it straight away.
- **Location went unknown for a few seconds** each time the parked S07 woke with no GPS fix yet. It now keeps the last position. Turning location sharing off in the car still clears it.

## [0.4.7-beta22] - 2026-12-12

### Fixed

- **Charge status stuck on Not Charging after plugging in (S07 with live MQTT).** When the car last reported no plug, the integration also stored "not charging, 0 minutes left". Plugging in updated the plug but left that stored, so Charge status said Not Charging and Charging power read 0 for the whole charge until the integration was reloaded. Plugging in now clears it.

## [0.4.7-beta21] - 2026-12-11

### Fixed

- **False low tyre pressure alerts.** The car sometimes sends 0 kPa for all four tyres when it has no reading, which turned **Low tyre pressure** on. Four zeros now keep the last real pressures (unknown if there are none since Home Assistant started). A single tyre at 0 is still reported.

## [0.4.7-beta20] - 2026-12-11

### Fixed

- **Diagnostics from beta19 could include the car's location and unit ID.** In beta19 the `condition_v2` probe started working on an S07, and its answer names each value in a way the redaction didn't recognise. Both are now redacted, along with SIM, battery serial and parking space values. **If you shared a diagnostics file made with beta19, remove it.**

## [0.4.7-beta19] - 2026-12-11

### Changed

- **E07 diagnostics probes send the car's ID as `car_id` too.** They only sent `carId`, while the app's own screens use `car_id`, so some may have failed for that reason alone. Untested on a real E07.
- **Five S07 and S05 probes send `carId` too** (`condition` v2, `charge/plans`, `car/detail`, `car/get-vehicle-model`, `car/setting`). They failed on an S07 with `vehicleId` alone; whether this is why is not known yet.

### Fixed

- **S07 climate on/off no longer needs pressing twice.** A climate command was treated as finished as soon as the data timestamp changed, which live updates do constantly, so Home Assistant could stop checking while the car still reported the old state. It now waits for the climate state, and live updates show the climate on when the fan starts and off when it stops. Tested in code only.
- **S07 right-hand-drive cars: driver and passenger seat readings are the right way round.** Setting the driver's seat showed the change on the passenger's, and the reverse. Upgrading swaps which seat those sensors and sliders report, so their earlier history belongs to the other seat.
- **E07 high and low beam show unknown, not Off, when the car sends nothing for them.**

### Added

- **S07 steering wheel heating updates from live data** (1 is off, 2 is on), instead of waiting for the next car refresh.
- **E07 probe for a second condition source** (`condition/latest/get`). Only the shape of the answer is saved (field names and types, no values).

## [0.4.7-beta18] - 2026-12-11

### Fixed

- **E07 Vehicle data timestamp moved with every poll.** No time from the car is known in its data, so it now shows when the data last changed. After a restart it starts from the first poll. Untested on a real E07.
- **Two rejected `invalided token` calls after every restart.** The integration now saves which of your login tokens Changan's connection gateway accepts, and tries that one first.
- **S07 `unmapped_signals` listed signals that are used.** `carStatus`, the plug states, `totalVoltage` and `frontReqWindLevel` no longer appear there or on the MQTT data sensor.

## [0.4.7-beta17] - 2026-12-11

### Fixed

- **S07 keep-alives no longer count as live data.** A parked car sends a report with only a date and a connection flag about every 4 minutes. Each one made the last readings look current again, so **Vehicle data timestamp** kept moving while the car slept, Speed and the live pack voltage and current never expired, and old live values could briefly override the poll. They're now ignored, and no longer counted in the diagnostics' `live_mqtt` pushes.
- **S05 live connection ignores them too (untested on a real S05).** Keep-alives have only been seen from an S07. If an S05 sends one, it would have replaced the whole condition and left most values unknown.

## [0.4.7-beta16] - 2026-12-11

### Removed

- **Outside temperature on the S07.** The live signal it came from read the same value (155, shown as 31 °C) in every report, while a weather station at the same place went from 16 to 35 °C. It isn't the outside temperature, so it's no longer mapped. After updating, the old entity shows as no longer provided; delete it from its settings. The raw value stays on the MQTT data sensor. The S05's Outside temperature is unchanged.

### Added

- **Battery power (S07 with live MQTT).** Power out of the traction battery in kW from the live pack voltage and current: positive while driving, negative under regenerative braking or charging. Reads 0 once the car is parked and off.

### Changed

- **Vehicle refresh slows to every 30 minutes while parked (S07 with live MQTT).** Each refresh woke the car for about four minutes, so at 5 minutes it was awake most of the time. While the car is Parked, off and unplugged it now refreshes every 30 minutes, or your interval if that's longer. Switching on or plugging in still updates straight away from the live pushes.
- **Cabin climate mode shows On while driving on the S07.** The poll that sets it is paused while the car sends live data, so it kept saying Off for the whole drive. It now reads On while the live fan level is above 0, and the poll decides again once the fan stops or the live data does.
- **Remaining charge time reads 0 instead of unknown** when the car isn't charging. The car reports "no estimate" (8191) then; it's still unknown while charging until the car has an estimate.

## [0.4.7-beta15] - 2026-12-11

### Changed

- **MQTT data and SDA data stay out of the Activity log.** Their state, the number of raw signals, now has a unit ("signals"). Home Assistant shows it as a line graph instead of coloured strips, and no longer lists every change in the device's Activity. Their attributes are unchanged.

## [0.4.7-beta14] - 2026-12-11

### Fixed

- **Redacted API logging hid the car's ID everywhere.** Three things still showed it in the Home Assistant log and in Download diagnostics (`api_capture`) while **Enable redacted API logging** was on:
  - The MQTT topics in the `getConnConf` response (`$vdp/<id>/...`). The `mqtt_topics` section of the file was already redacted; the raw response wasn't.
  - The command ID returned for each remote command, which starts with the vehicle ID. The rest of the ID (time and sequence) is kept for debugging.
  - The encrypted command serial that `serial-no/get` returns.

  With logging off, nothing was affected. If you've shared a download or log taken with it on, the car's ID may be in it.

### Added

- **Charging type** sensor: None, AC or DC, from which plug the car reports connected.

### Changed

- **Charging power reads 0 W instead of unknown** whenever the car says it isn't charging or nothing is plugged in. It was unknown once the car went to sleep, because the live current stops arriving. It's now in watts (W) with no decimals; you can pick kW in the entity's settings. The `battery_power` attribute is in watts too.
- **Charging currents show whole amps** (0 A rather than 0.00 A). Change the display precision in the entity's settings if you want decimals.
- **Charging status icon** is now a plug and battery.
- **Front defrost is gone from the S07.** The S07's app has no defrost control, the car's feature list has no defrost entry, and Changan's cloud rejects the command (`HW_1_1_01_001`) before it reaches the car. The switch is now only created when the car's feature list includes defrost. On an S07, the old switch shows as no longer provided; delete it from the entity's settings.

## [0.4.7-beta13] - 2026-12-11

### Added

- **S07 Vehicle status updates live (beta).** With live MQTT on, Vehicle status now follows the car's live `carStatus`, which uses the same codes (1 = In use, 2 = Parked). The poll only changes Vehicle status at a vehicle refresh, which is skipped while pushes arrive, so on a drive it kept saying Parked. The live value wins while pushes are arriving; once they stop, the poll decides again. On an AU S07 `carStatus` read 1 at the end of a drive and 2 when parked or only just switched on, so it may mean "driving" rather than "car on".
- **Cabin fan level (S07, beta, diagnostic).** With live MQTT on, a new sensor shows `frontReqWindLevel`, with `airConditioningHairRatings` and the air direction as attributes. Both read 7 just after power-on and 0 after switching off, so they look like the fan speed. It is here to build up history and see whether it can tell when the climate is running. It goes unknown 5 minutes after pushes stop, like Speed.
- **Raw signal history while debugging.** With **Enable redacted API logging** on, the MQTT data and SDA data sensors keep their raw signals in history too, for as long as Home Assistant keeps history (10 days by default). With it off, as before, they show live but nothing is written to the database. Changing the option reloads the integration.

## [0.4.7-beta12] - 2026-12-11

### Fixed

- **S07: charging no longer sticks after unplugging.** The regular poll can keep saying "Charging", cable connected and 89 minutes left long after the car is unplugged and driven away. With **Keep a live MQTT connection** on, the car's own live plug readings now correct it: when both the AC and DC plugs read empty, Charging status shows **Not Charging**, Charging, Charging cable and DC charge gun turn off, and Remaining charge time drops to 0. That holds after the car goes to sleep, until the poll's charge data actually changes. A plug reading connected marks that plug connected; the charging status stays the poll's.
- **S07: Charging power ignores regenerative braking.** Braking on a drive pushed up to 99 A back into the battery, which showed as 37 kW of charging. Charging power now reads 0 while the car is moving, as well as when unplugged.
- **Charging status only says Charge Complete with a plug in.** The S07 poll also reports "complete" with nothing plugged in, usually while the car is awake after a drive. With both plugs reading unplugged it now shows **Not Charging**.
- **Location: one-off jumps are held back.** One kind of cloud report sometimes puts the car about 74 km away for a single update (the latitude out by exactly 40 arc-minutes), which flipped the tracker from Home to Away and back. A reading that would mean travelling faster than 300 km/h is now held back; if the next reading agrees, the move was real and it's accepted.

### Changed

- **Cabin climate mode reads Off / On** instead of the raw `off` / `heat_cool`. Only the label changed: the state is still `heat_cool`, so automations keep working.
- **Vehicle status reads In use / Parked** instead of 1 / 2. On an S07 it read 1 for every drive over a week and 2 while parked. It comes from the regular poll, so it can lag a few minutes behind Power status.
- **Power status treats 3 as On**, as well as 2.
- **S07 Speed is confirmed.** Seen at 8.7, 40.2 and 21 km/h on a drive, from the live pushes about every 30 seconds.

### Not confirmed yet

- What the live plug readings show on a DC fast charger.

## [0.4.7-beta11] - 2026-12-11

### Changed

- **Far fewer calls to Changan's cloud.** An S07 with the defaults went from 4 calls a minute to 1, and with live MQTT on, from roughly 300 to 650 calls an hour to about 80 to 100. [Polling, calls and data sources](docs/polling-and-data-sources.md) lists every call.
  - The S07's OTA status and firmware version are checked every 6 hours instead of every minute. A failed check is retried at the next poll, keeping the last values meanwhile.
  - The vehicle list is read hourly instead of every minute, on every model.
  - The S07's vehicle refresh is skipped while live pushes are arriving (one in the last 2 minutes). Each refresh can cost up to about 30 calls, and a pushing car's data is already fresh.
  - All of these are still read at startup, so a restart or new login shows everything straight away.
- **The S05 no longer shows Vehicle refresh interval.** It gets fresh data over MQTT and never used it.

### Added

- **README: a separate account for Home Assistant.** Step-by-step instructions for sharing the car to a second account, so the phone app and Home Assistant stop logging each other out. The feature table now lists the newer sensors (speed, charging power, bonnet, front boot, fog lamps, warning lights, location, live updates), and the vehicle table has a row for untested models.
- **A shorter README.** Reordered into install, setup (login methods and the separate account), configuration (options and polling), location and features, with the repeats removed. The reference material moved to new pages: [Entities and services](docs/entities.md), [Diagnostics](docs/diagnostics.md) and [Supported regions](docs/regions.md), all linked from a **More documentation** section.
- **Polling documentation.** A new **Polling and intervals** section in the README, and [Polling, calls and data sources](docs/polling-and-data-sources.md): every call per model, what each costs, and which S07 values come from the poll or from live MQTT.

## [0.4.7-beta10] - 2026-12-11

### Added

- **More S07 values update live.** With live MQTT on, these S07 sensors now update with each push (about every 30 seconds while the car is awake) instead of only at each poll: **State of charge**, **Charge limit**, **Remaining charge time**, **AC charging current**, **Battery current**, cabin temperature, cabin humidity and the climate set temperature. Each live signal was checked against its REST value while charging, at about 10 kW and again at about 4.7 kW. Live values arrive first: during the check, the live charge level read 67% while the poll still said 66%.
- **S07 warning lights, if the car sends them (beta).** The S05's warning light sensors from beta8 also work on the S07, if it ever sends the same signals. The S07 hasn't been seen to. Only a reading of 1 counts as lit; anything else (such as the S07's 3 for "no reading") shows as unknown. The raw values stay on the MQTT data sensor.

### Changed

- **Speed and Charging power go unknown when live pushes stop.** REST has nothing to replace them with, so before this they kept their last live reading after the live session dropped: a parked car could still show 60 km/h. Now, at the first poll after five minutes without a push, both show as unknown (Charging power still shows 0 once the poll says the gun is unplugged). The next push brings them back. Values REST also reports, such as State of charge, already fall back to the poll. Body states such as the bonnet are kept, since they can't change while the car is asleep and not pushing.
- **Login method names are translated.** "Email code", "Phone/SMS code" and "Password (experimental)" now show in Spanish, Italian, Portuguese and Dutch too.
- **Email password login is confirmed.** The experimental password login from beta9 worked on an Australian S07 account using an email address: Changan returned a normal session, and polling and live MQTT carried on as usual. Logging in with a mobile number and password is still untested.

## [0.4.7-beta9] - 2026-12-11

### Added

- **Password login (experimental).** The login now offers **Password (experimental)** next to the email and SMS codes. Enter your email address or mobile number and your Deepal account password. It uses the app's two password routes, but the exact request the app sends isn't known, so the fields are a best guess (also unverified in Sunek0/ha-deepal-alternative). If it fails, the login says so and email-code login still works. The password is used once to get a session and is never stored, so logging in again asks for it again. It is redacted in logs and diagnostics. It doesn't stop the "logged in on another device" logouts: Changan allows one session per account, whatever the login method.

## [0.4.7-beta8] - 2026-12-11

### Added

- **S05 dashboard warning lights (beta).** Eleven new problem sensors, one per light the S05 reports: 12 V battery, tyre pressure, brake fluid, brake, power limit, power system, low traction battery, coolant temperature, airbag, ABS and power steering. Names and behaviour come from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative), which found that the car lights them up for a few seconds while it wakes. To keep that from firing automations:
  - A lit light only counts while the car is ready (power state 2). Otherwise it shows as unknown.
  - It must stay lit for 60 seconds before the sensor turns on, like the tyre warnings. It turns off at once.
  - Light bits left over from before the car became ready are dropped.
  - Airbag, ABS and power steering read the REST status registers, since their live bits glitch on a healthy car. They only appear if your car's REST data has those registers.
  - The S05 PHEV reports the coolant light as always on, so that sensor isn't created on a PHEV.

  The S07 and E07 report none of these, so the sensors don't appear there.

### Fixed

- **"Too many attempts" at login is explained.** When Changan blocks new verification codes for a while (`CAC_1_1_01_051`, after several code requests in a row), the login now says so, instead of "Could not request an email code. Check the email address". The account and address are fine; wait a while before trying again.

## [0.4.7-beta7] - 2026-12-11

Ideas taken from testing [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) side by side on the same S07, plus a simpler location setup.

### Added

- **API capture in Download diagnostics.** With *Enable redacted API logging* on, the integration keeps the last 300 REST and MQTT exchanges in memory, redacted, and includes them in the device's **Download diagnostics** file as `api_capture`. One file is now enough for a bug report, with no need to copy lines out of the Home Assistant log. The log lines are still written as before. Nothing is kept while the option is off.
- **The control PIN is checked when you change it.** Saving a new PIN in Configure now checks it with Changan first, and shows an error instead of saving a PIN the car would reject at the first command. An unchanged PIN is never sent again, since every wrong try counts towards the account's attempt limit.
- **S07 Charging power sensor.** With live MQTT on, a new **Charging power** sensor (kW) shows the power going into the battery, from the pack voltage times the pack current. On an Australian S07 it read 9.95 kW while the wall charger showed 10.4 kW, the gap being onboard charger losses. It shows 0 when no charging gun is connected and while driving. Its attributes hold the battery voltage, battery current, signed battery power (negative while driving), AC charge current, AC input current and whether a gun is connected. This also showed that REST's `dcChargeCurrent`, behind the **DC charging current** sensor, is really the battery current, not a DC charger.
- **The S07 tracker moves with live MQTT.** With live MQTT and Vehicle location on, the position the S07 pushes (about every 30 seconds while awake) now updates the Location tracker between polls, along with altitude, heading, satellites and GPS time. Checked first: the pushed position matched the REST one to within 4 m, in plain degrees. REST still decides whether location sharing is on.
- **More S07 live values (beta).** With live MQTT on, the S07 now feeds the four existing tyre warning sensors (`lfPressureWarning` and the other three, with the 60-second settle) and new **Bonnet**, **Front boot**, **Front fog lamps** and **Rear fog lamp** sensors. Like the other lamps, a reading of 3 means "no reading" and shows as unknown. The bonnet and fog lamp sensors also work on the S05, which already reported those values.
- **S07 outside temperature (beta, unconfirmed scale).** The **Outside temperature** sensor now reads the S07's `environmentalTemp`, as the value divided by 5 (155 on a 32 °C afternoon reads 31 °C). The raw value stays on the MQTT data sensor so the scale can be checked against a reading at another temperature.
- **"Code sent" menu at login.** After asking for a verification code, the login shows a menu: enter the code, resend it, or change the email address or mobile number (pre-filled with what you typed). It reminds you to check the spam folder. The **Start over** tickbox on the code form is now **Resend or change** and goes back to that menu.
- **S07 speed (beta).** With live MQTT on, the S07's `vehicleSpeed` signal now feeds the **Speed** sensor. It has only been seen at 0 on a parked car, so check it on a drive. A newer REST poll no longer drops live-only values such as this one, since REST has no speed.
- **Vehicle location option, off by default.** **Configure** has a new **Vehicle location** switch on the S05 and S07. While it is off there is no Location tracker, no location repair, and the position is dropped from the car's data and raw MQTT signals, so no entity (including Raw condition data) holds it. New setups start with it off. Entries set up before this release keep their tracker until you turn it off.

### Changed

- **The location QR field is S05 only, and only when needed.** **Location permission QR URL** now shows only on an S05, with Vehicle location on, while the car reports location sharing as off. The S07 shares its position once sharing is on in the car, so it never shows the field. Its "location sharing is off" repair now explains that instead of asking for a QR code. The S05 repair also says what to do when the head unit shows no QR code.
- **The login form starts on Australia.** New logins pre-select Australia as the country. Logging in again with Reconfigure pre-selects the entry's own country. The server cluster still follows the country you pick.
- **Tyre warnings wait 60 seconds before turning on.** The car runs a self-test when it wakes and can briefly raise warning flags. A per-wheel tyre warning (S05) now only turns on once the flag has stayed set for 60 seconds, and turns off as soon as it clears.
- **"DC charging current" is now "Battery current".** It shows the traction battery's current (negative while charging), not a DC charger. Only the name changes; the entity ID stays the same.
- **The location hash is redacted** in logs and diagnostics, along with the coordinates.

### Fixed

- **S07 live values survive a new MQTT session.** The S07 sends a full snapshot every 30 seconds and small change-only updates in between. Each new 4-minute session replaced the stored live values with its first push, so values that push didn't carry (such as the odometer decimal or tyre pressures) could fall back to the older REST copy until the next full snapshot, and the MQTT data sensor briefly lost raw signals. Pushes now build on the previous ones.

## [0.4.7-beta6] - 2026-12-10

One diagnostics addition, to find out whether the S07's live MQTT position can drive the location tracker between polls.

### Added

- **S07 location check in the diagnostics download.** With live MQTT on, a new `location_check` section compares the position the car pushes over MQTT with the one in its REST data, without including either: only the distance between them in metres, the distance under a few common alternative encodings (scaled integers, swapped latitude and longitude), the GPS time difference and the format of each value. Distances over 50 km show only as "over 50 km", so the section can't hint at where the car is. If the pushed position matches REST to within a few metres, a later release can update the tracker between polls.

## [0.4.7-beta5] - 2026-12-10

A location tracker for the S07, a tidier Configure dialog with a proper Reconfigure option, and fixes found from a night of beta4 on a real S07.

### Added

- **Location tracker for the S07.** The S07 (`protocolType: TLV`) reports its GPS position in its REST condition, confirmed on an Australian S07 with location sharing on. It now gets the same Location device tracker as the S05, updated with each poll. The live MQTT pushes also carry a position, but its encoding hasn't been checked against REST yet, so it isn't used. The "location permission is off" repair and the **Location permission QR URL** option now apply to the S07 too. The E07 reports no location and still gets no tracker.
- **Reconfigure.** Logging in again is now **Reconfigure** in the integration's three-dot menu, using the same login steps as setup. It registers a fresh session and command-signing key for the same car and keeps the entities and settings.

### Changed

- **Configure only shows settings that apply to the car.** On an E07, the vehicle refresh interval, control PIN, remote commands, live MQTT and location QR settings are hidden, since they do nothing there. Hidden settings keep their stored values. If the integration isn't loaded, every setting is shown.
- **The "Reauthenticate now" tickbox is gone** from Configure. Use Reconfigure instead.
- **Shorter Configure text.** The remote commands and live MQTT descriptions no longer list what each model supports, and the live MQTT option is now just "Keep a live MQTT connection". Updated in all five languages.

### Fixed

- **S07 live values no longer flip back every 5 minutes.** The vehicle refresh (and the follow-up after a command) replaced the car's data with the plain REST copy, dropping the live MQTT values and raw signals until the next push. The MQTT data sensor went Unknown for a second each time, and overnight the odometer switched between 18333 and 18333.3 km 83 times. Every update now goes through the same merge as the regular poll.
- **The S07 odometer keeps its decimal.** REST reports whole kilometres while MQTT has tenths, so a newer REST poll swapped 18333.3 for 18333 until the next push. When REST has the same reading rounded down, the live decimal is kept. A real change from REST still wins.
- **Live MQTT recovers straight away when the login session expires.** When the app login expired overnight, the live session kept retrying with the dead token (about 18 rejected calls in 40 seconds, all `APIGW_-1_7_01_004`) until the next REST poll refreshed it. It now refreshes the login itself (at most once an hour) and reconnects.
- **The diagnostics endpoint checks now run on an S07 with live MQTT on.** They were skipped whenever the data source was "rest + live mqtt".

## [0.4.7-beta4] - 2026-12-09

Fixes found running beta3 on a real S07 in Home Assistant, plus less history noise from two diagnostic sensors.

### Fixed

- **High beam, low beam, position lamp and turn signals no longer show "Light detected" when the car has no reading.** The car reports `3` for a lamp it has no valid reading for (the AU S07 sends it for every lamp while parked, over REST and MQTT alike), and any non-zero value used to count as on. A `3` now shows as unknown. The entities are still created for a car that only ever reports `3`.
- **The S07's MQTT data sensor no longer drops to Unknown between pushes.** When a REST poll was newer than the last live push, the raw MQTT signals were dropped along with the pushed fields until the next push about 30 seconds later. The newer REST values still win for the mapped fields, but the latest raw signals are now kept.
- **Altitude, heading and GPS time are now redacted** on the MQTT data and SDA data sensors and in the diagnostics download, like latitude and longitude already were. Affects the S05 too.

### Changed

- **"Raw condition data" no longer writes its attributes to the recorder.** They hold the whole condition, location included, and change on every poll and push. They still show live on the entity; only the history database stops keeping them. The sensor is still disabled by default.
- **"Vehicle data timestamp" is now disabled by default for new installs**, since it changes on every poll and push. Existing installs keep it as it is; to stop its history and logbook entries, open it, go to Settings and turn off Enabled.

## [0.4.7-beta3] - 2026-12-09

Live MQTT updates for the S07, confirmed on an Australian car, plus a keepalive fix that stopped every live MQTT session (S05 included) from dropping after about 90 seconds. To try it on an S07, turn on **Keep a live MQTT connection** under the integration's Configure options. It's off by default, and nothing changes for S07 owners who leave it off.

### Added

- **Live MQTT updates for the S07 (opt-in).** The "Keep a live MQTT connection" option now also works on an S07 (`protocolType: TLV`), not just the S05. Confirmed on an Australian S07: the CA broker pushes a condition report about every 30 seconds while the car is awake, as plain JSON in the same envelope the S05 uses (not binary TLV, despite the name). Only the fields whose values were checked against the REST condition on that car are updated live: doors, front locks, lights, tyre pressures, range, odometer, power status and window positions. They're merged on top of the REST data, so SOC, charging, climate, seats and the boot still come from the normal poll, which keeps running underneath. Signals with different encodings over MQTT (boot `3`, seats `6`, steering-wheel heat, rear locks, charge status) are deliberately left out. The session only listens: it never sends a condition request, wake or command to the car. Prompted by the TLV probe in [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) v1.9.2-b2.
- **"MQTT data" sensor for the S07.** With live MQTT on, every signal the S07 pushes that no entity reads yet (vehicle speed, pack voltage and current, cabin temperature and humidity, and any sentry-mode, power-save or warning-light signals your car sends) shows on this diagnostic sensor and in the diagnostics download, same as on the S05. The diagnostics download also says whether the car is a TLV car and which CA gateway it uses.
- **New developer notes, [docs/mqtt-app-findings.md](docs/mqtt-app-findings.md).** What the S07 sends over MQTT and how it compares with REST, the 90 signals in the app's MQTT model that the AU S07 didn't send (sentry mode, power save, warning lights and more), and the endpoints tried.
- **Live MQTT health in the diagnostics download.** A new `live_mqtt` section shows whether the option is on, how many sessions completed, how many pushes arrived and when, and the last error (for example `APIGW_-1_7_01_004` if the CA gateway rejects the token). On an S07 in another region, turning the option on and downloading diagnostics after a few minutes answers whether that region has a broker, without a separate probe.

Which raw-signal sensor each car gets, as of this release:

| Car | Protocol | Raw-signal sensor | When it's created |
|---|---|---|---|
| S05 | `MQTT` | MQTT data | Always: the S05 gets its condition over MQTT on every poll |
| S07 | `TLV` | MQTT data | Only with **Keep a live MQTT connection** on, since the S07 otherwise polls over REST |
| E07 | `SDA-MQTT` | SDA data | Always: its condition comes from the SDA endpoint. The live option doesn't apply yet |
| Other cars | REST | None | Only the Raw condition data sensor (disabled by default) |

### Fixed

- **MQTT setup on APAC accounts now uses the Singapore CA gateway.** `getConnConf` and `getAuthTokenByUserId` always went to the European CA host, which rejects an Australian account's tokens with `APIGW_-1_7_01_004 invalided token`. APAC accounts now use `ca-m.iov.changanauto.sg`, from the app's ASEAN environment as documented by [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT). The other clusters are unchanged.
- **The CA gateway now also tries the full login token.** After the cacToken and the access-token half, the full token as stored (`Bearer <access>|<cac>`) is tried too. It was the only one the AU account's CA gateway accepted. Whichever works is remembered, as before.
- **Live MQTT sessions no longer drop after about 90 seconds.** The connection told the broker to expect a ping every 60 seconds but never sent one, so the broker closed it partway through every 4-minute cycle, which counted as an error and triggered a backoff. It now pings every 30 seconds. This affected the S05 too. Confirmed with a 150-second session on an S07.

### Changed

- **Licence notes corrected.** Credits for danperks/ha-deepal no longer say "(MIT)": that repository has never published a licence. NOTICE.md and the README now say the MIT licence in LICENSE covers this project's own work, and that code from danperks/ha-deepal, kobizz/ha-deepal and DylanTusler/ha-deepal stays its authors'.
- **The README now explains this is version 2 of [BeauGiles/ha-deepal](https://github.com/BeauGiles/ha-deepal)**, the original read-only, token-based integration, rebuilt on danperks/ha-deepal for account login and remote control.

## [0.4.7-beta2] - 2026-12-01

A new experimental control (Front defrost), plus removing three sensors that only ever duplicated a Config entity's own state - both unrelated to the diagnostics-probe work in 0.4.7-beta1.

### Added

- **New experimental `Front defrost` switch (REST/S07 only).** Sends a `defrost`/`enabled` command to the captured `control/defrost` endpoint - a real path in the official app (v1.12.0), next to a real `frontDefrostWithIsOn:` toggle method in its UI layer, so (unlike `control/fota-plan`) not believed to be dormant. The exact request shape is ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), built on the same signed-command pattern already proven for doors/windows/trunk - but unconfirmed end-to-end on a real car, same as that fork's own note. The switch's state reads the existing `hvac.defrostStatus` telemetry field. Please report back either way once you've tried it.

### Removed

- **The "Max charge limit", "Charging schedule start time" and "Charging schedule end time" Diagnostic sensors.** Each was a read-only mirror of a Config entity you already have (the Charge limit number, and the Charging schedule start/end Time entities) - the same value, just duplicated onto a plain `sensor.*` entity. The Charging schedule switch's own equivalent mirror was already removed for the same reason back in 0.4.5. **If you used one of these three in a dashboard or automation**, point it at the Config entity's own state instead (`number.*_charge_limit`, `time.*_charging_schedule_start_time`/`_end_time`) - orphaned entities can be removed from Settings → Devices & services → Entities.

## [0.4.7-beta1] - 2026-12-01

A prerelease since most of this bundle is untested on a real S05 or E07: several new diagnostics probes for both (plus S05 probing being extended there at all), a removal of three probes that turned out to be malformed command attempts rather than reads, a new "MQTT data" sensor for S05 matching the E07's existing "SDA data" one (both now enabled by default), and a README section documenting exactly what's confirmed vs. still untested per vehicle type.

### Added

- **Several more read-only diagnostics probes, found in the official app's binary (v1.12.0).** For REST (S07): `charge/plans`, `car/detail`, `car/get-vehicle-model`, `car/setting`, `shares/vehicle-permissions`. For SDA (E07): `vin-charge/list` and `vin-charge/status` (the E07 currently has no charge-schedule visibility at all - these look like the equivalent of the S07's `chargePlanList`), `my-car-list`, `my-device-list`, `car-auth/get-car-auth-list`, `pin/get-pin-status`, and `res/ota/list`. All query-style endpoints, not actions - nothing in the integration acts on any of their results.
- **Diagnostics probes now also run for S05 (MQTT) vehicles, not just REST (S07) and SDA (E07).** These REST endpoints look account/vehicle-level, independent of the live MQTT telemetry transport - but this was never actually confirmed on a real S05, since nobody has tested this fork on one. This is the only way to find out.
- **New "MQTT data" sensor (S05), matching the existing "SDA data" sensor (E07).** Its state is how many raw signals the car reports that no entity reads yet, with each one as an attribute - useful for spotting something new, or for working out what a given raw value means. Both are now **enabled by default**, not opt-in, while S05/E07 support is this early-stage; revisit once either is confirmed working and more owners are running this normally.

**What a diagnostics download now checks for an S05 or E07 driver, specifically:**
- **S05:** every probe REST (S07) already got - `function-config` (v1 and v2), `condition` v2, `departure-plans/plan-list`, `ota/check-latest-version`, `charge/plans`, `car/detail`, `car/get-vehicle-model`, `car/setting`, `shares/vehicle-permissions` - none of which have ever been tried against a real S05 account before. Also includes the normal `raw_mqtt`/`unmapped_signals` fields already captured (unchanged), now matched by the new live "MQTT data" sensor above.
- **E07:** the six probes it already had (`function-list`, `last-event`, `mqtt-server-config`, `ota/get-task`, `ota/get-progress`, `ota/get-upgrade-history`) plus the seven new ones this release (`res/ota/list`, `vin-charge/list`, `vin-charge/status`, `my-car-list`, `my-device-list`, `car-auth/get-car-auth-list`, `pin/get-pin-status`) - all thirteen untested on a real E07, since no diagnostics download with any SDA probe has ever been shared (see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5)).
- **Neither** gets the REST-only `firmware_version` or `ota` (OTA status) fields - those stay gated to REST (S07) only, unchanged by this release. If `ota/check-latest-version` (S05) or any of the OTA-related SDA probes (E07) turn out to return a usable version string, that's the path to adding the device's Firmware/software version for those vehicles too.

### Removed

- **The `fota_plan`, `charge_validity`, and `departure_plans_validity` diagnostics probes.** They looked like reads but turned out to be unsigned attempts at real car-control commands - [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT)'s independently reverse-engineered SDK shows `charge/validity` and `departure-plans/validity` enable/disable a plan by ID, and `control/fota-plan` schedules an OTA install appointment, all through the same signed-command path this integration's real control methods use. They always failed (missing required fields, no signature), so nothing changes for anyone - but a "Download diagnostics" button shouldn't be silently attempting car-control commands, even malformed ones. See [issue #74](https://github.com/BeauGiles/ha-deepal-cloud/issues/74) for the confirmed payload shapes, kept on file in case these become real, explicit services later.

## [0.4.6] - 2026-11-29

Stabilizes the `0.4.6-beta1`/`beta2`/`beta3` prerelease series as a normal release - the 53-country login expansion, several new diagnostics-only probes, the `power_status` label fix, and the legacy `token_invalid` cleanup below are all unchanged from those betas. This release adds one more thing on top:

### Added

- **The car's firmware version now shows on the device's "Device info" card, as "Firmware".** Promoted from the `ota_current_version` diagnostics probe added in 0.4.6-beta3, now confirmed on a real S07 (`ota/current-version` returns `{"prettyVersion": "Deepal OS 2.5.2.1"}`). Fetched alongside the existing OTA status call, REST (S07) only - closes the gap noted since 0.4.5 that nothing exposed an explicit version number. Not fetched for MQTT (S05) or SDA (E07) vehicles.

## [0.4.6-beta3] - 2026-11-29

A mix of diagnostics exploration and a labeling fix: four more read-only probes found in the app binary, a corrected "Power status" label, and a startup cleanup for anyone migrating from the old `BeauGiles/ha-deepal`.

### Fixed

- **"Power status" no longer shows "Idle"/"Drive".** `vehicleStatus.powerStatus` is a power/ignition state, not a gear or drive-mode indicator - it reads "on" whenever the HV system is awake (driving, parked with accessories on, pre-conditioning, etc.), not only while actually driving. Now labeled "Off"/"On" to match, per [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), which reverse-engineered this field with a real test suite. The actual gear/drive state lives in the separate, still-undecoded `vehicleStatus.gearSignal` field ("Gear signal" sensor) - `vehicleStatus.status` ("Vehicle status") also remains undecoded, unchanged by this release.
- **A stale "token_invalid" repair issue left over from the old `BeauGiles/ha-deepal` (a different, earlier repo, sharing this same `deepal` domain) is now cleared on startup.** That integration created the issue on a token failure but never deleted it again on success, so anyone who migrated from it could be stuck with it forever. This integration never creates that issue itself; clearing it is a no-op for everyone else.

### Added

- **Four more diagnostics-only probes, found in the official app's binary (v1.12.0).** `charge/validity` and `departure-plans/validity` look like feature flags for whether charge-schedule and departure plans are supported at all on this car - separate from the plans themselves, and might explain why `departure_plans` reports an empty list. `ota/check-latest-version` and `ota/current-version` sit next to `ota/get-upgrade-status`, which this integration already uses for the OTA sensor block; `check-latest-version` is read-only, unlike `control/fota-plan`, so more likely to actually return data. All four are query-style endpoints, not actions - nothing in the integration acts on any of their results.

## [0.4.6-beta2] - 2026-11-29

Two more speculative, read-only additions on top of beta1's country expansion - no changes to anything already working.

### Added

- **New experimental service: `deepal.send_test_ac_command` (REST/S07 only).** Sends a raw, guessed `command` value to the air-conditioner control endpoint - keeping everything else the same as a normal AC-on command - so undocumented command strings found in the official app's code (rapid cooling/warming, pre-defrost, air purification) can actually be tried against a real car. Nothing in the integration sends anything but the proven `"air"` command on its own; this is purely an investigation tool, target it from Developer Tools the same way as any other service.
- **New diagnostics-only probe: `control/fota-plan`.** Checks for a scheduled firmware-update plan. Found in the official app's compiled client method table (`controlFotaPlan`), grouped with other car-control methods this integration already uses - but no screen in the app itself appears to call it, so it may be dormant. Nothing in the integration acts on the result; reported for visibility only.

## [0.4.6-beta1] - 2026-11-29

A big expansion of the login country list, grounded in Changan's own API rather than guesswork, plus one new speculative diagnostics probe. Released as a prerelease since the country-list expansion is large and almost entirely unverified end-to-end - please report back if login works (or doesn't) for a country new to this release.

### Added

- **New diagnostics-only probe: `departure-plans/plan-list`.** Reports whether your car has any scheduled cabin pre-conditioning plans - separate from the charge-schedule plans already used elsewhere. Found in the official app binary (v1.12.0); nothing in the integration acts on the result yet. If your car actually has plans configured, this is the first step toward exposing them as a real feature - please share a diagnostics download if you see data here.
- **53 more login countries added, across three brand-new clusters.** Every country and cluster below was confirmed by calling Changan's own `intl-app-auth/api/country/register-list/v2` endpoint directly (no account needed) against each cluster's host, and cross-checking the host URLs against the official app binary - not just copied from another integration's guesswork.
  - **European cluster (+22):** Albania, Bosnia and Herzegovina, Bulgaria, Croatia, Cyprus, Czechia, Denmark, Estonia, Finland, Hungary, Iceland, Latvia, Lithuania, Malta, Montenegro, North Macedonia, Poland, Romania, Serbia, Slovakia, Slovenia, Sweden and Turkey. Norway (`NO`, +47) was already added, ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT).
  - **Singapore cluster (+5):** Cambodia, Laos, Nepal, Pakistan and Sri Lanka.
  - **Mexican cluster (+7):** Brazil, Chile, Colombia, Costa Rica, Ecuador, Mexico and Peru. First ported from Sunek0/ha-deepal-alternative (MIT); the register-list call confirmed all seven and added the one they were missing, Ecuador.
  - **Gulf cluster (new, +8):** Bahrain, Egypt, Iraq, Jordan, Kuwait, Oman, Qatar and the United Arab Emirates.
  - **Saudi Arabia (new, +1):** its own cluster, separate from the Gulf one above.
  - **CIS cluster (new, +9):** Armenia, Azerbaijan, Belarus, Kazakhstan, Kyrgyzstan, Moldova, Russia, Tajikistan and Uzbekistan. This cluster's register-list advertises mobile/SMS login only, unlike every other cluster's email-or-mobile - login may behave differently here.
  - None of the above have been confirmed working end-to-end (login, vehicle linking) through this integration - only that the country belongs to that cluster. See the README's Supported Regions section for the already-confirmed countries.

## [0.4.5] - 2026-11-27

More findings from the same live S07 install that reported 0.4.4's bugs, this time from its diagnostics download. **If you had the "Charging schedule enabled" binary sensor, it's removed by this release** - Home Assistant will show it as unavailable; delete it from Settings → Devices & services → Entities if you'd like it gone from the entity list too. Anything that used it (automations, dashboards) should switch to the Charging schedule switch entity instead, which now carries the same extra details as attributes.

### Fixed

- **"Reported charging current" is now derived from AC/DC when the car never sends the combined field.** Confirmed from a real S07's diagnostics: `acChargeCurrent`/`dcChargeCurrent` are present but the plain `chargeCurrent` field is never sent at all. The sensor now falls back to whichever of the two is actually reporting a non-zero current, and is created for cars that only ever report the breakdown.
- **"Remaining charge time (H:MM)" now shows "Not applicable" instead of Unknown when the car has no current estimate** (the cloud's `8191` sentinel, seen whenever the car isn't charging). The plain-minutes sensor still shows Unknown for the same case - it has a device class and unit, so it can't carry free text, unlike the H:MM one.
- **The Location device tracker was never actually gated to S05 - only the repair issue was, in 0.4.4.** A real S07's raw REST condition response carries its own top-level `locationGeo` block (same root cause as the repair fix above), so checking the data alone isn't enough. The entity itself is now gated the same way the other S05-only platforms are.

### Changed

- **Removed the "Charging schedule enabled" binary sensor.** It duplicated the Charging schedule switch's own on/off state exactly, with no control of its own. Its extra attributes (plan ID, start/end switches, weeks, time zone, etc.) moved onto the switch entity, so no detail is lost - only the redundant entity itself is gone.

## [0.4.4] - 2026-11-27

Urgent bugfix release. Reported directly from a live 0.4.3 S07 install within hours of that release going out - see below.

### Fixed

- **"Deepal location permission is off" repair fired for every vehicle, not just the S05 it's meant for.** The S07's raw REST condition response carries its own top-level `locationGeo` block (not something this integration maps there itself), which the 0.4.3 location-permission check read without first confirming the vehicle actually uses MQTT. Now gated the same way the location device tracker already is, and clears any issue a non-S05 vehicle was mistakenly given.
- **Opening that repair for the first time crashed with a 500 error.** Home Assistant's repair-flow manager calls the flow's init step with its own data dict (not a form submission), and the flow forwarded it straight into the step that reads the submitted QR URL, raising `KeyError: 'qr_auth_url'` before the form ever showed. The existing command-reauth repair already avoided this; the location-permission one now does too.

## [0.4.3] - 2026-11-27

More experimental, opt-in S05 features, a new service, a login quality-of-life fix, and an entity-layout cleanup. **S05-specific features added since 0.4.2 are still untested on a real S05** - released as stable because the S07/E07 paths this fork was built against are unaffected (the only change there is the entity-category/naming cleanup below, which doesn't touch any entity's data or control logic). **If you have an S05 or S05 PHEV, please try these out and report back.** Home Assistant 2026.3.0 or newer is still required.

### Added

- **Lowest/Low tyre pressure sensor pair, built in.** A `Lowest tyre pressure` sensor and a `Low tyre pressure` binary sensor are now created for every vehicle that reports any tyre pressure (not just the S05-only per-wheel warning flags) - the same thing a `min_max` + `threshold` helper pair would otherwise need, by hand, per vehicle. The warning threshold defaults to 230 kPa and is configurable per vehicle under **Configure** (`Low tyre pressure warning threshold`).
- **S05 vehicle location device tracker and QR location authorisation (experimental, opt-in).** The head unit only shares GPS location once its Privacy → Location permission QR is authorised - through the integration's Configure dialog, a repair that's raised while sharing is off, or the new `deepal.authorize_qr` service. Once authorised, a Location device tracker exposes the car's coordinates plus altitude, heading, satellite count, GPS time and whether sharing is on; a live latitude is still reported even when longitude happens to be exactly 0. **S05 only** (literal `MQTT`, not the E07's `SDA-MQTT`) - nothing maps an equivalent GPS field for the S07's REST condition or the E07's SDA condition, so the tracker stays unavailable on those. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal). **Completely untested on a real S05** - there is still no S05 owner testing this fork.
- **`deepal.set_charge_window` service.** Sets the charging schedule's start and end times in one call, keeping the current start/end switches as they are - the existing switch and Time entities always set both switches together, so there was no way to change just the times without also forcing the schedule on. Target the Charge Schedule switch entity. `control_charge_schedule` in `api.py` now accepts `start_enabled`/`end_enabled` independently of `enabled` to support this. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).
- **"Start over" checkbox on the email and SMS code steps.** If a code expires or never arrives, you can now tick "Start over" on the code-entry step to go straight back and request a new one, instead of cancelling the whole config flow and starting from scratch. The code field is optional when ticked. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

### Changed

- **Entity categories and naming audit.**
  - `Charging status` (was `Charge status`, Diagnostic) and `Power status` (Diagnostic) are promoted to primary Sensors-card entities.
  - `Cabin air quality index` (renamed from `Cabin Air Quality Level`) is likewise promoted out of Diagnostic.
  - The `Refresh vehicle data` button is no longer marked Diagnostic - a plain Controls-card button.
  - The charging-schedule switch, start/end time entities, and their sensor mirrors move to **Configuration** (switch/time) or **Diagnostic** (the sensor mirrors); `Max charge limit` moves to Diagnostic for the same reason (a config-echo value).
  - Several entities are renamed for consistency: `Charge Schedule*` -> `Charging schedule*`, `*Charge Current` -> `*Charging current`.
  - **Every entity name now follows Home Assistant's sentence-case convention** (e.g. `Front left door`, not `Front Left Door`) instead of Title Case, matching current Home Assistant style guidance. Internal keys/translation keys/unique IDs are unchanged - only the displayed name moves.

### Documentation

- **Belgium login region moved out of "unverified".** [danperks/ha-deepal](https://github.com/danperks/ha-deepal) reports Belgium working on the same European cluster this integration uses, and notes that Netherlands-delivered vehicles are often registered under Belgium (`BE`) rather than the Netherlands - a Dutch-dealer account that gets "Account not registered" under the Netherlands can succeed under Belgium instead. Not yet confirmed through this integration itself, so it's called out on its own line rather than moved into "Confirmed working".

## [0.4.3-beta2] - 2026-11-27

**Beta.** One more experimental, opt-in S05 feature (cabin climate, seat heating/ventilation and steering-wheel heating over MQTT), plus a concurrency fix for the live MQTT session added in 0.4.3-beta1. Install it from HACS with **Redownload → Show beta versions**. **Still no S05 or S05 PHEV owner has tested any of the S05-specific work in this fork** - if you have one, please try it and report back. Home Assistant 2026.3.0 or newer is still required.

### Added

- **S05 remote cabin climate, seat heating/ventilation and steering-wheel heating (experimental, opt-in).** Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal), who describe it as having had "limited live use" so far. The Cabin Climate entity, the four seat heating/ventilation Number entities and the Steering Wheel Heating switch, previously S07-only, now also appear for an S05 (literal `MQTT`, not the E07's `SDA-MQTT`) once remote commands are enabled - both the BEV and the PHEV, unlike the charge-schedule entities from 0.4.3-beta1. Each uses a different `Cnr_*` MQTT command per function (`Cnr_DrACTemp`/`Cnr_AllAcOff` for climate, `Cnr_DrSeatHeat`/`Cnr_PsgSeatHeat`/`Cnr_DrSeatVent`/`Cnr_PsgSeatVent` for seats, `Cnr_TxSteeringHeat` for the steering wheel) rather than the REST commands the S07 uses. **Completely untested on a real S05 here** - there is still no S05 owner testing this fork.

### Fixed

- **The periodic poll, a command, and the live MQTT session (0.4.3-beta1) no longer race for the same MQTT connection.** The broker only accepts one connection per client id, and all three used the same one independently: the normal poll on an S05 runs over MQTT every scan interval regardless of the live session, and any command (lock, windows, boot, or the new S05 BEV charge-schedule writes) does too. With the live session enabled, any of these could open a second connection while the live session's was still open, which a real broker would be expected to reject or disconnect one of. A new `DeepalClient._mqtt_exclusive_connection()` now serializes all three; the live session additionally watches for a pending request and ends its current cycle early (checked at least every `MQTT_LIVE_YIELD_CHECK_SECONDS`, 5s) instead of holding the connection for the rest of its ~4-minute budget. Found by reading how [danperks/ha-deepal](https://github.com/danperks/ha-deepal)'s own newer live-MQTT work handles this same problem, not from anything observed on a real car - still no real S05 to test this against.

## [0.4.3-beta1] - 2026-11-24

**Beta.** Four new, experimental, opt-in features for the **S05**, none of them tested on a real S05 yet, plus a general fix for the vehicle photo. Install it from HACS with **Redownload → Show beta versions**. **If you have an S05 or an S05 PHEV, please try these out and report back** - this is the first real S05-specific work since the fork started, and it needs real-car feedback to go further. Home Assistant 2026.3.0 or newer is still required.

### Added

- **Live MQTT telemetry session for the S05 (experimental, opt-in, off by default).** A new "Keep a live MQTT connection" option keeps one MQTT connection open and pushes every telemetry update the car sends between the normal polls, instead of waiting for the next one. Built on the same connect/login/subscribe sequence the existing one-shot MQTT read already uses, just kept open and reading for ~4 minutes per cycle (reconnecting immediately after) instead of returning after the first report; no new keepalive/PINGREQ handling was needed as a result. The regular poll keeps running on its own schedule underneath this either way, so a live-session outage or simply leaving the option off never makes data go stale beyond the usual poll interval. **Literal `MQTT` vehicles only (S05).** The E07 also matches `vehicle_uses_mqtt` internally (its `protocolType` is `SDA-MQTT`), but this is explicitly excluded from it, since it isn't known to work there yet. **Untested on a real S05.**
- **Charge schedule for the S05 BEV (experimental, opt-in).** The Charge Schedule switch and the Charge Schedule Start/End time entities, previously S07-only, now also appear for an S05 BEV once remote commands are enabled. The car's own `chargePlanList` is REST-only (not in the MQTT telemetry), so the coordinator now overlays a REST condition read onto the MQTT one whenever commands are enabled, best-effort: a failed overlay only hides these entities, it doesn't affect telemetry. Like the existing S07 switch/time entities, they need a schedule plan to already exist (set once from the official app) before Home Assistant can read or change it. **Deliberately excluded:** the S05 PHEV, whose schedule plan behaves differently (the app edits one fixed "plan 1" in place rather than replacing it) and isn't implemented here yet; also the E07, which has no remote commands at all. **Completely untested on a real S05** - there is currently no S05 owner testing this fork. Please report back if you try it.
- **Fuel sensors for the S05 PHEV** (Fuel Level, Fuel Volume, Fuel Range). `api.py` now maps the car's `remainingFuel`/`fuelLeftover`/`remainedOilMile` MQTT fields. Raw field names and the real captured values (27 L at 53% on a live S05 PHEV) come from Sunek0/ha-deepal-alternative (MIT). No tank-capacity sensor is added, matching their own finding that the car never reports one. These stay hidden on a BEV, S07 or E07, which have no fuel data at all. Read-only; charge-schedule and other PHEV-specific controls are a separate, later piece of work.
- **Tyre-pressure-warning sensors (S05 only).** `api.py` already parsed the car's per-wheel `lfPressureWarning`/`rfPressureWarning`/`lrPressureWarning`/`rrPressureWarning` flags from S05 MQTT telemetry, but nothing read them. Four new binary sensors (Front Left/Right and Rear Left/Right Tyre Pressure Warning) expose them. They stay hidden on S07 and E07 cars, whose condition data has no such field; those models only have the four raw pressure sensors.

### Fixed

- **The Vehicle Image now keeps showing the last real photo across a failed or slow refetch**, instead of dropping straight to the bundled Deepal logo. The cloud's image URL can change (it looked hash-obfuscated/session-scoped), and if the new URL's fetch failed or didn't finish quickly, the entity used to show the generic logo even though it already had a perfectly good photo. It now only falls back to the logo when there has never been a successful fetch at all (idea from Sunek0/ha-deepal-alternative, MIT).

## [0.4.2-beta1] - 2026-11-19

**Beta.** Mostly groundwork for the E07 (diagnostics probes and a sensor that lists signals nothing reads yet), plus a Home Assistant 2026.11 deprecation fix and some hardening. Install it from HACS with **Redownload → Show beta versions**. **E07 owners:** please press **Download diagnostics** on the Deepal integration page after updating (ideally while the car is charging, and again just after a drive) and attach the file to your issue. It is redacted, but please skim it first. Home Assistant 2026.3.0 or newer is still required.

### Fixed

- **One impossible reading no longer risks a whole refresh.** A value of `NaN` or `Infinity` in a report is now unknown (before, `Infinity` could raise an error while reading an integer), and a state of charge or charge target outside 0-100 (such as the `255` "invalid" marker) is unknown instead of 255 %. On the E07, an invalid `VIUSocDisp` now falls back to `BcuSocDisp`. Cabin humidity of exactly 0 is treated as "no reading" (Sunek0 saw this alternate with real values on a parked PHEV); a real cabin is never at 0 %. These are precautions based on another integration's observations, not something seen on an S07 or E07 here.
- **Home Assistant 2026.11 deprecation warning for the cabin climate entity.** Home Assistant now wants `native_temperature_unit`, `native_current_temperature` and `native_target_temperature` and will stop accepting the plain names in 2027.11. The climate entity uses the native names on Home Assistant 2026.11 or newer and keeps the plain names on older versions, so the minimum Home Assistant version is unchanged. No change to behaviour or entity IDs.

### Added

- **E07 firmware-upgrade probes in the diagnostics download.** For SDA-MQTT cars, `endpoint_probes` now also holds read-only GETs of the three firmware-upgrade endpoints the official app (v1.12.0) has: the current task (`ota/get-task`), its progress (`ota/get-progress`) and the upgrade history (`ota/get-upgrade-history`, first five entries only). Unlike the last-event and server-config probes, these show **values** so the status codes can be learned; web links in them are cut at the `?` so signed links do not leak. The E07 has no OTA status sensor today (it shows unknown). Method and query are a best guess, so a failure is reported as text and is itself useful. Nothing uses the results yet.
- **SDA Data sensor (E07).** A diagnostic sensor, disabled by default, whose state is the number of E07 signals the car reports that no entity reads yet, and whose attributes are those signals, one flat attribute per signal (for example `BcuBattTMax`), so they can be used in templates with `state_attr()`. VIN, plate, location and ids are redacted. Values are the car's raw numbers: units and scaling are not confirmed. The attributes are kept out of the recorder history. When a signal gets its own entity it drops out of this sensor.
- **E07 endpoint probes in the diagnostics download.** For SDA-MQTT cars, `endpoint_probes` now holds read-only GETs of three E07 endpoints the official app (v1.12.0) has: the function list (`app-func/get-function`), the last event (`car-event/last`) and the MQTT server config (`car-ctrl/get-mqtt-server-config`, the broker the app uses for E07 remote controls). The last event and server config report **structure only (field names and types, no values)** because they may hold credentials or location. Method and query are a best guess; nothing uses the results. This is groundwork for the E07 remote controls, which still need real responses and a captured command to build.
- **Endpoint probes in the diagnostics download (S07 / REST cars only).** The download now includes `endpoint_probes`: read-only calls to the app's `vehicle/function-config`, `function-config/v2` and `vehicle/condition` v2 endpoints, with each result or error. These exist in the official app (v1.12.0) but the request and response shapes are unconfirmed, so nothing in the integration uses them yet; they are only reported so real responses can be collected. Failures never break the download.
- **Model code in the diagnostics download** (`detection.mqtt_model_code`), read from the MQTT message envelope of S05-style cars. It tells an S05 EV (code ending `BEV`) from a PHEV (`HEV`) in bug reports. It is only recorded; nothing acts on it. Empty when the car sends none.
- **Plainer messages when a remote command fails.** When the vehicle rejects a command with only a numeric result code and no text, the error now says what the code means (for example "Previous Command is executing; please try again later (3006)"). The wording comes from the official app's own English strings (v1.12.0): about 40 vehicle result codes and 50 vehicle-related cloud error codes. The vehicle's own message always wins, the code is always shown, and unknown codes behave as before. **These meanings are not yet confirmed against live responses from a car**, so please report any code that looks wrong.

## [0.4.1] - 2026-10-27

Adds **Spanish, Portuguese, Italian and Dutch** setup screens, **eight more European countries**, **more and state-aware icons**, S05 charging fixes, and a test that keeps the diagnostics download free of secrets. **Requires Home Assistant 2026.3.0 or newer.**

### Upgrade notes

- **Requires Home Assistant 2026.3.0 or newer** (was 2025.1.0 in `hacs.json`, which was never tested). 2026.3 is when Home Assistant started reading an integration's own brand icons. If you are on an older version, HACS will stop offering updates until you upgrade Home Assistant.

### Added

- **Hint on the SMS code step** to cancel and use email login if no SMS arrives. A Spanish integration reports Deepal stopped delivering login SMS codes in September 2026 (European gateway; not confirmed for other regions). Phone login is kept.
- **Spanish, Portuguese, Italian and Dutch translations** for the setup and options screens and the repair dialog. Entity names stay in English on purpose, so entity IDs and the documented dashboard cards are the same in every language. These are first drafts and have not been checked by native speakers; corrections are welcome. Home Assistant uses them when your language is set to one of these, and falls back to English otherwise.

### Changed

- **Icons follow the state** for the lock sensors (locked/unlocked), the four window sensors (open/closed) and the turn signals (on/off), plus tyre icons for the tyre pressures and AC/DC icons for the charge currents. Icon choices borrowed from manuelem1984/dec_deepal's icon registry (MDI names only).
- The Lower/Raise Windows and Open/Close Boot buttons are now confirmed working on an S07 (the 0.4.0 notes listed them as untested).
- **Icons for more entities** via `icons.json` (charging, seat and steering heating, lamps, indicators, engine, defrost, schedule, gear and brake status and others), with on/off variants where a good icon exists. Entities that already set an icon in code are unchanged.
- **Eight more European countries** can be selected at login: Ireland, France, Germany, Greece, Belgium, Luxembourg, Switzerland and Austria. They use the default European cluster, as listed by other integrations, and are unverified; please report whether login works.
- The country picker, `hacs.json` and the README region lists are now alphabetical by country name, and the README groups the unverified countries by cluster.
- Internal: the country list, dial codes and regional gateways now come from one table (`countries.py`) instead of three places, and a test fails if `hacs.json` or the README disagree with it. No behaviour change.
- A test for the diagnostics download checks that tokens, PIN, keys, device/user/vehicle ids, VIN, plate, image URL, email and coordinates never appear in it. Issue templates now ask for the details needed to debug a report, and ruff runs in CI.

### Fixed

- **S05 charging (untested on a real S05; from Sunek0's v1.6.0 findings).** A new
  **charge stopped** state (`ChrgSts=5`, seen with the wallbox disabled and the
  cable still plugged in) now shows as Not Charging instead of unknown. State 5 now counts the cable as
  connected. A raw connection value of `1` is treated as unknown rather than
  plugged or unplugged, because forks disagree about it (one saw a live S05 report
  `1` with the cable in, another documents `1` as unplugged, and a PHEV can keep a
  stale `1`); `0` is not connected and `2` or more is connected. Negative charge currents (DC charging can read about -60.5 A) are shown
  as positive amps, and the 2538 A glitch is still dropped whichever sign it has.
- **S05 outside temperature** is now mapped if the car reports it over MQTT
  (`outsideTemperature` or `externalTemperature`). Spanish S05 testing suggests the
  S05 may not send it at all, in which case the sensor simply does not appear.
- The English options and remote-command descriptions no longer say S05 support is read-only, and the "Deepal remote commands need reauthentication" repair dialog shows its title instead of a raw translation key.

## [0.4.0] - 2026-10-25

Adds **Deepal E07 support (telemetry)**, **opt-in remote controls for MQTT
vehicles (S05)**, new **S07 seat and steering-wheel controls**, a **diagnostics
download**, and many mapping and reliability fixes. **Read the upgrade notes
first: some changes break automations.**

### Upgrade notes

- **Windows and Boot are now buttons, not covers (breaking).** A cover's up arrow
  means "open", which for windows means lowering them, and a stray tap is easy.
  There are now four explicit buttons: **Lower Windows**, **Raise Windows**,
  **Open Boot** and **Close Boot**, sending the same commands as before. The old
  `cover` entities are removed automatically, so any automation, script or card
  using `cover.*windows` or `cover.*boot` must switch to `button.press`. Their
  open/closed state is still available from the existing binary sensors. There is
  no confirmation prompt at integration level; use a dashboard card's tap-action
  confirmation if you want one.
- **Fewer entities on new installs.** Sensors and binary sensors are now only
  created for data the vehicle actually reports, and added later if the data first
  appears. Existing installs keep every entity already in their registry; delete
  ones you do not want (they will not return unless the car starts reporting them).
- **Left-hand-drive cars: driver and passenger seat values swap.** Front doors,
  windows and seats are now placed using the vehicle's `RHD`/`LHD` setting.
  Right-hand-drive cars (including the AU S07) are unchanged.
- **MQTT (S05) setups can now enable remote commands.** They stay off until you
  enable them with the control PIN; lock and the window/boot buttons only appear
  once commands are enabled.

### Known limitations

- **S05 remains untested.** The MQTT telemetry changes, the wake and the
  lock/window/boot commands have not been tried on a real S05 by anyone. The
  command protocol comes from kobizz's fork, where it was validated on an
  Israel-market S05. If you own an S05, please report how it behaves.
- **The Lower/Raise Windows and Open/Close Boot buttons, and the command queue,
  have not yet been tested on a real car.** The same commands worked as covers
  on the S07 before, and the queue is covered by unit tests, but nobody has used
  the new buttons end to end.
- **E07 is telemetry only**, and its charging-state mapping is inferred from one
  car's report.

### Added

- **Deepal E07 support (telemetry only).** E07s report `protocolType: SDA-MQTT`
  and read their condition from the regional SDA REST endpoint
  (`getCarConditionByCarId`), not the S05 MQTT path. Battery, range, odometer,
  charging, doors, locks, windows, climate, seats and lamps are mapped. Confirmed
  on a live AU E07; remote commands are **not** available. Tyre pressures,
  outside temperature and humidity are not mapped yet.
- **Opt-in remote controls for MQTT vehicles (S05):** door lock/unlock, windows
  and boot. Commands wake the vehicle, are published exactly once (never
  auto-retried), wait for the broker's response, and are followed by a fresh read.
  Validated by upstream only on an Israel-market S05; untested in this fork.
- **S07 seat and steering-wheel controls:** Driver and Front Passenger Seat
  Heating and Ventilation levels (0-3) and a Steering Wheel Heating switch. Not
  created for MQTT or SDA vehicles. These send real commands.
- **Diagnostics download** (device page): protocol detection, mapped telemetry,
  raw SDA/MQTT signals, signals no entity reads yet (`unmapped_signals`), MQTT
  topic structure and refresh state. VIN, plate, location and tokens are redacted.
- **Throttled wake for MQTT vehicles:** pressing *Refresh Vehicle Data* on an MQTT
  vehicle whose last report is over 2 minutes old wakes it and waits up to 60 s
  for fresh data, at most once per 5 minutes. The periodic poll never wakes the
  car. Not used for E07 (REST).
- **Any Window** binary sensor (on if any window is open), alongside Any Door.
- **Remaining Charge Time (H:MM)** sensor for dashboards.
- **Vehicle image fallback:** the picture is fetched in the background, and if it
  is missing, slow or not an image the Deepal logo is shown instead.
- **Spain, Italy and the Netherlands** login regions (default European cluster;
  not verified by this fork).
- Deepal icon and logo in `custom_components/deepal/brand/`.
- A unit-test suite (`tests/`, `pytest`, no Home Assistant needed) and a CI
  workflow that runs it.
- With "Enable redacted API logging" on, MQTT telemetry logs each decoded message
  (redacted) and the topic structure, to help support new models.

### Changed

- Commands now **queue** instead of failing with "already in progress": they run
  one at a time in order (up to 4 running or waiting, then a clear error). The
  periodic background refresh still skips while a command runs.
- Commands **stop waiting once the cloud reports success.** They used to hold
  everything for up to 30 s until the vehicle data matched. After a short grace
  period the integration asks the car for fresh data once and stops waiting,
  logging a warning if the data still shows the old state.
- **Fewer cloud calls for MQTT vehicles:** the CA connection configuration is
  reused for 11 minutes and the MQTT auth token for 1 minute, instead of both
  being fetched on every MQTT session (every poll). The cache is dropped as soon
  as an MQTT exchange fails.
- MQTT code is named generically (`mqtt_*` rather than `s05_*`): it is chosen by
  the vehicle's `protocolType`, not its model.
- Setup and reauthentication no longer force remote commands off for MQTT vehicles.

### Fixed

- **E07 charging state:** Charge Status, Charging and Charging Cable were wrong
  while charging, because the E07's charge status enum differs from the S07's.
  They are now translated using the reported currents, and "Reported Charge
  Current" is positive while charging. The mapping is inferred from one car's
  report.
- **Any Door** counted a door value the car did not report as "open"; unreported
  values are now unknown, as in the new Any Window sensor.
- **Remaining Charge Time** showed 8191 ("no estimate") on the S07 and on MQTT/SDA
  cars; it now shows unknown.
- **Rejected CA bootstrap (`invalided token`):** if the legacy `getConnConf` /
  `getAuthTokenByUserId` routes are rejected, the app's alternate routes
  (`appGetCarConfFunc`, and the `app-apigw/vot-auth` token route) are tried once
  (the alternate configuration is only used if it carries the connection info).
  A message saying the session token is invalid or expired refreshes the session
  once per hour (and saves the new tokens), then falls back to the REST
  condition. It never starts a re-login flow, which could trigger login rate
  limits. Routes from Sunek0/ha-deepal-alternative (MIT); untested on an
  affected account.
- **HTTP 429 rate limits:** the integration now stops calling the API for the
  gateway's `Retry-After` (seconds or an HTTP date; at least 1 minute, at most
  1 hour) instead of retrying every poll. A rate limit during a token refresh no
  longer turns into a re-login prompt.
- **Malformed MQTT packets** (truncated topic or packet id, bad text, a payload
  that is not a JSON object) are skipped instead of aborting the exchange.
- Command results with code `"00000"` (the REST success code) count as success.
- **REST cabin humidity** uses the tenths-of-a-percent rule already applied to
  MQTT (a raw 453 is 45.3%, not 453%).
- **"Power is not off" (result code 1032):** the car refuses some remote
  commands (seen with turning the air conditioner off, and with windows) while it
  is powered on. The error now says so and what to do (switch the car off or wait
  for it to power down), keeping the car's own message.
- **S05 accounts the CA gateway rejects** (danperks/ha-deepal issue #11: login
  works but `getConnConf` answers `APIGW_-1_7_01_004 invalided token`): the
  gateway accepts a different token as the user token depending on the account.
  The CA calls now try the cacToken first (as before) and, on an `APIGW_`
  rejection, the access-token half once, remembering whichever works. If MQTT
  telemetry still fails, the integration falls back to the REST condition (it may
  be partial) and retries MQTT with a growing delay (1, 2, 4, 8, then every
  10 minutes) instead of sending a rejected request every minute. Authentication
  errors are not hidden. Idea from danperks/ha-deepal; untested on an affected
  account.
- **S05 charging state, plug and current** (values observed on a live S05 and
  documented by Sunek0/ha-deepal-alternative): the S05's `ChrgSts` is a 0-4 enum
  (0 not charging, 1 AC plugged, 2 DC plugged, 3 AC charging, 4 DC charging), not
  the S07 codes our entities expect, so charging showed as "Unknown" and a plugged
  cable as "Not Charging". It is now translated; the AC/DC plug entities follow
  that state, so a stale connection field cannot keep a gun "plugged"; and the
  charge current is taken from the charger in use. A raw glitch the car publishes
  after a DC session (2538 A while parked) is no longer shown as amps. Untested
  on a live S05.
- **S05 cabin humidity** could read 453%: the car sends a percentage or tenths of
  a percent, so values above 100 are divided by ten and anything outside 0-100 is
  unknown.
- **Cabin Climate temperature range** is now 18-32 C (it was 16-30), and targets
  sent to the car are clamped to that range: the gateway rejects anything outside
  it with `COMMON_1_1_01_005`, which made turning the AC on fail when the car's own
  setting was out of range.
- **S05 (MQTT) payload keys:** the DC gun state is read from the payload's
  misspelled `dcDhargeGunConnectionState` as well as the correct spelling, `hood`
  is accepted as well as `hoodStatus`, and the report timestamp also looks at
  `lastUpdatedTime` and accepts epoch seconds/milliseconds. Untested on a live S05.
- MQTT command responses with result code `"000000"` count as success.
- The MQTT telemetry read no longer loads the SSL trust store on the event loop
  (Home Assistant's blocking-call warning).
- API logging also redacts licence plate and location (`Lat`/`Lng`, `location`,
  `gps`, `address`); raw signal dumps in diagnostics only redact exactly-sensitive
  names so ordinary signals are not hidden.
- Removed an unused `bluetooth` matcher and `bluetooth_adapters` dependency from
  the manifest.

### Credits

- [danperks/ha-deepal](https://github.com/danperks/ha-deepal): the base
  integration; seat/steering control requests and the ES/IT/NL regions.
- [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal): the S05 MQTT command
  protocol (lock, windows, boot), validated on an Israel-market S05.
- [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative)
  (MIT): the E07 SDA REST request shape and signal mapping, S05 payload key names,
  and the ideas behind diagnostics, the wake, the image fallback and the H:MM
  sensor. See [NOTICE.md](NOTICE.md).
- [DylanTusler/ha-deepal](https://github.com/DylanTusler/ha-deepal): Australia
  region support.
- @timalpipo: testing and detailed reports on a live AU E07.

## [0.3.6] - 2026-09-10

### Fixed

- The Charge Limit slider allowed setting as low as 50% in steps of 10. On
  the S07, the vehicle itself enforces a 60% minimum, and the official app
  lets you set any 1% increment, not just multiples of 10. Corrected the
  slider to a 60-100% range with a 1% step to match.

## [0.3.5] - 2026-09-10

### Fixed

- **Every fresh setup of this integration failed outright** with
  `ModuleNotFoundError: Platform deepal.image not found`. `const.py` has
  declared `Platform.IMAGE` since the rebase onto danperks/ha-deepal, but
  the actual `custom_components/deepal/image.py` implementing it was never
  committed; it has never existed in this repo's history. Home Assistant
  hard-fails the entire config entry when any declared platform module is
  missing, so every new install (and, on some Home Assistant core versions,
  every reload of an existing one) broke immediately on setup. Reported by
  a user unable to complete setup even after removing and re-adding the
  integration.
- Added the missing `image.py`, rendering the vehicle photo Deepal already
  supplies via the `vehicle.imgUrl` field (the same field the existing
  `img_url` diagnostic sensor already uses). Works around the fact that
  Deepal's CDN doesn't reliably send an `image/*` Content-Type header (which
  Home Assistant's built-in `ImageEntity.image_url` fetch path requires) by
  fetching the bytes directly and sniffing the image format from its magic
  bytes instead.

## [0.3.4] - 2026-09-06

Fixes from a live debugging session against a real AU-market S07 account,
where every remote command (lock, charge limit, flash, honk, charge
schedule) failed outright. Root-caused by diffing live captures of the
current official app's traffic against what this integration sent for the
same calls.

### Fixed

- **The actual root cause**: `control_charge_limit`, `control_charge_schedule`,
  and `control_flashing_honking` were the only signed commands missing
  `sign_omit_keys={"command", "rcToken"}` - every other signed command already
  excludes these two fields from the signature correctly. Without that
  exclusion, the signature was computed over fields the real app's signature
  never includes for these endpoints, so the server rejected the request
  before reaching any business logic. This reproduced identically regardless
  of account, region, or how recently the login/command-signing key had been
  refreshed.
- Bumped `DEFAULT_APP_VERSION` from `V1.11.0` to `V1.12.0` and added the
  `X-Tsp-User-Token`/`X-VCS-User-Token` headers (both set to the existing
  `cacToken`) on every authenticated request - both confirmed present on the
  real app's current traffic and previously missing from this integration's
  requests entirely.
- `check_control_code` (the control-PIN exchange) now calls
  `security-code/get-status` first, matching the real app's flow, which
  always calls it immediately before submitting the code.
- A cached `rcToken` was reused indefinitely once obtained, with no way to
  notice it had gone stale (the official app itself re-prompts for the
  control PIN roughly weekly). Commands that reuse a cached token and get
  rejected now clear it, re-exchange a fresh one, and retry once before
  giving up.
- `control_doors` accepted a `command` parameter from `lock.py` (`"lock"` vs
  `"unlock"`) but silently discarded it, always hardcoding `"command":
  "lock"` regardless of which action was requested. Live captures of both a
  real lock and a real unlock confirmed the payload needs no `command` field
  at all; removed it along with the now-unused parameter.
- The options ("Configure") dialog crashed with a 500 error on newer Home
  Assistant core versions, which turned `OptionsFlow.config_entry` into a
  framework-managed property - a custom `__init__` assigning it directly
  (the long-standing recommended pattern) now raises instead of being
  redundant. Fixed by dropping the custom `__init__` entirely.

### Added

- A "Reauthenticate now" checkbox in the options flow, and a working fix
  flow for the existing (but previously non-functional, for lack of a
  `repairs.py`) "Deepal remote commands need reauthentication" repair issue.
  Both force a fresh login - and therefore a freshly generated and
  registered command-signing keypair - without needing to delete and re-add
  the integration.

## [0.3.3] - 2026-08-23

### Fixed

- The periodic "Unavailable" flicker across every entity (roughly hourly, a
  couple of seconds each time) **was not actually fixed by 0.3.2.** Root
  cause turned out to be unrelated to network requests entirely: refreshing
  the access token calls `hass.config_entries.async_update_entry(entry,
  data=new_data)` to persist the new token, which fires the integration's
  standard config-entry "update listener" - and that listener unconditionally
  called `async_reload()` on **every** entry update, not just genuine changes
  made through the options flow. Since access tokens typically expire roughly
  hourly, this meant the entire integration - every entity - was being torn
  down and recreated from scratch each time the token refreshed, which is
  exactly what a brief "Unavailable" flicker looks like.
- Fixed by only reloading when the user's actual *options* (set via the
  options flow) have changed, comparing `entry.options` before and after
  rather than reloading on any `entry.data`/`entry.options` write. Token
  refreshes only ever touch `entry.data`, so they no longer trigger a reload;
  genuine option changes (scan interval, active refresh interval, remote
  command settings, etc.) still correctly reload as before.
- The 0.3.2 retry logic (still present in `api.py`) wasn't wrong, it just
  wasn't the actual cause of this particular symptom - transient network
  retries and unwanted config-entry reloads are two different failure modes
  that happen to look similar in the entity history graph. Keeping both
  fixes, since the retry logic is still worth having for genuine transient
  network blips.

## [0.3.2] - 2026-08-22

### Fixed

- Entities periodically going "Unavailable" for a poll cycle or two (roughly
  hourly, in scattered short blips). Root cause: every API call went through a
  single request path with no retry at all, so a single transient network
  hiccup (timeout, connection reset, brief cloud-gateway blip) would
  immediately fail the whole coordinator update and mark every entity
  unavailable until the next poll succeeded.
- Added a retry mechanism to the shared request path (`api.py`'s `_post()`,
  which token refresh also routes through): up to 3 attempts per request, with
  a non-blocking 2-second wait between attempts. Only retries transient,
  network-level failures (timeouts, connection resets). HTTP-level errors
  (401/403/4xx/5xx) are not retried, since those aren't transient and
  retrying them would only delay correct auth/error handling.
- Adapted from the retry logic originally added to the pre-rebase version of
  this integration
  ([commit 13cc8d7](https://github.com/BeauGiles/ha-deepal/commit/13cc8d7cf3e61c6685b9b6b423c298904d36c66c)),
  reworked for this codebase's single shared request method and for async
  (`asyncio.sleep` instead of a blocking `time.sleep`, which would otherwise
  freeze the whole Home Assistant event loop).

### Known limitations / deferred

- This fix covers the standard S07 cloud request path. The separate S05 MQTT
  condition-fetch path doesn't go through the same request method and wasn't
  covered by this change. If S05 users see similar "Unavailable" blips, that
  path would need the same treatment separately.

## [0.3.1] - 2026-08-21

### Added

- Login region support for New Zealand, Singapore, Malaysia, Thailand, Vietnam,
  Hong Kong, Macau, Indonesia, Philippines, and Mongolia, added alongside
  Australia to `REGION_GATEWAYS`.

### Known limitations / deferred

- **Only Australia is confirmed working.** The other nine countries added in
  this release assume they're homed on the same Singapore cluster/gateway
  (`m.iov.changanauto.sg`, `/appgw`) as Australia, on the basis that the
  original (pre-rebase) `BeauGiles/ha-deepal` integration worked for all of
  them against a single shared endpoint. That integration used a different,
  simpler auth model (manually captured bearer tokens) that didn't
  distinguish between regional clusters the way this one does, so the
  assumption hasn't been independently verified per-country here. If login
  fails for one of these regions, it likely means that account is actually
  homed on a different cluster. Flag it with the failing country and, if
  possible, a packet capture of the login request/response.

## [0.3.0] - 2026-08-21

Rebased on [danperks/ha-deepal](https://github.com/danperks/ha-deepal) (via
[DylanTusler's fork](https://github.com/DylanTusler/ha-deepal)) in place of the
earlier standalone version of this integration, to pick up account-based login
(no more manually capturing tokens with a proxy tool), full remote vehicle
control (locks, windows, boot, climate, charge limit/schedule, lights, horn),
and Deepal S05 support alongside the existing S07 telemetry. Credit to
danperks and DylanTusler for that base. Everything below was added, changed,
or fixed on top of it.

### Added

- Vehicle image entity (`image.py`) showing the car's photo. The upstream fork
  only exposed the image URL as a diagnostic sensor string, with no picture
  rendered.
- VIN reported as the device's serial number in Home Assistant.
- OTA firmware update status sensor, with `stage`/`process`/`state`/`task_id`
  attributes and human-readable states ("Up to date", "Downloading N%",
  "Installing N%").
- Icons added throughout: `mdi:car-parking-lights` (Flash Lights),
  `mdi:bullhorn` (Honk Horn), `mdi:car-back` (Boot), `mdi:air-conditioner`
  (Cabin Climate Mode), `mdi:air-filter` (Cabin PM2.5), plus every icon carried
  over from the original repo (door locks, individual doors, windows, AC/DC
  charge guns).
- Enum mappings for "Power Status" (`Idle`/`Drive`) and "Charge Status"
  (`Charge Complete`/`Not Charging`/`Charging`), previously shown as raw
  numbers.

### Changed

- Entity keys renamed to mirror the real Deepal API fields (verified against a
  live captured condition payload), while display names stay in plain English
  (e.g. the boot sensor's key is `trunk`, matching `door.trunk`, but displays
  as "Boot"; `total_mileage` displays as "Odometer").
- Renamed entities to AU/UK terminology throughout: Odometer (was "Total
  Mileage"), Tyre (was "Tire"), Boot (was "Trunk"), Charging Cable (was
  "Charge Cable Connected").
- Consistent Title Case applied to every entity name.
- Every spatial entity (doors, windows, tyre pressures, seat heaters) now
  consistently orders **Front/Rear, then Left/Right**, in both keys and
  display names (e.g. "Front Left Door", `tire_front_left_pressure`).
- Dropped redundant words that just repeated the entity's own state, e.g.
  "Boot Open" → "Boot", "High Beam On" → "High Beam", "Defrost On" → "Defrost
  Status".
- Light-status sensors (high beam, low beam, position lamp, turn signals) and
  AC/DC charge current sensors moved into the Diagnostic category.
- "Vehicle Image URL" and "Raw Condition Data" (diagnostic entities) now
  disabled by default.

### Fixed

- Charge-gun connection status (both the AC "Charging Cable" and DC gun) was
  checking the wrong threshold and reporting connected/disconnected
  incorrectly.
- The "Charging" binary sensor was inverted: "Not Charging" was being
  reported as actively charging.
- The "Charge Schedule Enabled" binary sensor disagreed with the actual
  schedule switch's own on/off logic (it used an OR of two fields where the
  real switch requires both).
- The four seat heater level sensors were reading a field (`level`) that
  doesn't exist anywhere in the real API payload and always returned
  `Unknown`. Fixed to read the correct field (`heatStatus`).
- `strings.json` and `translations/en.json` were out of sync with each other
  and with the actual entity keys in code (missing entries, no `entity`
  section in `en.json` at all), a pre-existing gap in the upstream fork, not
  introduced here. Both files are now fully consistent with the code and with
  each other.

### Known limitations / deferred

- Setting a maximum AC/DC charge current (amps) isn't implemented. The app
  supports it, so the cloud API almost certainly does too, but it hasn't been
  reverse-engineered yet. It would need a fresh capture of that specific action.
- The OTA sensor doesn't expose an explicit firmware version number, only
  install state/progress. The API response hasn't been observed to include
  one.
- "Vehicle Status" (`vehicleStatus.status`) still shows a raw numeric value;
  no mapping exists to decode it yet.

### Upgrade notes

- **Entity IDs will change.** Because entity keys were renamed throughout,
  upgrading from a previous version of this integration (or migrating from
  the upstream fork) will create new entities rather than renaming existing
  ones in place. You'll need to update any dashboards or automations that
  reference the old entity IDs, and remove the old (orphaned) entities from
  the entity registry.
- `unique_id` format is `{vehicle_id}_{key}` (no `deepal_` prefix).
- The DC Charge Gun and Defrost sensors are `binary_sensor` entities (not
  plain `sensor`, as in the pre-fork version of this integration). This is
  intentional: both are genuinely boolean concepts and both have corrected
  logic as of this release.
- The old "Remote Temp Setting" sensor doesn't exist as a standalone entity
  anymore. The target cabin temperature now lives as part of the interactive
  Cabin Climate entity, since it can actually be controlled.
