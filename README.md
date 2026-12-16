# Changan Deepal Cloud for Home Assistant

<p align="center">
  <img src="https://raw.githubusercontent.com/BeauGiles/ha-deepal-cloud/main/icon.png" alt="Deepal logo" width="160">
</p>

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)

Custom Home Assistant integration for the Changan Deepal cloud API.

It supports the **Deepal S07** (telemetry and remote controls), the **Deepal S05** (MQTT telemetry, with opt-in lock, window and boot controls) and the **Deepal E07** (telemetry only). See [Supported Vehicles](#supported-vehicles) for what has actually been tested on each.

> [!IMPORTANT]
> **Upgrading from 0.4.6?** Vehicle status now reads In use / Parked instead of 1 / 2, three charge sensors were removed, and Reauthenticate is now Reconfigure. See the [0.5.0 upgrade notes](CHANGELOG.md#050---2026-12-15) before updating.

## About This Integration

This is the **second version** of my original Deepal integration, [BeauGiles/ha-deepal](https://github.com/BeauGiles/ha-deepal) (now archived). Version 1 was read-only: you captured the app's tokens yourself with a proxy tool and pasted them in. It already had the vehicle image, the VIN as the device serial number and the OTA firmware status.

For version 2 I wanted account login and remote control instead of hand-captured tokens, and [danperks/ha-deepal](https://github.com/danperks/ha-deepal) had already built both, plus Deepal S05 support. So rather than redo that work, I rebuilt this version on top of it (by way of [DylanTusler's fork](https://github.com/DylanTusler/ha-deepal), which added Australia). That's why GitHub shows this repository as a fork of danperks/ha-deepal. Everyone whose work is included is listed under [Credits](#credits) and in [NOTICE.md](NOTICE.md).

On top of that base, this version:

- Fixes incorrect logic for charge-gun connection status, the "Charging" binary sensor, and "Charging schedule enabled" (all three were reading the wrong values)
- Brings back features from version 1 that the upstream fork didn't have: the vehicle image entity, VIN as the device serial number, and the OTA firmware status sensor
- Renames entities to AU/UK conventions throughout (Odometer, Tyre, Boot) with keys aligned to the real Deepal API fields
- Adds icons and consistent sentence-case naming across every entity, matching current Home Assistant style guidance
- Disables a couple of noisy diagnostic-only entities by default

Full details are in [CHANGELOG.md](CHANGELOG.md).

> [!NOTE]
> Because entity keys changed from the upstream fork, upgrading will create new entities rather than renaming existing ones in place, so you'll want to re-add any dashboard cards or automations that reference the old entity IDs, and remove the old (orphaned) entities from the entity registry.

## Important Warnings

> [!WARNING]
> **Unofficial and unsupported.** This is a community project, not endorsed by, affiliated with, or supported by Changan or Deepal. It was built by reverse-engineering the official app's own cloud traffic, not from a published API, and either can change or block it at any time without notice.

- This integration cannot be used to drive the car. It does not implement the BLE/digital key path required for drive authorization.
- Logging in through this integration can log you out of the official Deepal app or other devices. Likewise, logging back into the official app may invalidate the Home Assistant session. See [A separate account for Home Assistant](#a-separate-account-for-home-assistant-recommended).

See the full [Disclaimer](#disclaimer) at the bottom of this page.

## Supported Vehicles

| Vehicle | Telemetry | Remote controls | Tested |
| --- | --- | --- | --- |
| **Deepal S07** | REST cloud API, plus opt-in live MQTT updates | Lock, windows, boot, climate, charging, lights, horn, seat and steering-wheel heating | UK and AU S07 |
| **Deepal S05** | MQTT | Lock, windows and boot only; off until you enable commands with the control PIN | Telemetry by upstream authors (Portugal, Israel). The MQTT commands, wake and changes in this fork have **not** been tested on an S05 |
| **Deepal E07** | SDA REST endpoint (`protocolType: SDA-MQTT`) | **None** | Telemetry confirmed on an AU E07 |
| **Other models** (SL03, L07 and others) | Depends on the `protocolType` the car reports | Depends on the `protocolType` | **Untested.** Reports welcome |

The integration chooses its behaviour from the `protocolType` the cloud reports for your car, not from its model name. A model that reports `TLV` should behave like the S07, `MQTT` like the S05 and `SDA-MQTT` like the E07, but none has been tried. If you have one, a **Download diagnostics** file (with **Enable redacted API logging** on) shows what it reports.

## Supported Regions

Login has been confirmed in **Australia, Israel, Portugal and the United Kingdom**. Belgium and Spain are reported working by other Deepal integrations on the same European cluster. Many more countries across six regional clusters are listed but unverified: see [Supported regions](docs/regions.md).

If login fails for a region, the account may be homed on a different cluster: please open an issue with the country and the diagnostics file.

## Requirements and languages

- **Home Assistant 2026.3.0 or newer.** That is the first version that reads the integration's own brand icons, and the newest releases are what this integration is developed against; older versions are not tested.
- The setup, options and repair screens are available in English, Spanish, Portuguese, Italian and Dutch (first drafts, not reviewed by native speakers; corrections welcome). Entity names stay in English so entity IDs and the dashboard examples are the same for everyone.

## Installation

### HACS

1. Open HACS in Home Assistant.
2. Go to **Integrations**.
3. Open the three-dot menu and choose **Custom repositories**.
4. Add `https://github.com/BeauGiles/ha-deepal-cloud` as an **Integration** repository.
5. Install **Changan Deepal Cloud** from HACS.
6. Restart Home Assistant.

### Coming from danperks/ha-deepal?

This fork is built on [danperks/ha-deepal](https://github.com/danperks/ha-deepal) (see [About This Integration](#about-this-integration)). I started from it because it already had account login, instead of capturing cookies and tokens as my original integration did, and remote commands, instead of read-only data. I kept the same integration name (`deepal`) so anyone already on this fork keeps their setup and history when they upgrade. The catch is that the two cannot be installed side by side. On Home Assistant 2026.11 and newer the Marketplace refuses to install this repository over the original, with a message like "The deepal directory belongs to danperks/ha-deepal".

There are two ways round it.

> [!CAUTION]
> Take a backup first either way.

- **Start clean (the route the Marketplace itself asks for, recommended).** Delete the Deepal entry under **Settings -> Devices & services**, uninstall danperks/ha-deepal, install this repository, then set the integration up again. You will need to sign in again.
- **Replace the files by hand.** Download the source of the release you want, copy its `custom_components/deepal` folder over the one in your `config` folder (File editor, Samba or SSH) and restart. This keeps the existing entry. It is **not tested** on the 2026.11 Marketplace, which may still list the old repository as the owner.

The Marketplace warns that uninstalling removes the integration's devices and entities. Your recorded history should stay in the database. Once you set the integration up again, any entity that comes back with the same ID picks its history up again, and automations and dashboards that use it work again. Some entity IDs will differ from the original, so expect to fix a few. [This page](docs/migrating-from-danperks.md) lists every entity that was renamed. Per-entity settings such as renames, areas and labels are lost.

### Manual

1. Copy `custom_components/deepal` into your Home Assistant `custom_components` directory.
2. Restart Home Assistant.

## Setup

Once installed in HACS or manually:

[![Open your Home Assistant instance and start setting up Changan Deepal Cloud.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=deepal)

You can also configure it manually from **Settings -> Devices & services -> Add integration**, then search for **Changan Deepal Cloud**.

### Logging in

Choose **Email code**, **Phone/SMS code** or **Password (experimental)**, with the same account details as the official Deepal app. If phone/SMS login says the account is not registered, try email-code login instead. If no SMS code ever arrives (Spanish testers report Deepal stopped delivering them in September 2026), cancel and start again with email-code login. You can choose whether to enable remote commands; they require the same control PIN used by the official Deepal app.

After a code is sent you can enter it, resend it, or change the email address or number. Codes can land in the spam folder. Requesting several codes in a row makes Changan block new ones for a while, and the login says so: wait before trying again. Password login is confirmed for email accounts in Australia; mobile-number password login is untested. The password is used once and not stored.

### A separate account for Home Assistant (recommended)

Changan allows one session per account. When the same account logs in somewhere else, such as the Deepal app on your phone, Home Assistant is logged out ("logged in on another device") and needs a new login. The same happens the other way round.

The fix is to give Home Assistant its own account, with the car shared to it from your main account:

1. In the Deepal app, create a second account with a different email address.
2. Signed in with your **main** account, open the car, tap **Share** and invite the new account.
3. Sign in to the app with the **new** account and accept the shared car.
4. For lock, window and boot commands, create the control PIN with the new account: try one of those commands in the app and it asks you to create a PIN. Climate, lights and horn don't need it.
5. Sign out of the app, then add the integration in Home Assistant with the **new** account. Your phone can stay signed in with the main account.

## Configuration

After setup, **Configure** holds the poll intervals and options, and only shows the settings that apply to your car (for example, an E07 has no remote command or live MQTT settings). To log in again without removing the integration, use **Reconfigure** in the integration's three-dot menu.

### Polling and intervals

**Configure** has two intervals, and shows only the ones that apply to your car:

- **Status poll interval** (default 60 s): how often Home Assistant reads the car's status from the cloud. It reads the cloud's copy and never wakes the car.
- **Vehicle refresh interval** (default 300 s, S07 with remote commands on): how often Home Assistant asks the car to send fresh data to the cloud. Each request is followed by a few quick status checks, so it costs more calls than a status poll. It's skipped while live pushes are arriving, since the data is already fresh. With live MQTT on, it slows to every 30 minutes while the car is parked, off and unplugged, since switching it on or plugging it in starts pushes by itself. The S05 doesn't have it: it gets fresh data over MQTT.

The vehicle list is read hourly, and the S07's OTA status and firmware version every 6 hours, since they rarely change. All three are also read at startup.

**Keep a live MQTT connection** (S05 and S07) isn't an interval: the car pushes changes about every 30 seconds while it's awake, and the polls keep running underneath. Values the poll doesn't have, such as Speed, Charging power and Battery power, go unknown five minutes after the pushes stop and come back with the next one.

[Polling, calls and data sources](docs/polling-and-data-sources.md) lists every call per model, what each costs, and which values come from the poll or from live MQTT.

## Location

**Experimental and off by default.** Turn on **Vehicle location** under **Configure** to get a **Location** device tracker for the car. While it is off, Home Assistant keeps no position for the car: the tracker is removed and the position is dropped from every update, including **Raw condition data**. Entries set up before this option existed keep their tracker until you turn it off.

**S05 and S07.** The S05 reports its GPS position over MQTT. The S07 (`TLV`) reports it in its REST condition, so the tracker updates with each poll, and with **Keep a live MQTT connection** on it also moves with each live push (about every 30 seconds while the car is awake). Confirmed on an Australian S07, where it can still flick between Home and Away while parked, or stay unknown when the car sends no GPS fix; untested on a real S05. The E07 (`SDA-MQTT`) does not report location, so it has no tracker or option. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

A reading that would mean travelling faster than 300 km/h is held back for one update, since the cloud occasionally sends a position tens of kilometres off; if the next reading agrees, it's accepted.

The tracker shows the car's zone (for example **Home**) or **Away**, with altitude, heading, satellite count, GPS time and whether location sharing is on as attributes. Speed is a separate **Speed** sensor. On the S07 it comes from the live MQTT `vehicleSpeed` signal, so it needs **Keep a live MQTT connection** on. It updates with each push, about every 30 seconds, so it's a rough guide rather than a speedometer. It goes unknown five minutes after the live pushes stop, and comes back with the next one. The integration does not look up a street address, because that would send the car's position to a third-party service. If you want one, a reverse-geocoding integration such as [Places](https://github.com/custom-components/places) can read this tracker.

**Location sharing.** The car has to share its location. If it reports sharing as off, Home Assistant raises a repair.

- **S07:** turn location sharing on in the car's privacy settings. No QR code is needed, and the repair clears on the next refresh.
- **S05:** the head unit shares location only after you allow it under **Privacy → Location permission**. That screen shows a QR code. Paste the QR URL, or the bare `qrCode` value, into the repair, into **Location permission QR URL** under **Configure** (shown only on an S05 while sharing is off), or into the `deepal.authorize_qr` service (pass `qr_code`, and `entry_id` when more than one Deepal vehicle is set up). The URL is used once and is not saved. No control PIN is required.

The tracker stays unavailable until sharing is on and the car has reported a position.

## Engineering menu code

> [!CAUTION]
> **Unofficial, community research, at your own risk.** The `deepal.get_engineering_code` service returns the daily code for the head unit's hidden engineering (service) menu. That menu is meant for service technicians. Changing settings there can turn off features or safety systems, cause faults, leave the car unusable, or affect your warranty. Don't use it while driving. The authors are not responsible for any damage, injury, loss or other consequences.

The code is worked out in Home Assistant from the car's VIN and the date in China (the head unit runs on China time). Nothing is sent to the car or the cloud. The method is community reverse-engineered, from [vladpopovv/deepal-s07-code-generator](https://github.com/vladpopovv/deepal-s07-code-generator) and [safeboxever/deepal_engineer_code](https://github.com/safeboxever/deepal_engineer_code). It is not from Changan or Deepal, and is only reported to work on head-unit firmware up to 3.0.

Run it from **Developer Tools → Actions**. The response has today's and tomorrow's codes: try `code` first, then the `alternatives`, then tomorrow's. Pass `date` (`YYYY-MM-DD`) for another day, and `entry_id` when more than one Deepal vehicle is set up.

## Features

- Email-code, phone/SMS-code and (experimental) password login through Home Assistant, with native reauthentication/repair when the cloud session is invalidated, and **Reconfigure** to log in again without losing entities or settings. Email password login is confirmed on an Australian account; mobile password login is untested.
- Telemetry sensors and binary sensors with friendly names, including **Any door** and **Any window** (on if any door or window is open). Entities are only created for data your car actually reports, and added later if it first appears later.
- **Download diagnostics** on the device page: protocol detection, mapped and raw signals, and which signals no entity reads yet. VIN, plate, location and tokens are redacted.
- Manual *Refresh vehicle data* button. On MQTT vehicles it wakes a car whose last report is stale, at most once per 5 minutes; the periodic poll never wakes the car.

Commands run one at a time in order (up to four queued). Open/closed buttons have no confirmation prompt at integration level; if you want one, set a confirmation on the dashboard card's tap action.

✅ supported · 🧪 experimental (inferred from one car's report) · ◐ only on cars that report it · ➖ not available

### Read

| Feature | S07 | S05 | E07 |
| --- | :---: | :---: | :---: |
| State of charge, range | ✅ | ✅ | ✅ |
| Charging status, current, remaining charge time | ✅ | ✅ | 🧪 |
| Charging cable / gun connected | ✅ | ✅ | 🧪 |
| Charge limit (read) | ✅ | ➖ | ➖ |
| Charging schedule (read) | ✅ | 🧪¹ ² | ➖ |
| Doors, windows, boot, Any door/Any window | ✅ | ✅ | ✅ |
| Door lock status | ✅ | ✅ | ◐ |
| Cabin climate status | ✅ | ✅ | ✅ |
| Inside temperature, cabin humidity | ✅ | ◐ | ◐ |
| Cabin air quality / PM2.5 | ◐ | ◐ | ➖ |
| Outside temperature | ➖ | ◐ | ➖ |
| Tyre pressure | ✅ | ✅ | ➖ |
| Tyre pressure warning flag | 🧪³ | ✅ | ➖ |
| Lights (beams, position, turn signals) | ✅ | ✅ | ✅ |
| Fog lamps | 🧪³ | ◐ | ➖ |
| Bonnet | 🧪³ | ◐ | ◐ |
| Front boot | 🧪³ | ➖ | ➖ |
| Speed | ✅³ | ➖ | ◐ |
| Charging power (kW) | ✅³ | ➖ | ➖ |
| Battery power (kW, driving and regen) | ✅³ | ➖ | ➖ |
| Dashboard warning lights | 🧪³ ⁵ | 🧪 | ➖ |
| Location (device tracker) | 🧪⁶ | 🧪⁶ | ➖ |
| Live updates between polls | ✅³ | 🧪³ | ➖ |
| Seat heating / ventilation status | ✅ | ✅ | ◐ |
| Steering wheel heater status | ✅ | ➖ | ➖ |
| Odometer | ✅ | ✅ | ✅ |
| Vehicle image, VIN, OTA status | ✅ | ◐ | ◐ |
| Firmware update entity (read-only) | ✅ | ➖ | ➖ |

¹ Opt-in, and untested on a real S05.
² BEV only; not implemented for the S05 PHEV, whose charging-schedule plan behaves differently.
³ With **Keep a live MQTT connection** on. On the S07 these come from the live pushes; REST doesn't have them.
⁵ Only if the car sends the same signals as the S05. Not seen on an S07 yet.
⁶ With **Vehicle location** on in **Configure** (off for new setups). See [Location](#location).

### Control

| Feature | S07 | S05 | E07 |
| --- | :---: | :---: | :---: |
| Lock / unlock | ✅ | 🧪¹ | ➖ |
| Windows, boot (open/close) | ✅ | 🧪¹ | ➖ |
| Flash lights, honk horn | ✅ | ➖ | ➖ |
| Cabin climate start/stop, target temperature | ✅ | 🧪¹ | ➖ |
| Charge limit | ✅ | ➖ | ➖ |
| Charging schedule | ✅ | 🧪¹ ² | ➖ |
| Seat heating/ventilation level, steering wheel heater | ✅ | 🧪¹ | ➖ |
| Front defrost | ➖⁴ | ➖ | ➖ |
| Manual refresh (wakes a stale car) | ✅ | ✅ | ➖³ |

¹ Opt-in, and untested on a real S05.
² BEV only; not implemented for the S05 PHEV, whose charging-schedule plan behaves differently.
³ The E07 uses a REST endpoint, which doesn't need a wake request.
⁴ The S07 has no remote defrost: its app has no control for it and Changan's cloud rejects the command. An experimental switch (request shape from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative), MIT) is still created for any REST car whose app feature list includes defrost.

> [!CAUTION]
> Commands act on a real car. You are responsible for how you use them and for any automations you build on them.

Entities by platform, and the two services, are listed in [Entities and services](docs/entities.md).

## Troubleshooting

- **A sensor is missing:** entities are only created once your car reports the data. Download the diagnostics from the device page and check `unmapped_signals` for data no entity reads yet.
- **Logging:** under **Configure**, tick *Enable redacted API logging* and reproduce the problem. Then use **Download diagnostics** on the device page: its `api_capture` section holds the last 300 REST and MQTT exchanges, redacted, so that one file is enough for a bug report. The same exchanges also appear as `Deepal` lines in **Settings -> System -> Logs**. Tokens, PINs, keys, VIN, plate and location are filtered, but check before sharing. The capture is kept in memory only and is cleared when Home Assistant restarts or the integration reloads.
- **`APIGW_-1_7_01_004 invalided token` on an S05:** the cloud rejected the token for the MQTT setup. The integration tries the other token it knows about, then falls back to the REST condition (which may show less data) and retries MQTT every few minutes. If it persists, download the diagnostics (they show `mqtt_last_error`) and open an issue.
- **"The Deepal API rate limited the request":** the cloud asked the integration to slow down. It stops calling the API for the time the gateway asks (at least a minute) and carries on by itself; no action is needed.
- **`APP_1_1_02_005 ... logged in on another device`:** the official app or another client signed in with the same account. Use a separate Deepal account for Home Assistant, shared from your main account, and avoid repeated login attempts, which can trigger a rate limit.
- **"Power is not off" (result code 1032):** the car is powered on and refuses the remote command. Check the Power status entity; switch the car off, or wait for it to power down, and try again.
- **Commands fail while data still updates:** open the integration's three-dot menu, choose **Reconfigure** and log in again. That registers a fresh command-signing key and keeps your entities and settings.
- **Reporting a new model or region:** please attach the diagnostics file (while the car is charging if it is a charging problem) to a GitHub issue.
- **A value changed and changed back without showing:** a change that starts and ends between two polls (for example a quick unlock-and-lock) can be missed. Live MQTT narrows the gap while the car is awake.

## Known Limitations

- **E07:** No remote controls. The app sends them over a separate MQTT broker that is not implemented. Tyre pressures, outside temperature and humidity are not mapped yet, and the charging-state mapping is inferred from one car's report.
- **S05:** The MQTT telemetry changes (including the charging-state mapping), the wake and the lock/window/boot commands in this fork have not been tested on a real S05. The command protocol comes from [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal), validated there on an Israel-market S05.
- **S05 live MQTT session (opt-in, off by default):** also untested on a real S05. Only for a vehicle reporting protocol `MQTT`; excluded for the E07, which is not known to work with it.
- **S07 live MQTT updates (opt-in, off by default):** confirmed on an Australian S07 only. The car pushes a report about every 30 seconds while it's awake, and nothing while it sleeps, so the normal poll keeps running underneath. Values checked against the REST data update live (doors, locks, windows, lights, tyres, range, odometer, charge level, charge limit, remaining charge time, charging currents, cabin temperature, plug state and Vehicle status); the rest still comes from the poll. See [Polling, calls and data sources](docs/polling-and-data-sources.md) for the full list. S07s on other clusters may not have a broker, and the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters are unknown (they still use the European one).
- **S05 charge schedule (BEV only, opt-in):** also untested on a real S05. Needs a plan already set in the official app before Home Assistant can read or change it, same limitation as the S07. Not implemented for the S05 PHEV, whose schedule plan behaves differently (reverse-engineered by [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative), MIT).
- **S05 cabin climate, seat heating/ventilation and steering-wheel heating (opt-in):** also untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal), who describe it as "limited live use" on their side too.
- **Location device tracker (requires location sharing on the head unit):** confirmed on an Australian S07, untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal). The E07 does not report location.
- **The Lower/Raise windows and Open/Close boot buttons** are confirmed working on an S07. They are untested on the S05, and the command queue (several commands in quick succession) is covered by unit tests but has not been checked on a real car.
- **Other regions and models** are unverified (see above).
- Only the data the cloud provides is available; some cars report only while awake.

## More documentation

- [Entities and services](docs/entities.md): every entity by platform, and the `deepal.set_charge_window` and `deepal.send_test_ac_command` services.
- [Polling, calls and data sources](docs/polling-and-data-sources.md): every call per model, and which values come from the poll or from live MQTT.
- [Diagnostics](docs/diagnostics.md): what Download diagnostics contains, and the read-only endpoint probes.
- [Supported regions](docs/regions.md): every country and its cluster.
- [Example automations](docs/example-automations.md): alerts for low tyre pressure, a door left open, lights left on, a lost cloud connection and more.
- [Charging on your Lock Screen](docs/live-activities.md): iOS Live Activities or Android Live Updates with just the Home Assistant Companion app.
- [Migrating from danperks/ha-deepal](docs/migrating-from-danperks.md): every renamed entity.
- [Testing](TESTING.md): what has been checked on a real car, and what still needs checking. Open work is in [TODO.md](TODO.md).
- Developer notes: [MQTT on every car](docs/mqtt-app-findings.md) and [the E07 (SDA) interface](docs/sda-app-findings.md).

## Credits

- [danperks/ha-deepal](https://github.com/danperks/ha-deepal) for the base integration, and for the seat and steering-wheel control requests and the Spain, Italy and Netherlands regions.
- [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal) for the S05 MQTT command protocol.
- [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT) for the E07 SDA request shape and signal mapping, S05 payload key names, and the ideas behind diagnostics, the wake, the image fallback and the `H:MM` sensor. See [NOTICE.md](NOTICE.md).
- [DylanTusler/ha-deepal](https://github.com/DylanTusler/ha-deepal) for Australia region support.
- [vladpopovv/deepal-s07-code-generator](https://github.com/vladpopovv/deepal-s07-code-generator) and [safeboxever/deepal_engineer_code](https://github.com/safeboxever/deepal_engineer_code) for the community-researched engineering menu code method. `deepal.get_engineering_code` is a fresh Python implementation of that method, with no code copied from either repo.
- @timalpipo for testing on a live AU E07.

The MIT licence in [LICENSE](LICENSE) covers my own work. danperks/ha-deepal, kobizz/ha-deepal and DylanTusler/ha-deepal don't publish a licence, so the parts that come from them stay their authors'. [NOTICE.md](NOTICE.md) has the details.

## Disclaimer

This is an independent project. It is not affiliated with, authorized by, endorsed by, or in any way officially connected with Changan Automobile Co., Ltd., Deepal, or any of their subsidiaries. Any trademarks mentioned are the property of their respective owners.

> [!WARNING]
> **Unofficial access.** It was built by reverse engineering how the Deepal app talks to Changan's servers. It does not use a published API. Changan or Deepal can change that at any time, with no warning and no migration path.

- **Terms of service.** Using it may breach the Deepal terms of service in some regions, and could lead to your account being limited or blocked. Consider using a secondary account that has been given access to your car, not your main one.
- **It controls a real car.** Commands such as lock, unlock, start climate and start charging act on your actual vehicle. You are responsible for how you use them, and for automations you build on them. Do not rely on this for anything safety critical.
- **Engineering menu code.** The `deepal.get_engineering_code` service is based on community research only. Anything you do in the head unit's engineering menu is entirely at your own risk; see [Engineering menu code](#engineering-menu-code).
- **Your credentials.** Sign-in tokens are stored in your Home Assistant configuration. Protect your Home Assistant backups and access accordingly.
- **No warranty and no support from Changan or Deepal.** Use it at your own risk. It is provided as is, as set out in the licence. The authors are not responsible for any consequences of using it, including vehicle malfunctions, warranty implications or account restrictions. **Please do not contact Changan, Deepal or your dealer for help with this integration**; open an issue here instead.

This is also early reverse-engineering work. Expect breaking changes, incomplete model support, and occasional cloud API/session issues. There is no official Home Assistant integration for Deepal at the time of writing; this project exists to fill that gap.
