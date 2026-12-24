# S07 REST API

The requests this integration sends to Deepal's cloud for an S07: login, reading the car and controlling it. It is taken from the code in [api.py](../custom_components/deepal/api.py), and the integration sends every request listed here unless a line says otherwise. Changan doesn't publish an API, so anything here can change.

Other pages cover [live MQTT and the S05](mqtt-app-findings.md), [the E07](sda-app-findings.md), [the read-only probes](diagnostics.md#endpoint-probes) and [how often each call is made](polling-and-data-sources.md).

> [!CAUTION]
> The commands act on a real car. Don't send values that aren't listed here unless you can see the car and accept the risk.

## Hosts

An account lives on one regional cluster. Asking another one gives `CAC_1_1_01_024 Account not registered`.

| Cluster | Main host | Gateway prefix | Login confirmed |
| --- | --- | --- | --- |
| Europe and Israel | `https://m.iov.changanauto.com.de` | `/intl-app-gw` | Yes |
| Asia-Pacific | `https://m.iov.changanauto.sg` | `/appgw` | Yes, Australia |
| Latin America | `https://m.mx.changanauto.link` | `/intl-app-gw` | No |
| Gulf | `https://m.ae.changanauto.link` | `/intl-app-gw` | No |
| Saudi Arabia | `https://m.sa.changanauto.link` | `/intl-app-gw` | No |
| CIS | `https://m.iov.changanauto.ru` | `/intl-app-gw` | No |

Paths below leave out the prefix, so `intl-app-user/api/car/vehicles` is `/appgw/intl-app-user/api/car/vehicles` for an Australian account. [Supported regions](regions.md) lists the countries.

The firmware (`vota`) reads use the cluster's SDA host with the prefix `/app-apigw`. The SDA hosts are in [const.py](../custom_components/deepal/const.py).

## Requests and answers

Everything is a `POST` with a JSON body, except the firmware reads, which are `GET`.

| Header | Value |
| --- | --- |
| `authorization` | The login token. If it has no `\|` in it, `\|` and the `cacToken` are added |
| `X-Tsp-User-Token`, `X-VCS-User-Token` | The `cacToken` |
| `deviceid` | An ID made up at login and kept |
| `selectcountry` | The account's country code |
| `appid`, `appversion`, `apptype`, `devicetype`, `language` | The values the Android app sends |

The answer is `{"success": true, "code": …, "msg": …, "data": …}`. The tables below describe `data`. When `success` is false:

| `code` | Meaning |
| --- | --- |
| `APP_1_1_02_004`, `APP_1_1_02_005` | The login token expired, or the account logged in on another device. Renew it once and try again |
| `CAC_1_1_01_024` | The account isn't registered on this cluster |
| `CAC_1_1_01_033`, `CAC_1_1_01_051` | Too many requests, usually for login codes. Wait |
| `COMMON_1_1_01_001` from `serial-no/get` | The signing key isn't accepted. Log in again to register a new one |
| `COMMON_1_1_01_005` | A value is missing or out of range |

## Logging in

1. Make an RSA key pair (1024-bit). The public half goes with the login and is what later lets you sign commands. Keep the private half.
2. Encrypt the email address, mobile number, password and control PIN with the app's own public key (RSA, PKCS#1 v1.5), then base64.
3. Ask for a code, then log in with it.

| Path | Body |
| --- | --- |
| `intl-app-auth/api/login/email-send-auth-code` | `type` `"0"`, `email` (encrypted) |
| `intl-app-auth/api/login/email-code-in` | `authCode`, `salesCountry`, `email` (encrypted), `pubKey` |
| `intl-app-auth/api/login/send-auth-code` | `countryCode`, `mobile` (encrypted) |
| `intl-app-auth/api/login/login-by-mobile-code` | `authCode`, `countryCode`, `salesCountry`, `mobile` (encrypted), `pubKey` |
| `intl-app-auth/api/login/email-pass-in` | `email` and `password` (encrypted), `salesCountry`, `pubKey`. Confirmed in Australia |
| `intl-app-auth/api/login/login-by-pwd` | `countryCode`, `mobile` and `password` (encrypted), `salesCountry`, `pubKey`. Untested |
| `intl-app-auth/api/auth/refresh-token` | `refreshToken` |

A login returns `token`, `refreshToken` and `cacToken`. Some accounts get `userId`, others only `caUserId` and `cacUserId`. On an Australian S07 the token lasted about 56 minutes. Only one session per account works at a time.

## Reading the car

| Path | Body | Returns |
| --- | --- | --- |
| `intl-app-user/api/car/vehicles` | none | A list of cars: `carId`, `vin`, `modelName`, `protocolType` (`TLV` on the S07), `driveSeatPosition` and more |
| `intl-app-car-condition/api/vehicle/condition` | `vehicleId`, and `vechileCriteria` (Changan's spelling): `seat`, `door`, `hvac`, `charge`, `lamp`, `window`, `tire`, `vehicleStatus`, `fuel`, each `"1"` | The car's state, below |
| `intl-app-user/api/vehicle/function-config` | `vehicleId` | The features the car offers. See [Which controls you get](entities.md#which-controls-you-get) |
| `intl-app-user/api/ota/current-version` | `vehicleId`, as a number | `prettyVersion`, such as `Deepal OS 2.5.2.1` |
| `intl-app-user/api/ota/get-upgrade-status` | `vehicleId`, as a number | Firmware update status |
| `ota-service/api/vota/v1/firmware/changan/current-version`, `latest-version`, `get-upgrade-status` | `GET`, `vin` in the query, SDA host | Firmware versions, dates, release notes and progress |

This reads what the cloud already has. It doesn't wake the car.

### What the state means

| Field | Values |
| --- | --- |
| `lastUpdatedAt` | When the car last reported, in Unix milliseconds |
| `vehicleStatus.status` | 1 being driven, 2 parked |
| `vehicleStatus.powerStatus` | 0 off, 2 on |
| `vehicleStatus.soc`, `drvMileage`, `totalMileage` | Charge in %, range in km, odometer in whole km |
| `vehicleStatus.steeringWheelHeater` | 0 off, 1 on |
| `door.doors` | Front left, front right, rear left, rear right. 0 is closed |
| `door.trunk` | Rear boot. 0 is closed |
| `door.driverLock`, `passengerLock` | 0 locked, 1 unlocked |
| `window.windows` | Same order as the doors. 0 is closed |
| `tire.leftFront.pressure` and so on | kPa |
| `seat.leftFront` (driver), `seat.rightFront` (passenger) | `heatStatus` and `ventStatus`: 0 off, 1 to 3 the level, -1 no reading. The driver is `leftFront` in a right-hand-drive car too |
| `lamp.*` | 0 off, 3 no reading |
| `charge.chargeStatus` | 0 complete, 1 not charging, 6 charging. It can say 0 with nothing plugged in |
| `charge.chargeConStatus`, `dcChargeGunConnectStatus` | 3 connected |
| `charge.maxSocPercent` | Charge limit in % |
| `charge.remainChargeTime` | Minutes. 8191 is no estimate |
| `charge.acChargeCurrent`, `dcChargeCurrent` | Amps. The second is the battery's own current, not DC charging |
| `charge.chargePlanList` | The charging schedule: `planId`, `startTime`, `endTime`, `startSwitch`, `endSwitch`, `timeZone` |
| `hvac.acStatus` | 0 off, anything else on |
| `hvac.insideTemp`, `remoteTemp` | Inside and target temperature, in tenths of a degree (`210` is 21 °C) |
| `hvac.insideHumidity` | % |
| `locationGeo` | `lat`, `lng` in degrees, and `locationSwitch` for whether sharing is on |

## Controlling the car

### Signing a command

1. For the lock, windows and boot, swap the control PIN for an `rcToken`: call `intl-app-car-control/api/security-code/get-status` with an empty body, then `security-code/check-code` with `safeCode` (the PIN, encrypted). The token can be reused until it is refused.
2. Call `intl-app-car-control/api/serial-no/get` with `type` `"1"`, or `"2"` for the charging commands. Decrypt the answer with your private key (RSA, PKCS#1 v1.5). Every command needs a new one.
3. Add `vehicleId`, `seriralNo` (Changan's spelling) and `rcToken` (empty if you have none) to the command.
4. Sort the keys and join them as `key=value&key=value`, with `true` and `false` in lower case. Leave out the keys in the **Not signed** column.
5. Sign that text with your private key (SHA-256 with RSA, PKCS#1 v1.5), base64, and send it as `sign`.

The answer has a `commandId`. Don't send a command again just because the answer didn't arrive: the car may already have it.

### Commands

All paths start with `intl-app-car-control/api/`.

| Control | Path | Body | PIN | Serial `type` | Not signed |
| --- | --- | --- | :---: | :---: | --- |
| Lock, unlock | `control/doors` | `open`: `false` locks, `true` unlocks | Yes | 1 | nothing |
| Windows, all four | `control/windows` | `command` `window`, `open`, `openType` `10` | Yes | 1 | `command` |
| Boot | `control/trunk` | `command` `trunk`, `open` | Yes | 1 | `command` |
| Climate | `control/air-conditioner` | `command` `air`, `enabled`, `targetTemp` in tenths (180 to 320), `runTime` in minutes (`30`), `windMode` `1` | No | 1 | `command`, `rcToken` |
| Seat heating | `control/seats/heat` | `command` `seats_heat`, `masterSwitch` 0 or 1, `masterLevel` 1 to 3 | No | 1 | `command`, `rcToken` |
| Seat ventilation | `control/seats/wind` | `command` `seats_wind`, then as for heating | No | 1 | `command`, `rcToken` |
| Steering wheel heating | `control/steering-wheel/heat` | `command` `steering_wheel_heating`, `open` | No | 1 | `command`, `rcToken` |
| Flash lights, horn | `control/flashing-honking` | `command` `flash_bee`, `type`: 1 flashes the lights, 3 sounds the horn | No | 1 | `command`, `rcToken` |
| Charge limit | `charge/percentage` | `command` `charge_max`, `chargePercentageMax` (60 to 100) | No | 2 | `command`, `rcToken` |
| Charging schedule | `charge/modify-plan` | `command` `modify-plan`, `planId`, `planType` `1`, `startTime`, `endTime`, `startSwitch`, `endSwitch` (0 or 1), `timeFormat` `1`, `timeZone` | No | 2 | `command`, `rcToken` |
| Ask for fresh data | `control/condition-inquiry` | `command` `COMMAND_GET_NEW_CONDITION` | No | 1 | `command`, `rcToken` |

- **Climate:** the S07 only keeps whole degrees, so 23.5 becomes 23. It checks the temperature and run time when turning off too.
- **Seats:** for the passenger, use `copilotSwitch` and `copilotLevel`. Send one seat at a time. To turn it off, send the switch as 0 and leave the level out: a level of 0 is refused.
- **Charging schedule:** the S07 can only change a plan that is already there, so make one in the Deepal app first.
- **Fresh data** wakes a sleeping car for about four minutes.

The S05 hybrid also uses `charge/add-plan` and `charge/delete-plan`, which haven't been tested here.

### Checking the result

Call `intl-app-car-control/api/control/control-result` with `vehicleId` and `commandId`. The integration does this every 2 seconds for up to 30 seconds, and reads the car's state each time.

| `resultCode` | Meaning |
| --- | --- |
| none, `-100`, `1015` | Still waiting |
| `0` | Done. The car's state can take a few more seconds to change |
| `1032` | Refused because the car is switched on |
| Anything else | Failed. `errorMsg` says more |

### Tried and refused on the S07

- **Defrost:** `defrost` and `FRONT_DEFROST` both give `HW_1_1_01_001`. The app has no defrost control for this car.
- **Commands over MQTT:** the car doesn't answer them. See [MQTT](mqtt-app-findings.md#commands).

## Location sharing by QR code

The S05 shares its location after its QR code is approved: `intl-app-user/api/qr-code/tmp-auth/scan`, then `tmp-auth/confirm`, each with `qrCode`. The S07 has a setting in the car instead. See [Location](location.md).
