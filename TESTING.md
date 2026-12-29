# Testing

What works on a real car, and what still needs checking. Last updated for 0.5.1-beta19 (2026-12-25).

**Want to help?** Try something from a **Needs checking** list, then open an issue with a **Download diagnostics** file, with **Enable redacted API logging** on under **Configure**. See [Diagnostics](docs/diagnostics.md).

The automated tests are described in [Development](docs/development.md#tests).

| Car | Tested on | State |
| --- | --- | --- |
| S07 (`TLV`) | One Australian and one UK car | Most things confirmed |
| S05 (`MQTT`) | Not in this version. Telemetry was used by earlier projects' owners in Portugal and Israel | Everything needs checking |
| E07 (`SDA-MQTT`) | One Australian car | Telemetry confirmed, no controls |
| Others (SL03, L07 and so on) | None | Unknown. Any download is welcome |

## Deepal S07

### Confirmed

| Area | What works |
| --- | --- |
| Login | Email code, SMS code, and password with an email address (Australia) |
| Poll | Charge level, range, charge limit, charging status, cable, remaining time, doors, windows, boot, locks, climate, inside temperature, humidity, tyre pressures, seats, steering wheel heating, odometer, OTA status, picture |
| Controls | Lock, windows, boot, lights, horn, climate and target temperature, charge limit, charging schedule, seat heating and ventilation, steering wheel heating, refresh |
| Live updates | A push about every 30 seconds while awake: doors, front locks, windows, tyre pressures, range, odometer, charge level and limit, remaining time, currents, inside temperature, power and vehicle status |
| Live only | Speed, charging power and battery power, from about -49 kW (regen) to +51 kW over about 30 drives |
| Charging | About 10 kW and 4.7 kW on an AC wallbox. Charging changed to Charge Complete at the limit, and to Not Charging when unplugged |
| Location | Follows the car, with one Home or Away change per trip. False jumps of tens of kilometres are held back |
| Overnight | 12 hours with no failed updates. The login renewed itself about every 56 minutes |
| Sleep | Polls slow down (every 5 minutes up to beta22, 15 from beta23), and speed up within a second of the car waking. The main battery held its charge all night |
| Longer live connection | 20 connections of 30 minutes in a night while parked, with no failures |

### Good to know

- **Vehicle status means being driven**, not switched on. In use came 17 seconds to about 4 minutes after Power status went on, over 57 drives.
- **Each refresh wakes the car for about four minutes.** With the defaults, Home Assistant wakes a parked car about every 31 minutes. The effect on the 12 V battery hasn't been measured.
- **The target temperature is in whole degrees.** The car turned 23.5 into 23.
- **There is no outside temperature.** The car's field read 155 while the weather went from 16 to 35 °C.
- **There is no remote defrost.** The cloud refuses it, and the app doesn't offer it.
- **The car doesn't answer MQTT commands**, or a request for fresh data over MQTT.
- **Location can go missing.** From 14 to 22 December 2026 the car sent no GPS position, then recovered by itself. The cause isn't known.

### Needs checking

Keep a live MQTT connection on for all of these.

| What | How to check | What should happen |
| --- | --- | --- |
| Longer live connection while driving | Turn the switch on, drive for more than 30 minutes, then download diagnostics | No `failures` under `live_mqtt`, and pushes about every 30 seconds |
| Boot, live | Open and close the rear boot, then open only the bonnet | Boot changes within seconds, and stays off for the bonnet |
| Bonnet | Open it | Bonnet turns on |
| Seats, live | Change a seat level in the car | The entity follows within seconds and doesn't jump back |
| Driver and passenger seats | Set the driver's seat from Home Assistant | The driver's seat is the one that runs |
| Steering wheel heating, live | Turn it on and off from Home Assistant | The switch follows within seconds |
| Position lamp | Switch the car on in daylight | It doesn't flick on and off in its history |
| Windows, live | Open one window | Its sensor changes within about 30 seconds |
| Beams and turn signals | Drive at dusk, then download diagnostics | They read on or off. In daylight they show unknown |
| Fog lamps | Turn them on | The sensors turn on |
| Climate, live | Start and stop it from Home Assistant, then drive with the A/C off | Climate follows within seconds, and is off on the drive |
| Climate started in the Deepal app | Start it in the app, then get in | Climate shows on. Power status turns on when you switch the car on |
| Target after a restart (from beta20) | With the climate off, restart Home Assistant | The target is the car's own, unless you had chosen one |
| Unplugging (from beta21) | Unplug, and separately let the charger pause and start again | Charging cable turns off about 5 seconds after unplugging, and stays on through a pause |
| Charging at the charge limit (from beta22) | Leave it plugged in at the limit for an afternoon, then start a real charge | Charging stays off at the limit, and turns on about 30 seconds after a real charge starts |
| Charging cable after a long sleep | Plug in after more than 30 minutes parked | Charging cable changes soon after |
| DC fast charging | Charge at a DC charger, then download diagnostics | DC charge gun, status, current and power look right. None of these have been seen |
| Parked address (from beta25) | Turn on Look up parked address, then park and switch off away from home, and again at home | Shows the street address within a minute or so, then Home. It doesn't change during the drive |
| Parked since (next release) | Drive, park and switch off. Later switch on without driving, and restart Home Assistant | Parked address's `parked_since` is when you switched off. It stays the same after both, and is blank while driving |
| Battery power after parking (from beta24) | Drive, park and switch off | Battery power and Battery current go to 0 within about 30 seconds |
| Parked refresh interval | Set it to 0 for a night | Home Assistant doesn't wake the car |
| Two cars on one account (from beta20) | Add both cars | Both keep updating. Changan may not allow two connections |
| Warning lights and tyre warnings | Only if one comes on | The matching sensor turns on |
| Regions other than Australia | Use live MQTT, then download diagnostics | `live_mqtt` shows pushes |

## Deepal S05

Nothing here has been checked on a real S05 in this version. Controls need **Enable remote commands** and the control PIN.

- [ ] **Telemetry:** compare each entity with the car. Humidity, steering wheel heating, seat levels, fan level, air recirculation, sunroof and charge flap are the least certain.
- [ ] **Charging:** status, cable and DC gun, at each stage of a charge.
- [ ] **Refresh:** wakes a car whose last report is old.
- [ ] **Controls:** lock, windows, boot, climate, seats and steering wheel heating.
- [ ] **Charging schedule, electric:** switch it on and off and change a time. The app should match each time, though it can take up to 24 seconds. Setting an end time on a schedule that charges until full should add the end in the app.
- [ ] **Charging schedule, hybrid:** with the app's schedule off, set the times in Home Assistant, switch it on, change a time, turn **Charging schedule until full** on and off, then switch it off. The app should show one matching schedule each time. Then set one in the app: Home Assistant should show it as on and refuse to change it.
- [ ] **Live MQTT and location.**
- [ ] **Warning lights:** they should all read off on a healthy car. Airbag, ABS and power steering appear after a drive.

## Deepal E07

- [ ] **Charging status:** a charge that finishes, then unplugging. The mapping comes from one car charging at 7 kW.
- [ ] **Cable and DC gun:** on AC and on DC.
- [ ] **Charge limit:** compare it with the app.
- [ ] **Vehicle data timestamp:** stays put while the car sleeps.
- [ ] **MQTT:** with the car awake, press **Test MQTT listen**, wait two minutes, then download diagnostics. It works best while charging, or just after using a control in the app.
