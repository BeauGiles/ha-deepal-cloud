# What the official app and a real S07 show about live MQTT (S05 and S07)

This page covers the MQTT side of the official Deepal app (iOS, overseas build 1.12.0) and what an Australian S07 actually sent. It is the MQTT companion to [sda-app-findings.md](sda-app-findings.md), which covers the E07 (SDA). Reuse it freely.

## Read this first

- **Names come from the app's string table.** Values, units and enums are unknown unless this page says they were seen on a car.
- **The S07 findings are from one car:** an Australian S07 (model code `C673-ASE`, protocol `TLV`) on the APAC cluster, read-only, December 2026. Other S07s, regions or software versions may differ.
- **Nothing here sends anything to a car.** The integration only subscribes and listens.

## How it works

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
| doors, front locks, high/low/turn/position lamps, tyre pressures (more precise), range (`remainedPowerMile`), odometer (`totalOdometer`), power status (`powerStatusFeedBack`), window positions | `trunk` (3 vs 0), seat heat/vent (6 vs 0), `steeringWheelHeating` (1 vs 0), rear door locks (3), `chargeStatus` (3 vs 1). `chargeSoc` is the charge limit, not the state of charge |

The integration maps only the first column: `driverDoor`, `passengerDoor`, `leftRearDoor`, `rightRearDoor`, `driverDoorLock`, `passengerDoorLock`, the four `…WindowDegree` signals, `highBeam`, `lowBeam`, `positionLamp`, `turnLndicatorLeft`, `turnLndicatorRight`, the four `…TyrePressure` signals, `remainedPowerMile`, `totalOdometer` and `powerStatusFeedBack`. Every other signal shows on the **MQTT data** diagnostic sensor and in the diagnostics download.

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

The app has an `isTLV` flag next to an `#httpRemoteControl` path: TLV cars appear to send remote commands over HTTP and only receive status over MQTT. The integration already sends S07 commands over REST. The `commands` topics exist for the S07 but were not used.

## Endpoints tried

| Endpoint (CA gateway) | Result on the AU S07 |
|---|---|
| `/user-apigw/vot-vrtm-car-condition/api/car/condition/latest/get` | `CMON_1_9_01_002 System error` for every body tried (car id, VIN, each device id). The body the app uses is not known |
| `/user-apigw/vot-api-server/api/product/getProtocolTypeByCarId` | `VADM_1_1_06_005 Operation failed`. The vehicle list already gives `protocolType` |
| `/app-apigw/…` versions of both | HTTP 404 on the CA host |
| `/app-apigw/vot-api-server/strategy/list` | Not tried |

## How to help

- Turn on **Keep a live MQTT connection** in the integration options and look at the **MQTT data** sensor. Its attributes are the signals your car sends that no entity reads yet. Sentry mode, power save and warning-light values are the most useful to report.
- Download diagnostics (Settings → Devices & services → Deepal → ⋮ → Download diagnostics). The `live_mqtt` section says whether the session reached a broker, how many pushes arrived and the last error, and `raw_mqtt` has the latest signals. Credentials, VIN, ids and location are redacted, but check it before sharing.
- Please open an issue with what you find, including your model and region.
