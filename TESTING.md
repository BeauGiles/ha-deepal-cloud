# Testing

What has been checked on a real car, and what still needs checking. If you can check anything in the **Needs checking** lists, a **Download diagnostics** file (with **Enable redacted API logging** on in **Configure**) is the most useful thing to send. See [Diagnostics](docs/diagnostics.md).

The automated tests (`pytest`) cover parsing, merging and every fix in the changelog, but they can only use values a real car has already sent. This page is about the real cars.

Last updated for 0.4.7-beta13 (2026-12-11).

## Deepal S07 (`TLV`)

Tested on an Australian S07 and a UK S07.

### Confirmed

- **Login:** email code, SMS code and password (email address, AU account).
- **Poll (REST):** state of charge, range, charge limit, charging status, cable, remaining charge time, doors, windows, boot, locks, cabin climate, inside temperature, humidity, tyre pressures, seat heating and ventilation, steering wheel heater, odometer, OTA status, vehicle image.
- **Controls:** lock and unlock, windows, boot open and close, flash lights, horn, cabin climate start and stop, target temperature, charge limit, charging schedule, seat heating and ventilation, steering wheel heater, manual refresh.
- **Live MQTT (opt-in):** connects on an AU account and pushes about every 30 seconds while the car is awake. Checked against the poll: doors, locks, windows, lights, tyre pressures, range, odometer (with tenths), state of charge, charge limit, remaining charge time, AC charging current, battery current, inside temperature, power status.
- **Speed:** 8.7, 40.2 and 21 km/h on a drive.
- **Charging power:** about 10 kW and 4.7 kW on an AC wallbox; reads 0 for regenerative braking.
- **Unplugging:** both live plug readings go to 0, and Charging status, cable and remaining time clear even though the poll still says charging.
- **Location tracker:** follows the car on a drive with live MQTT on. One-off jumps of about 74 km are held back.
- **Vehicle status:** 1 (In use) on every drive over a week, 2 (Parked) otherwise.
- **Fewer cloud calls (beta11):** about 1 call a minute with the defaults.

### Needs checking

| What | How to check | What we know so far |
| --- | --- | --- |
| Low beam, high beam, turn signals at night | Drive at dusk with live MQTT on, then download diagnostics | The live value is 3 (no reading) in daylight, so these show unknown |
| Fog lamps | Turn them on with live MQTT on | Never seen on |
| Bonnet and front boot | Open each with live MQTT on | Only seen closed |
| Boot (live) | Open and close the boot with live MQTT on | Live sends 3 while the poll says 0 (closed), so the live value isn't used yet |
| Rear door locks (live) | Lock and unlock with live MQTT on | Live sends 3; not used yet |
| Outside temperature scale | Compare with the car's display on a cool day | Divided by 5 from one reading; the raw value has been 155 every time |
| DC fast charging | Charge at a DC charger with live MQTT on | Plug readings, charging status and charging power not seen on DC |
| Charge Complete | Let a charge reach the charge limit while plugged in | Not yet seen at the limit with a plug in |
| Seat and steering wheel heating (live) | Turn them on with live MQTT on | Live values differ from the poll (6 vs 0, 1 vs 0); not used yet |
| Vehicle status (live) | Turn on redacted API logging, drive, then check Vehicle status history | `carStatus` read 1 at the end of a drive and 2 just after power-on; may mean driving rather than car on |
| Cabin fan level | Run the climate with the car parked, then drive with it off | 7 after power-on, 0 after switching off |
| Front defrost switch | Use the switch and watch the car | Endpoint captured from the app; untested |
| Tyre pressure warnings | Only if one happens | Never seen on; warnings wait 60 seconds before turning on |
| Dashboard warning lights | Only if the car sends them | Not seen on an S07 yet |
| Live MQTT token lifetime | Leave live MQTT on for several days | Recovers when the login expires; how long the token lasts is unknown |
| Location jump source | Leave redacted API logging on for a day | Two jumps on 2026-12-11, each right after a vehicle refresh |
| Other regions | Any non-AU S07 with live MQTT on | The CA hosts for Latin America, Middle East, Saudi and CIS are unknown |

## Deepal S05 (`MQTT`)

Telemetry was used by upstream owners (Portugal, Israel). **Nothing in this fork has been checked on a real S05.**

### Needs checking

- Every value in the S05 column of the README, with a diagnostics download.
- Charging status, cable and DC gun (the MQTT charging-state mapping).
- Wake and refresh.
- Lock and unlock, windows, boot (opt-in, needs the control PIN).
- Cabin climate, seat heating and ventilation, steering wheel heater (opt-in).
- Charging schedule (BEV only, opt-in).
- Live MQTT session (opt-in).
- Location tracker.
- Dashboard warning lights (beta8).

## Deepal E07 (`SDA-MQTT`)

Telemetry confirmed on an Australian E07. No remote controls.

### Needs checking

- Charging status: the mapping comes from one car charging at 7 kW. Needs a charge that finishes, and an unplug.
- Cable and DC gun connected.
- Tyre pressures, outside temperature and humidity (not mapped yet; a diagnostics download would show the raw signals).

## Other models

SL03, L07 and others are untested. The integration picks its behaviour from the `protocolType` the car reports, so a diagnostics download from any other model is welcome.
