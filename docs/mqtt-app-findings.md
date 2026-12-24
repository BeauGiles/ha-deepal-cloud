# MQTT on Deepal cars (S07, S05, E07)

This page collects what is known about how Deepal cars use MQTT: what the official app (iOS, overseas build 1.12.0) shows, what an Australian S07 actually sent, and what the integration does for the S05 and E07. Reuse it freely.

## At a glance

| Car | `protocolType` | How the integration gets the condition | MQTT payload | Remote commands | Source of what's known |
|---|---|---|---|---|---|
| S07 | `TLV` | REST poll, plus live MQTT pushes (on by default) | Plain JSON (`e=0`) | REST | Tested first-hand on an AU S07 |
| S05 | `MQTT` | MQTT request on every poll, plus opt-in live session | AES-encrypted, gzipped JSON (`e=1`) | MQTT (opt-in) | Upstream captures and code (danperks, Sunek0); not verified on an S05 here |
| E07 | `SDA-MQTT` | SDA REST endpoint | Not read by the integration | None yet | App strings only, see [sda-app-findings.md](sda-app-findings.md) |

## Read this first

- **Names come from the app's string table.** Values, units and enums are unknown unless this page says they were seen on a car.
- **The S07 findings are from one car:** an Australian S07 (model code `C673-ASE`, protocol `TLV`) on the APAC cluster, read-only, December 2026. Other S07s, regions or software versions may differ.
- **On the S07, nothing is sent to the car.** The integration only subscribes and listens. The S05 is different: see [The S05](#the-s05).

## How it works (S07 and S05)

The broker set-up is the same for both. Only the S07 rows marked APAC were checked first-hand.

| Step | Detail |
|---|---|
| Broker settings | `vot-connect-conf-center/api/device/getConnConf` (fallback `appGetCarConfFunc`) on the CA gateway |
| Broker token | `vot-auth/api/token/getAuthTokenByUserId` on the CA gateway |
| CA gateway | Must match the account's cluster. APAC (AU, SG and others): `https://ca-m.iov.changanauto.sg`. The European host rejects APAC accounts with `APIGW_-1_7_01_004` |
| CA user token | For the AU account only the full stored login token (`Bearer <access>\|<cac>`) was accepted |
| Broker | `ssl://ca-rtm.iov.changanauto.sg:8883` on APAC, MQTT 3.1.1, keepalive 60 s |
| Topics | `$vdp/<did>/{loginout,properties,commands,events,msg,strategy}/…`, listed for three device ids. Reports arrived on a different id from the one used to log in |
| Keepalive | The client must send PINGREQ: without it the broker drops the session at about 90 s |

## What the S07 sends

- **Plain JSON**, not encrypted: envelope `mt=properties`, `e=0`, `z=unzip`, and `sers` is a list of `{service_code: car_condition, params}`. The S05 sends the same envelope with AES-encrypted `sers`.
- **About every 30 s while the car is awake**, as `CarConditionCycleEvent`, plus `CarConditionChangeEvent` when something changes and a `TLV-5-36-Event`. A normal report has about 54 signals; an occasional fuller one (about 64) adds `soc`, `socDsp`, `vehicleTemperature` and `innerHumidity`.
- **Nothing while the car is asleep.** The integration never wakes it.

### Signals seen on the S07 (62, location fields left out)

`acChargeGunConnectionState`, `battACChrgInCurr`, `battDCChrgInCurr`, `batteryChargeStatus`, `carStatus`, `chargDeltMins`, `chargeSoc`, `chargeStatus`, `connectStatus`, `constantTempCabinStatus`, `dcDhargeGunConnectionState`, `dcStatus`, `driverDoor`, `driverDoorLock`, `driverSeatAirStatus`, `driverSeatHeatStatus`, `energytrunk`, `environmentalTemp`, `frontDefrosterSwitch`, `frontDefrostStatus`, `frontFoglamp`, `frontReqWindLevel`, `highBeam`, `hood`, `innerHumidity`, `leftAnteriorWindowDegree`, `leftRearDoor`, `leftRearDoorLock`, `leftRearWindowDegree`, `lfPressureWarning`, `lfTyrePressure`, `lowBeam`, `lrPressureWarning`, `lrTyrePressure`, `obcChrgInpAcI`, `passengerDoor`, `passengerDoorLock`, `passengerSeatAirStatus`, `passengerSeatHeatStatus`, `positionLamp`, `powerStatusFeedBack`, `rearFoglamp`, `remainedPowerMile`, `rfPressureWarning`, `rfTyrePressure`, `rightAnteriorWindowDegree`, `rightRearDoor`, `rightRearDoorLock`, `rightRearWindowDegree`, `rrPressureWarning`, `rrTyrePressure`, `soc`, `socDsp`, `steeringWheelHeating`, `totalCurrent`, `totalOdometer`, `totalVoltage`, `trunk`, `turnLndicatorLeft`, `turnLndicatorRight`, `vehicleSpeed`, `vehicleTemperature`

### Compared with REST on the same car

| Matched REST (used by the integration) | Did not match REST (left to REST) |
|---|---|
| doors, front locks, lamps, tyre pressures (more precise), range (`remainedPowerMile`), odometer (`totalOdometer`), power status (`powerStatusFeedBack`), window positions, state of charge (`soc`, `socDsp`), charge limit (`chargeSoc`), remaining charge time (`chargDeltMins`, 8191 = no estimate), AC charging current (`obcChrgInpAcI`), battery current (`totalCurrent`), cabin temperature and humidity, climate set temperature | `trunk` (always 3), rear door locks (3), `chargeStatus` (3 vs 1), `airStatus` |

Also used, with their own rules:

- **Plug state** (`acChargeGunConnectionState`, `dcDhargeGunConnectionState`): 0 = empty, 1 = connected. Both empty clears a stale "charging" from the poll.
- **Boot** (`energytrunk`): 0 = closed, 1 = open. It is the powered rear boot. `trunk` always reads 3.
- **Front seats** (`driverSeatHeatStatus`, `driverSeatAirStatus` and the same for `passenger`): 1 to 3 is the level, 6 is off. REST uses 0 for off.
- **Steering wheel heating** (`steeringWheelHeating`): 1 = off, 2 = on. REST uses 0 and 1.
- **Vehicle status** (`carStatus`): the same codes as REST (1 = in use, 2 = parked). In use starts when the car is driven, not at power on.
- **Live only, nothing in REST:** speed (`vehicleSpeed`), charging power (`totalVoltage` x `totalCurrent`), bonnet (`hood`), fog lamps, tyre warnings, and cabin fan level (`frontReqWindLevel`).

**Signals that never change.** In every report so far, `airStatus`, `frontDefrostStatus` and `dcStatus` read 1, and `environmentalTemp` 155, whatever the car was doing or the weather. They aren't used.

[Polling, calls and data sources](polling-and-data-sources.md) has the full list of which values come from the poll or from live MQTT. Every signal shows on the **MQTT data** diagnostic sensor and in the diagnostics download.

**The value 3 means "no reading".** Parked and locked, the AU S07 sends `3` for every lamp (high/low beam, both turn signals, both fog lamps), the boot and the rear door locks, over REST and MQTT alike. The lamps "matched REST" only because both said 3. The integration shows a lamp reporting 3 as unknown rather than on. The rear locks are left to REST.

## Signals the app knows but the S07 did not send

These are in the app's MQTT signal model. Some may only appear on other models, other software or when the feature is in use (for example sentry mode while it is on). If your car sends any of them, they show up on the **MQTT data** sensor automatically.

- **Sentry mode (7):** `sentryModeSwitchSts`, `sentryModeOnLength`, `sentryModeActiveRemainTime`, `sentryModeActiveSts`, `sentryModeActiveChangeTime`, `SentryModePerHourMile`, `SentryModeSensitivity`
- **Power save (2):** `powerSaveActiveStatus`, `powerSaveSwitchStatus`
- **Warning lights (22):** `coolanTemperatureLightStatus`, `emsLightStatus`, `oilPressureLightStatus`, `oilFuelLightStatus`, `powerLimitLightStatus`, `powerSystemLightStatus`, `bcuBattSocLightStatus`, `batt12VLightStatus`, `epsLightStatus`, `brakeLightStatus`, `absLightStatus`, `ebdLightStatus`, `espLightStatus`, `epbFaultStatus`, `brakeFluidLightStatus`, `airBagLightStatus`, `pepsLightStatus`, `tpmsLightStatus`, `accLightStatus`, `iaccLightStatus`, `lwdLightStatus`, `aebLightStatus`
- **System status (31):** `acLockStatus`, `chargedElectronicLockStatus`, `engineSystemStatus`, `transmissionSystemStatus`, `airbagSystemStatus`, `vehicleStabilityControlSystemStatus`, `absStatus`, `assistantSteeringStatus`, `keylessEntryStartSystemStatus`, `reverseImageStatus`, `reverseRadarStatus`, `accStatus`, `ldwStatus`, `lcdarStatus`, `lcdalStatus`, `bcmStatus`, `tireTemperatureStatus`, `electronichandbrakeStatus`, `machineOilStatus`, `brakeFluidStatus`, `engineCoolantStatus`, `batteryPowerSystemStatus`, `powerBatteryTemperatureStatus`, `powerBatteryVoltageStatus`, `motorSystemStatus`, `electronicControlSystemStatus`, `powerBatteryStatus`, `chargeSystemStatus`, `evpowercontrolSystemStatus`, `PowerBatteryBreakStatus`, `engineStatus`
- **Fragrance (7):** `fragranceOpenOrClose`, `fragranceAwayOne`, `fragranceAwayTwo`, `fragranceAwayThree`, `fragranceStateOne`, `fragranceStateTwo`, `fragranceStateThree`
- **Air quality (3):** `airQualityInCarLevel`, `pm25`, `outPm25`
- **Other (17):** `airStatus`, `airConditioningHairRatings`, `airConditioningSetTemperature`, `airMode`, `dkcBLEKeyPowerLowFlag`, `diverWindow`, `leftRearWindow`, `rightRearWindow`, `batteryVoltageError`, `remainedOilMile`, `pcuElectricLockMode`, `bookingChrgTim`, `sunroof`, `skyWindowDegree`, `keyLowPower`, `fuelLeftover`, `remainingFuel`

## Commands

The app has an `isTLV` flag next to an `#httpRemoteControl` path: TLV cars appear to send remote commands over HTTP and only receive status over MQTT. The integration already sends S07 commands over REST.

**Confirmed: the S07 does not act on MQTT commands (tested on 0.4.7-beta31, 2026-12-14).** The `commands` topics exist for the S07, so `deepal.send_test_mqtt_command` with `skip_pin: true` (past the control-PIN gate) was used to publish to them directly. Both a wake (`Cnr_ReWakeup` / `TxWakeup`) and a lock-while-locked (`Cnr_RR_ObjDrv` / `Door_Lock`) published successfully but returned `MQTT command timed out without a correlated response` on `commands/res`. So the S07's MQTT is telemetry only (the `properties/report` `car_condition`), and the MQTT-only ideas that REST can't reach (power saving `Cnr_RemPwrUpSet`, camp mode `Cnr_ActCamp*`, discharge limit `Cnr_DchaSocLimitSet`, find car `Cnr_Sys_RKESeekCar`) are not reachable this way. A timeout proves no correlated reply, not strictly that the car ignored it, but with the S07 being a TLV/REST car this closes the question. Control stays on REST.

## Endpoints tried

| Endpoint (CA gateway) | Result on the AU S07 |
|---|---|
| `/user-apigw/vot-vrtm-car-condition/api/car/condition/latest/get` | `CMON_1_9_01_002 System error` for every body tried (car id, VIN, each device id). The body the app uses is not known |
| `/user-apigw/vot-api-server/api/product/getProtocolTypeByCarId` | `VADM_1_1_06_005 Operation failed`. The vehicle list already gives `protocolType` |
| `/app-apigw/…` versions of both | HTTP 404 on the CA host |
| `/app-apigw/vot-api-server/strategy/list` | Not tried |

## The S05

Everything in this section comes from the upstream projects this integration builds on ([danperks/ha-deepal](https://github.com/danperks/ha-deepal), whose S05 telemetry was used by owners in Portugal and Israel) and from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), which captured S05 traffic live. **No S05 owner has shared a diagnostics download with this integration yet**, so none of it has been checked here.

### How the S05 differs from the S07

| | S05 | S07 |
|---|---|---|
| Getting the condition | The integration asks for it: a `properties/get/req` with `service_code: car_condition` and `fetchPropertyType: 0`, then reads the reply | Pushed by the car every 30 s while awake; the integration never asks |
| Payload | `e=1`, `z=gzip`. `sers` is AES-CBC encrypted with the `secretKey` from the `loginout` reply; the IV is the MD5 of the message's request id `r`. Inside is gzipped, base64 JSON | `e=0`, `z=unzip`, plain JSON |
| Service codes | `car_condition`; the integration also reads `BDC_Service`, `BMS_Service`, `OBC_Service` and `THU_Service` blocks if they appear | `car_condition` only |
| Remote commands | Over MQTT on the `commands` topics, encrypted the same way. Off until enabled with the control PIN | REST |
| When MQTT fails | Falls back to the REST condition, then retries MQTT after 5, 15 and then every 30 minutes | The REST poll is the normal path anyway |
| Model code (`b.mc`) | Ends `BEV` or `HEV`, which tells the EV from the PHEV | `SC6471EAHBEV` on the AU car |

### Signals the integration reads on the S05

Mostly the same names the S07 sends: doors (`driverDoor` …), locks, `…WindowDegree`, lamps, `…TyrePressure` and `…PressureWarning`, `remainedPowerMile`, `soc`/`socDsp`, `powerStatusFeedBack`, seat heat and vent, `innerHumidity`, `airStatus` and `airConditioningSetTemperature`. S05-specific ones include:

- `ChrgSts`: charging state, 0 not charging, 1 AC plugged in, 2 DC plugged in, 3 AC charging, 4 DC charging, 5 charge stopped (observed by Sunek0 by moving the gun through each state). Any other value is treated as unknown.
- `BattACChrgInCurr` / `BattDCChrgInCurr`: charge current. The S05 has reported nonsense values here when parked (2538 A after a DC session), so these are range-checked.
- `remainedOilMile`, `remainingFuel`, `fuelLeftover`: PHEV fuel range and level.
- Location (`lat`, `lng`, `locationGeo`): used for the S05 device tracker, after location permission is authorised. The S07 tracker uses both the REST `locationGeo` and live pushes.

Placeholder values the S05 uses for "no reading" (a state of charge outside 0 to 100, an 8191-minute charge estimate, a -400 A wake current) are shown as unknown.

### S05 MQTT commands

| Service | Command | Used for | Status |
|---|---|---|---|
| `TxWakeup` | `Cnr_ReWakeup` | Waking the car | Live-verified by Sunek0 |
| `Door_Lock` | `Cnr_RR_ObjDrv` | Lock / unlock | From kobizz/ha-deepal; not verified here |
| `CarWin` | `Cnr_WinAllCtrl` | All windows | From kobizz/ha-deepal; not verified here |
| `TailGateDrv` | `Cnr_TailGateDrv_ReqSt` | Boot | From kobizz/ha-deepal; not verified here |
| `AC` | `Cnr_DrACTemp`, `Cnr_AllAcOff` | Climate | "Limited live use" upstream; not verified here |
| `Seat` | `Cnr_DrSeatHeat`, `Cnr_PsgSeatHeat`, `Cnr_DrSeatVent`, `Cnr_PsgSeatVent` | Seat heat and vent | Not verified here |
| `TxSteering` | `Cnr_TxSteeringHeat` | Steering-wheel heat | Not verified here |

## The E07

The E07 reports `protocolType: SDA-MQTT`, but the integration doesn't use MQTT for it. Its condition comes from the SDA REST endpoint `car-ctrl/getCarConditionByCarId`, it has no remote controls yet, and the live MQTT option does nothing on it.

What is known about its MQTT side comes from app strings and Sunek0's SDA probe, and is in [sda-app-findings.md](sda-app-findings.md): broker settings from `car-ctrl/get-mqtt-server-config`, a different message header (`requestID`, `productKey`, `serviceKey`, `methodType`, `encryptFlag`, `timestamp`), 105 `Cnr_*` command names and 35 `Et_*` event names. Nobody has captured an E07 MQTT session yet, so the frame and encryption are unknown.

## How to help

- Turn on **Keep a live MQTT connection** in the integration options and look at the **MQTT data** sensor. Its attributes are the signals your car sends that no entity reads yet. Sentry mode, power save and warning-light values are the most useful to report.
- Download diagnostics (Settings → Devices & services → Deepal → ⋮ → Download diagnostics). The `live_mqtt` section says whether the session reached a broker, how many pushes arrived and the last error, and `raw_mqtt` has the latest signals. On an S07, `location_check` shows how far the pushed position is from the REST one (no coordinates, distances over 50 km shown only as "over"): `closest` should be `as_is`, a few metres away. Credentials, VIN, ids and location are redacted, but check it before sharing.
- **S05 owners:** a diagnostics download would confirm or correct the whole S05 section above. It includes `raw_mqtt` (redacted) and the `live_mqtt` section.
- **E07 owners:** a diagnostics download fills in the `endpoint_probes` and the SDA data sensor; see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5).
- Please open an issue with what you find, including your model and region.
