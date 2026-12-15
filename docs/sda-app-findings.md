# What the official app shows about the SDA (E07) interface

This page lists **names** found in the official Deepal app (iOS, overseas build 1.12.0) by reading its string table and its bundled web mini-apps. It is meant as a starting point for anyone working on the E07 and other SDA cars, including other integrations. Reuse it freely.

The [2.0 build](#what-the-20-build-adds-an-http-control-path-for-the-e07) at the bottom of this page is a Kotlin Multiplatform rewrite whose compiled class and field names reveal more structure than 1.12 did, including an HTTP control path for the E07. That section is still names and shapes only: no payload bytes, keys or captured traffic.

## Read this first

- **Names only.** No request bodies, parameter values, response shapes, keys or tokens were recovered. Nothing was run and no traffic was captured.
- **Unverified.** A name appearing in the app does not mean your car or account uses it, that it works for a shared secondary account, or what its values mean. Units, scaling and enums are unknown.
- **Not in this repo's code.** Nothing on this page is used by the integration, except where noted. The diagnostics download probes a few of these endpoints read-only so real responses can be collected (see "Where this is going").
- Names in the Android build of the same version are not visible, because that build is packed.

## What is confirmed

| Item | Status |
|---|---|
| `car-ctrl/getCarConditionByCarId` returns the E07 condition | Used by this integration; works on a real E07 |
| `Cnr_ReWakeup` (service `TxWakeup`) wakes the car | Live-verified by Sunek0/ha-deepal-alternative on an S05 only |
| `Et_IT001` carries lock states | Reported by Sunek0's SDA probe |
| Everything else below | Name seen in the app only |

## How remote control appears to work

The app's remote-control module connects to an MQTT broker whose settings come from `car-ctrl/get-mqtt-server-config`, with a token from `vot-auth/api/token/getAuthTokenByUserId`. Its message header has the fields `requestID`, `productKey`, `serviceKey`, `methodType`, `encryptFlag` and `timestamp`, and separate payload types for actions, errors and events (condition, location, monitor, sentinel, OTA). Commands are the `Cnr_*` names below; events are `Et_*`.

**Still unknown:** the exact frame, the parameters of each command and the encryption key handling. Sunek0's capture kit notes that command codes travel AES-encrypted inside `sers`. A real capture of one command is the missing piece.

## Gateway paths (48)

All sit under the gateway prefix `/app-apigw/`. Login, PIN, digital-key, key-sharing and log-upload endpoints are deliberately left out: they are of no use to a Home Assistant integration and are better not listed.


**car-info-api**

- `/app-apigw/car-info-api/api/v1/sda-app/car/my-car-list`
- `/app-apigw/car-info-api/api/v1/sda-app/car/my-device-list`
- `/app-apigw/car-info-api/api/v1/sda-app/ota/get-progress`
- `/app-apigw/car-info-api/api/v1/sda-app/ota/get-task`
- `/app-apigw/car-info-api/api/v1/sda-app/ota/get-upgrade-history`
- `/app-apigw/car-info-api/api/v1/sda-app/vin-charge/add`
- `/app-apigw/car-info-api/api/v1/sda-app/vin-charge/list`
- `/app-apigw/car-info-api/api/v1/sda-app/vin-charge/status`

**client-common-api**

- `/app-apigw/client-common-api/api/v1/sda-app/event-tracking/upload`
- `/app-apigw/client-common-api/api/v1/sda-app/message/send-auth-code`

**content-center-api**

- `/app-apigw/content-center-api/api/v1/sda-app/res/common/list`
- `/app-apigw/content-center-api/api/v1/sda-app/res/ota/list`

**data-api**

- `/app-apigw/data-api/api/energy-center-doris/energy-rank`
- `/app-apigw/data-api/api/energy-center-doris/energy_stat`
- `/app-apigw/data-api/api/energy-center-doris/one-month-energy-info`
- `/app-apigw/data-api/api/energy-center-doris/one-year-energy-info`
- `/app-apigw/data-api/api/vin-milg-history/energy-curve`
- `/app-apigw/data-api/api/vin-milg-history/milg-energy-info`

**dt-m3d-app**

- `/app-apigw/dt-m3d-app/api/v1/app/model-3d/create-car-instance/`

**dt-pt-app**

- `/app-apigw/dt-pt-app/api/v2/app/script/my/info/list`

**mservice**

- `/app-apigw/mservice/api/v3/weather/location/get-detail`

**sda-app-control**

- `/app-apigw/sda-app-control/api/v1/sda-app/app-func/get-function`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/get-mqtt-server-config`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/getCarConditionByCarId`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/getCmdLogByEventTypeCarId`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/rapid-func`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/send-to-car`
- `/app-apigw/sda-app-control/api/v1/sda-app/car-event/last`

**store-sda-api**

- `/app-apigw/store-sda-api/api/v2/mobile-data/total`
- `/app-apigw/store-sda-api/api/v2/top-rights/top-rights-info`

**user-info-api**

- `/app-apigw/user-info-api/api/v1/optional-fund/summary`
- `/app-apigw/user-info-api/api/v1/sda-app/electronic-fence/add`
- `/app-apigw/user-info-api/api/v1/sda-app/electronic-fence/delete`
- `/app-apigw/user-info-api/api/v1/sda-app/electronic-fence/query`
- `/app-apigw/user-info-api/api/v1/sda-app/electronic-fence/update`
- `/app-apigw/user-info-api/api/v1/sda-app/individuation/batch-get`
- `/app-apigw/user-info-api/api/v1/sda-app/individuation/batch-update`
- `/app-apigw/user-info-api/api/v1/sda-app/individuation/get`
- `/app-apigw/user-info-api/api/v1/sda-app/individuation/update`
- `/app-apigw/user-info-api/api/v1/sda-app/personal-info/basic-information`
- `/app-apigw/user-info-api/api/v1/sda-app/personal-info/basic_information`
- `/app-apigw/user-info-api/api/v1/sda-app/user-default-car/set`
- `/app-apigw/user-info-api/api/v1/sda-hu/user-address-info/get`

The `vot-*` paths below belong to the app's MQTT module, shared with the S05 and S07. [mqtt-app-findings.md](mqtt-app-findings.md) has what was found when they were tried on a real S07.

**vot-api-server**

- `/app-apigw/vot-api-server/api/product/getProtocolTypeByCarId`
- `/app-apigw/vot-api-server/strategy/list`

**vot-auth**

- `/app-apigw/vot-auth/api/token/getAuthTokenByUserId`

**vot-connect-conf-center**

- `/app-apigw/vot-connect-conf-center/api/device/appGetCarConfFunc`

**vot-vrtm-car-condition**

- `/app-apigw/vot-vrtm-car-condition/api/car/condition/latest/get`

## Command names, `Cnr_*` (105)


**Doors, trunk, windows, roof, mirrors**

`Cnr_AutoWindUnlock`, `Cnr_TailGateDrv_ReqSt`, `Cnr_AutoWindLongPress`, `Cnr_TxPartWinCtrl`, `Cnr_FrntWindHeat`, `Cnr_TxMirrElecHeat`, `Cnr_ACAutoWind`, `Cnr_AllDoorSet`, `Cnr_FLDoorSet`, `Cnr_FRDoorSet`, `Cnr_RLDoorSet`, `Cnr_RRDoorSet`, `Cnr_TxTrunkALL`, `Cnr_SunRoofCtrl`, `Cnr_TxSunShade`, `Cnr_WinAllCtrl`


**Climate, air and fragrance**

`Cnr_ACMaxHeatSet`, `Cnr_AirCleanSwitch`, `Cnr_RR_ACIonizer`, `Cnr_Fr_ACAutoMod`, `Cnr_Rr_ACAutoMod`, `Cnr_CustomFragranceSet`, `Cnr_AFUContentleve`, `Cnr_FrACDefAdjSet`, `Cnr_APAControleReq`, `Cnr_MorningVentnSet`, `Cnr_AfternoonVentnSet`, `Cnr_EveningVentnSet`, `Cnr_APP_RMACntrlcomnd`, `Cnr_ACMaxAC`, `Cnr_AirFctSt`, `Cnr_CycleSwitch`, `Cnr_Fr_ACAuto`, `Cnr_Fr_ACOffReq`, `Cnr_Rr_ACOffReq`, `Cnr_DrACTemp`, `Cnr_PaACTemp`, `Cnr_RrACTemp`, `Cnr_SyncSwitch`, `Cnr_HotColdMod`, `Cnr_FrACBlowMod`, `Cnr_RrACBlowMod`, `Cnr_ACCircMode`, `Cnr_AirOut`, `Cnr_FrACBlowLvl`, `Cnr_RrACBlowLvl`, `Cnr_ACDeicing`, `Cnr_AFUSt`, `Cnr_AFUchannel`, `Cnr_ACAutoDef`, `Cnr_VentnModSet`, `Cnr_DrACCnr_PaACCnr_RrACMQTTADScoreCmd`


**Seats and steering wheel**

`Cnr_RearSeatHeat`, `Cnr_RearLeSeatHeat`, `Cnr_RearRiSeatHeat`, `Cnr_RearSeatVent`, `Cnr_RearLeSeatVent`, `Cnr_RearRiSeatVent`, `Cnr_SeatCtrlSpaceMax`, `Cnr_FronSeatCtrl`, `Cnr_TxSteeringHeat`, `Cnr_DrSeatHeat`, `Cnr_PsgSeatHeat`, `Cnr_DrSeatVent`, `Cnr_PsgSeatVent`


**Charging and battery**

`Cnr_SocChrgTarSet`, `Cnr_DchaSocLimitSet`, `Cnr_AcChrgILimtet`, `Cnr_AcChrgILimtet_wrapper`, `Cnr_RR_AcChrgLck`, `Cnr_VehChrgUnlckSet`, `Cnr_ChrgCbnCtrl`


**Security, sentry, camp and monitoring**

`Cnr_VideoMonitorPreCheck`, `Cnr_VideoMonitorSet`, `Cnr_CurPlayMusicMonitorCtrl`, `Cnr_ActSenMoInfoSet`, `Cnr_ActSenMoSwitSet`, `Cnr_ActSenWarningSet`, `Cnr_ActCampRangeSet`, `Cnr_ActCampWarningSet`, `Cnr_ActCampSwotSet`, `Cnr_APAParkVideoMonitor`, `Cnr_GuardModePicture`, `Cnr_StolenBack`


**Parking assist**

`Cnr_APAFunctionReq`, `Cnr_ScreenCoordinate`


**Media**

`Cnr_CurPlayMusic`, `Cnr_CurMediaVolumeSt`, `Cnr_CurPlayMode`, `Cnr_PlaySong`


**Wake, find car, lights, install, other**

`Cnr_*`, `Cnr_ReWakeup`, `Cnr_RemtCtrlClsTime`, `Cnr_RemoteInstall`, `Cnr_SoftSwtichSetTail`, `Cnr_Sys_RKESeekCar`, `Cnr_HUset_ADScoreSet`, `Cnr_RR_ObjDrv`, `Cnr_AllAc`, `Cnr_AllAcON`, `Cnr_AllAcOff`, `Cnr_DomeLiCtrl`, `Cnr_PredSet`, `Cnr_RemPwrUpSet`, `Cnr_ReWakeup`


## Event names, `Et_*` (35)

`Et_*`, `Et_ContiChangedAwaredCond`, `Et_ContiPeriodAwaredCond`, `ET_SMART_DEVICE_UPDATE`, `Et_ParkingLotNumber`, `Et_NetworkStatusRlt`, `Et_VideoMonitorCheckRlt`, `Et_ VideoMonitorRlt`, `Et_StolenBackRlt`, `Et_UserNotiConfir`, `Et_ActSenMoInfoSet`, `Et_GuardModePicture`, `Et_ScheduleService`, `Et_CarCond`, `Et_ActSenTrig`, `Et_ActSenFunEn`, `Et_CloudSetting`, `Et_CarData`, `Et_RI001`, `Et_IT088`, `Et_IT037`, `Et_IT087`, `Et_IT001`, `Et_CT002`, `Et_CT043`, `Et_RC003`, `Et_IT034`, `Et_IT036`, `Et_IT067`, `Et_IT065`, `Et_IT066`, `Et_IT093`, `Et_RI002`, `Et_CT005`, `Et_IT085`


## Signal names (75)

Cloud-style names (`Tpms…`, `Bcm…`, `Bcu…`, `Cdc…`, `Vcu…`, `VIU…`) in the same family as the E07 condition keys this integration already reads (`BcuSocDisp`, `VIUSocDisp`, `CdcTotMilg`, `DrvrDoorSts` …). Only seven appear anywhere in Sunek0/ha-deepal-alternative. **Which of these a real E07 returns is not known.** Tyre warnings, battery temperatures and energy-use figures are the interesting ones.

`BcmDrvrDoorLckSts`, `BcmFBLVehChrgSts`, `BcmFrntFogLmpSts`, `BcmPwrStsFb`, `BcuBattHeatActv`, `BcuBattI`, `BcuBattLowTempSts`, `BcuBattPlsHeagStsFb`, `BcuBattPlsHeatgGearReq`, `BcuBattTAvrg`, `BcuBattTMax`, `BcuBattTMin`, `BcuBattU`, `BcuBokgHeatTi`, `BcuChrgMod`, `BcuChrgSts`, `BcuChrgTiDisp`, `BcuChrgTiPred`, `BcuDchaIContnsMax`, `BcuDchaPwrContnsMax`, `BcuDchaTiDisp`, `BcuDchaTiDispRlt`, `BcuPlsHeatTiRem`, `BcuThermRunawaySts`, `CdcAcChrgILimSet`, `CdcBattPlsHeatgSet`, `CdcDchaSocLimitSet`, `CdcTotMilg`, `TpmsLeFrntTirePWarn`, `TpmsLeReTirePWarn`, `TpmsRiFrntTirePWarn`, `TpmsRiReTirePWarn`, `TpmsSysFailrWarn`, `VCUPlsHeatgAllwdFlg`, `VIUChargeStatus`, `VIUSocDisp`, `VcuChrgAutoUnlckSetStsFb`, `VcuChrgLckInfo`, `VcuChrgPlugTDetdDispReq`, `VcuChrgStsLamp`, `VcuChrgTextDisp`, `VcuDchaSocLimitVal`, `VcuEvDrvResiMilg`, `VcuFulLimdDrvgDst`, `VcuGearPosn`, `VcuPlugConnectLamp`, `VcuResiMilg`, `VcuSysEgyFlow`, `VcuUnreleasedMilgInLowT`, `VcuVehAvrEgyCnsegIn50km`, `VcuVehAvrgEgyCnse`, `VcuVehAvrgEgyCnseDrivingCyc`, `VcuVehAvrgEgyCnseIn10km`, `VcuVehAvrgEgyCnseIn25km`, `VcuVehAvrgEgyCnseInTripA`, `VcuVehAvrgEgyCnseLongTime`, `VcuVehAvrgEgyCnselongTime`, `VcuVehAvrgResiMilgIn10km`, `VcuVehAvrgResiMilgIn25km`, `VcuVehAvrgResiMilgIn50km`, `VcuVehChrgAvrgEgyCnse`, `VcuVehChrgEgyCnse`, `VcuVehChrgStsGb`, `VcuVehDecrMilg`, `VcuVehEgyCnseDrivingCyc`, `VcuVehEgyCnseIn10km`, `VcuVehEgyCnseIn25km`, `VcuVehEgyCnseIn50km`, `VcuVehEgyCnseInTripA`, `VcuVehEgyCnseLongTime`, `VcuVehEgyCnseSelectCfm`, `VcuVehIncrMilg`, `VcuVehResiMilgIn10km`, `VcuVehResiMilgIn25km`, `VcuVehResiMilgIn50km`

## What the 2.0 build adds: an HTTP control path for the E07

Read from the iOS overseas build 2.0.0 (`CFBundleVersion` 20261205144609). 2.0 is a Kotlin Multiplatform / Compose rewrite, so its compiled binary carries class names, `@Serializable` field names and `toString` templates that 1.12 did not expose. The names below are real; the **byte layout, encryption mode, key handling and per-command parameters are inferred from those names and from log strings, not from any captured request.** Treat everything here as a lead to confirm with one real capture, not as a spec.

### The important change

In 1.12 an SDA car (E07) could only be commanded over the separate MQTT broker (the `vot-*` path in this document), which is why remote control is still unimplemented in this integration. 2.0 adds a second route that is far easier for a Home Assistant integration to use: **two ordinary HTTPS POSTs, no persistent MQTT connection.**

The remote-control module (`com.changankeji.remotecontrolkmp`) runs a **dual-channel** send for SDA cars: it tries HTTP first and falls back to MQTT (log strings `Dual-channel command …` and `… fallback to MQTT`). The HTTP channel is:

1. `POST /app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/car-control-encrypt`: send the encrypted command
2. `POST /app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/car-control-result`: poll for the outcome

The command state machine is `Sending → SentToServer → DeviceReceived → Success`, with `Failed`, `Timeout` and `LoginRequired` branches.

Supporting endpoints new in 2.0 (all under `/app-apigw/`):

| Endpoint | Purpose (inferred) |
|---|---|
| `sda-app-control/.../car-ctrl/car-control-encrypt` | Send an encrypted command |
| `sda-app-control/.../car-ctrl/car-control-result` | Poll command result |
| `sda-app-control/.../car-online/car-status` | Car online / asleep state |
| `sda-app-control/api/v2/.../car-ctrl/getCarConditionByCarId` | v2 of the condition call this integration already uses (v1) |
| `client-common-api/.../rsa/public-key` | Server RSA public key for the crypto below |
| `car-permission-api/.../pin-kmp/get-token` | Exchange a verified PIN for a control token |
| `car-permission-api/.../pin-kmp/verify-digital-pin` | Verify the 6-digit control PIN |
| `car-permission-api/.../pin-kmp/get-pin-status`, `set-digital-pin`, `reset-digital-pin`, `set-pin-expiration`, `update-digital-pin` | Manage the control PIN |
| `car-info-api/.../ota/get-ota-task` | Newer OTA task lookup |
| `car-info-api/.../parking-number/find-photo` | Parking-space photo (the "find my car" feature) |
| `cloudsetting-nebula/.../userCarConf/getProfile` | Per-car settings profile |

### The request envelope

The POST body for `car-control-encrypt` is a single field: `HttpEncryptedRequest { cipherText }`.

Before encryption the plaintext is a nested structure with deliberately short keys (classes under `remotecontrolkmp.protocol`):

- `HttpPayload { h: HttpPayloadHeader, p: HttpPayloadData }`
- `HttpPayloadHeader { r }`: `r` appears to be the request id (`reqId`)
- `HttpPayloadData { p }`: the command itself

Context is carried as `HttpInfoDto { ctx: HttpCtxDto { carId, appDeviceId }, payloadInfo }`.

The result poll uses `HttpControlResultRequest { carId, requestId }` and parses back through `HttpPollResponseData { ctx, … }`, `HttpPollPayload { h }`, `HttpPollPayloadData { p, rlt }` and `HttpReplyResult { code }`.

The command object inside `p` is the same shape used on the MQTT side, `CaMqttServiceDto`:

`service_code`, `command_name`, `command_code`, `service_req_id`, `send_strategy`, `expire_time`, `event_code`, `data_code`, `strategy_code`, `strategy_name`, `strategy_operate`, `strategy_id`.

`command_code` is one of the `Cnr_*` names already listed on this page; the car-side acknowledgement is `RmtCmd` / `Et_*`.

### The encryption (inferred)

The payload transform, read from the matching decrypt log steps (`decrypt Step1 base64`, `Step2 AES`, `Step3 base64`, `Step4 unGzip`) and the build-side field names (`gzipLen`, `aesOut`, `sersLen`):

```
JSON  →  gzip  →  base64  →  AES encrypt  →  base64  →  cipherText
```

Crypto primitives present in the binary: `AES/ECB/PKCS5Padding`, `AES/GCM/NoPadding`, `RSA/ECB/PKCS1Padding`, `SHA256withRSA`. No IV or nonce field appears anywhere in the remote-control code, which points at **ECB** for the payload AES (the GCM entry is most likely used elsewhere, such as local credential storage). The AES key is a `secretKey` / `sessionKey` established at control login; the server RSA public key (`rsa/public-key`) is used with `encryptByPublicKey` to exchange it, and `SHA256withRSA` signs some part of the request. Which AES mode, how the session key is derived, and what is signed are **not** determined from strings alone.

### Authorisation: the control PIN

Commands need a control token, the SDA equivalent of the S07's security code. For the E07 it is a 6-digit **digital PIN**:

- `pin-kmp/verify-digital-pin` → `pin-kmp/get-token` returns the control token (`rcToken` / `controlToken` in the code)
- The PIN is RSA-encrypted before sending (field `digital_value`, via `encryptByPublicKey`)

### A plausible path for this integration

1. One-time: set / verify the digital PIN and obtain a control token.
2. Build the command JSON (a `Cnr_*` code plus its params) and wrap it in the `h` / `p` envelope.
3. gzip → base64 → AES(sessionKey) → base64 → POST as `{ cipherText }` to `car-control-encrypt`.
4. Poll `car-control-result` on `{ carId, requestId }` until `Success`.

### Still needed before writing any of this

- AES mode (ECB vs GCM) and exactly how the session key is derived or exchanged.
- What `SHA256withRSA` signs, and whether `appDeviceId` is validated.
- The exact JSON layout inside `p`, and the parameter encoding for each `Cnr_*` command.

All three come from **one captured command** from a 2.0 app on a real E07 (for example a single climate-on request), which also confirms the account and region actually expose the HTTP channel and the digital-PIN flow. Do not send guessed commands to a car.

## A second app confirms the crypto primitives (statically, no E07 needed)

The ASEAN **CHANGAN CONNECT** app (iOS, `com.changan.auto.th`, build 2.0.0) runs on the same backend and was read the same way: strings and leaked Swift source paths only, no captured traffic and no car. It is a native Objective-C/Swift app, not the Kotlin Deepal 2.0 build the section above came from, so where the two agree the detail is corroborated by an independent decompile. Two things it settles without an E07:

### 1. The encryption primitives are a fixed, small set in a shared SDK

Both apps embed the same Kotlin Multiplatform crypto layer, here named `OverseasSdkEncryptManagerKt`. Its algorithm enum has exactly three members:

```
AES_ECB_PKCS5
AES_GCM_NO_PADDING
DES_ECB_PKCS5
```

So the AES payload option in the shared SDK is specifically **AES/ECB/PKCS5** (PKCS5 == PKCS7 for 16-byte blocks), with **GCM** as the only alternative. This matches the earlier ECB inference and narrows it: there is no CBC payload option in the SDK, and the mode in use is selected by the `encryptFlag` field on the MQTT header (class `CARemoteControl.MQTTHeader`, fields `productKey`, `serviceKey`, ..., `encryptFlag`), not fixed in code. The Objective-C crypto helpers are `encryptByPublicKey:publicKey:algorithm:`, `decryptData:algorithm:`/`decryptData:privateKey:`, `aesEncrypt:secretKey:iv:`/`aesDecrypt:secretKey:iv:` (the `iv:` argument is ignored in ECB mode), plus `gzipData:`/`unGzip:` and base64 helpers. RSA is `RSA/ECB/PKCS1Padding` (from `CAAccount/RSA/SDARSACrypto.swift`, built on SwCrypt).

> One false lead to ignore: the string `RSA_AES_CBC` is present, but only as `AMA__REPORT_MESSAGE__SESSION__EVENT__ENCODING_TYPE__RSA_AES_CBC` — it belongs to the bundled AppMetrica analytics SDK, not to car control. Do not read it as the control cipher.

### 2. The digital-PIN -> control-token -> RSA flow is confirmed independently

The `CARemoteControl` module's PIN screens call, in order: `sda-app/rsa/public-key` (v2) to fetch the server key (view-model fields `publicKey`, `publicKeyNeedsRefresh`), then `pin/verify-digital-pin`, then `pin/get-token` to exchange a verified PIN for a `controlToken`. The session object carries `controlToken` separately from `accessToken`/`refreshToken`/`tspToken`/`cacToken`, with a `kControlTokenPrefix`. The PIN itself is sent RSA-encrypted: the change-PIN call uses fields `old_digital_value` and `new_digital_value`. So **RSA-with-the-server-public-key encrypts the PIN** is confirmed; "RSA also wraps an AES session key" remains an inference, as no key-exchange field is exposed by name.

### What this app does *not* have (and why it still needs an E07)

This app controls SDA cars over the **MQTT broker only** — every command is an `MQTT*Cmd` class and the control network service has just `get-mqtt-server-config`, `getCarConditionByCarId`, `rapid-func`, `getCmdLogByEventTypeCarId` and `getAuthTokenByUserId`. There is **no** `car-control-encrypt`, `cipherText` or `HttpEncryptedRequest` anywhere in the app or its frameworks. So the two-POST HTTP control path described above is specific to the Deepal 2.0 KMP build; this ASEAN app is a reminder that a given app/region may expose only the MQTT path. The things still missing are unchanged and still need one real capture: which `encryptFlag` value a live command uses (ECB vs GCM), how the AES session key is derived or exchanged, what `SHA256withRSA` signs, and the per-command parameter layout.

## What one capture needs to contain (for an E07 owner)

The crypto family is now pinned, so this is no longer a guessing exercise: a **single captured command** from a Deepal 2.0 app on a real E07 unlocks everything left. If you can run the app through a TLS-intercepting proxy (for example mitmproxy, with the app's certificate pinning handled) and trigger one benign command, please capture the exchange below. **Climate-on at a set temperature** is the recommended command — it is harmless and exercises the full path.

Capture, for that one command, the following requests and responses in order (headers included):

- [ ] `GET/POST .../sda-app/rsa/public-key` (v2) — the server RSA public key and any key id it returns.
- [ ] `.../pin/verify-digital-pin` then `.../pin/get-token` — how the PIN is encrypted (the `digital_value` field) and the `controlToken` that comes back.
- [ ] `POST .../car-ctrl/car-control-encrypt` — **the important one.** The full request body (`{ cipherText }`), every header (especially anything carrying the token, a key id, or an `encryptFlag`), and the response.
- [ ] `POST .../car-ctrl/car-control-result` — the poll body (`carId` / `requestId`) and the result sequence (`Sending → … → Success`).

What each line settles:

| Capture | Resolves |
|---|---|
| `car-control-encrypt` headers + body | ECB vs GCM (is there an IV/nonce/tag?), and the outer envelope |
| `rsa/public-key` + `pin/get-token` + the request that follows | where the AES session key comes from (RSA-wrapped, or derived from the control-token) |
| the decrypted `cipherText` (once the key is known) | the `HttpPayload { h, p }` JSON and the parameter encoding for this command |
| any signature header | what `SHA256withRSA` signs, and whether `appDeviceId` is validated |
| the whole thing succeeding | that this account/region actually exposes the HTTP channel at all (the ASEAN app above does not) |

Please redact your VIN, tokens, account id and location before sharing, or send the capture privately. **Do not** send guessed or hand-crafted commands to a car to probe it — only capture the app doing what it already does.

## Where this is going

- The diagnostics download of an E07 already includes `endpoint_probes` (read-only calls to a few of the endpoints above) and the SDA Data sensor lists signals no entity reads yet. Real responses from owners are what turn names into sensors.
- Remote control needs one captured command per function. Do not send guessed commands to a car.

If you find a name here that is wrong, or confirm one, please open an issue.
