# Troubleshooting and known limitations

## Logging in

Choose **Email code**, **Phone/SMS code** or **Password (experimental)**, with the same account details as the official Deepal app. If phone/SMS login says the account is not registered, try email-code login instead. If no SMS code ever arrives (Spanish testers report Deepal stopped delivering them in September 2026), cancel and start again with email-code login. You can choose whether to enable remote commands; they require the same control PIN used by the official Deepal app.

After a code is sent you can enter it, resend it, or change the email address or number. Codes can land in the spam folder. Requesting several codes in a row makes Changan block new ones for a while, and the login says so: wait before trying again. Password login is confirmed for email accounts in Australia; mobile-number password login is untested. The password is used once and not stored.

## A separate account for Home Assistant

Changan allows one session per account. When the same account logs in somewhere else, such as the Deepal app on your phone, Home Assistant is logged out ("logged in on another device") and needs a new login. The same happens the other way round.

The fix is to give Home Assistant its own account, with the car shared to it from your main account:

1. In the Deepal app, create a second account with a different email address.
2. Signed in with your **main** account, open the car, tap **Share** and invite the new account.
3. Sign in to the app with the **new** account and accept the shared car.
4. For lock, window and boot commands, create the control PIN with the new account: try one of those commands in the app and it asks you to create a PIN. Climate, lights and horn don't need it.
5. Sign out of the app, then add the integration in Home Assistant with the **new** account. Your phone can stay signed in with the main account.

## Troubleshooting

- **A sensor is missing:** entities are only created once your car reports the data. Download the diagnostics from the device page and check `unmapped_signals` for data no entity reads yet.
- **A control is missing:** controls follow the car's feature list. Download the diagnostics and check `feature_list.offered`: a control marked `false` isn't offered by your car's app. See [Which controls you get](entities.md#which-controls-you-get).
- **Logging:** under **Configure**, tick *Enable redacted API logging* and reproduce the problem. Then use **Download diagnostics** on the device page: its `api_capture` section holds the last 2000 REST and MQTT exchanges, redacted, so that one file is enough for a bug report. The same exchanges also appear as `Deepal` lines in **Settings -> System -> Logs**. Tokens, PINs, keys, VIN, plate and location are filtered, but check before sharing. The capture is kept in memory only and is cleared when Home Assistant restarts or the integration reloads.
- **`APIGW_-1_7_01_004 invalided token` on an S05:** the cloud rejected the token for the MQTT setup. The integration tries the other token it knows about, then falls back to the REST condition (which may show less data) and retries MQTT every few minutes. If it persists, download the diagnostics (they show `mqtt_last_error`) and open an issue.
- **"The Deepal API rate limited the request":** the cloud asked the integration to slow down. It stops calling the API for the time the gateway asks (at least a minute) and carries on by itself; no action is needed.
- **`APP_1_1_02_005 ... logged in on another device`:** the official app or another client signed in with the same account. Use a separate Deepal account for Home Assistant, shared from your main account, and avoid repeated login attempts, which can trigger a rate limit.
- **"Power is not off" (result code 1032):** the car is powered on and refuses the remote command. Check the Power status entity; switch the car off, or wait for it to power down, and try again.
- **Commands fail while data still updates:** open the integration's three-dot menu, choose **Reconfigure** and log in again. That registers a fresh command-signing key and keeps your entities and settings.
- **Reporting a new model or region:** please attach the diagnostics file (while the car is charging if it is a charging problem) to a GitHub issue.
- **A value changed and changed back without showing:** a change that starts and ends between two polls (for example a quick unlock-and-lock) can be missed. Live MQTT narrows the gap while the car is awake.

## Known limitations

- **E07:** No remote controls. The app sends them over a separate MQTT broker, or over HTTP in its 2.0 version. Neither is implemented. Tyre pressures, outside temperature and humidity are not mapped yet, and the charging-state mapping is inferred from one car's report.
- **S05:** The MQTT telemetry changes (including the charging-state mapping), the wake and the remote commands in this fork have not been tested on a real S05. The command protocol comes from [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal), validated there on an Israel-market S05.
- **S05 live MQTT session (opt-in, off by default):** also untested on a real S05. Only for a vehicle reporting protocol `MQTT`; excluded for the E07, which is not known to work with it.
- **S07 live MQTT updates (on by default):** confirmed on an Australian S07 only. The car pushes a report about every 30 seconds while it's awake, and nothing while it sleeps, so the normal poll keeps running underneath. Values checked against the REST data update live (doors, locks, windows, lights, tyres, range, odometer, charge level, charge limit, remaining charge time, charging currents, cabin temperature, plug state, boot, front seat heating and ventilation, steering wheel heating and Vehicle status); the rest still comes from the poll. See [Polling, calls and data sources](polling-and-data-sources.md) for the full list. S07s on other clusters may not have a broker. The address used for Latin America comes from Sunek0/ha-deepal-alternative and is untested. Those for the Middle Eastern, Saudi and CIS clusters are unknown, so they use the European one.
- **S05 BEV charge schedule (opt-in):** also untested on a real S05. Needs a plan already set in the official app before Home Assistant can read or change it, same limitation as the S07.
- **S05 PHEV charge schedule (opt-in):** also untested on a real S05. The car won't edit a plan, so Home Assistant adds a new one, waits for the car to list it, then deletes the old one. A change can take up to about 40 seconds. A schedule that is on and was set in the Deepal app or on the car (`set_by: app_or_car` on the switch) can only be changed there; switch it off there first. Times changed while the schedule is off are kept in Home Assistant until you switch it on, and are lost if it restarts. The rules come from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT). If the **Charging schedule until full** switch is missing, reload the integration once the car has reported.
- **S05 cabin climate, seat heating/ventilation and steering-wheel heating (opt-in):** also untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal), who describe it as "limited live use" on their side too.
- **Location device tracker (requires location sharing on the head unit):** confirmed on an Australian S07, untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal). The E07 does not report location.
- **The Lower/Raise windows and Open/Close boot buttons** are confirmed working on an S07. They are untested on the S05, and the command queue (several commands in quick succession) is covered by unit tests but has not been checked on a real car.
- **Other regions and models** are unverified (see [Supported regions](regions.md) and the Supported Vehicles table in the [README](../README.md#supported-vehicles)).
- Only the data the cloud provides is available; some cars report only while awake.
