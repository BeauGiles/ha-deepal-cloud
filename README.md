# Changan Deepal Cloud for Home Assistant

<p align="center">
  <img src="https://raw.githubusercontent.com/BeauGiles/ha-deepal-cloud/main/icon.png" alt="Deepal logo" width="160">
</p>

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)

Custom Home Assistant integration for the Changan Deepal cloud API.

It supports the **Deepal S07** (telemetry and remote controls), the **Deepal S05** (MQTT telemetry, with opt-in lock, window and boot controls) and the **Deepal E07** (telemetry only). See [Supported Vehicles](#supported-vehicles) for what has actually been tested on each.

> [!IMPORTANT]
> **Upgrading from 0.3.x?** Windows and Boot are now buttons instead of covers, and sensors are only created for data your car reports. See the [0.4.0 upgrade notes](CHANGELOG.md#040---2026-10-25) before updating.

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
- Logging in through this integration can log you out of the official Deepal app or other devices. Likewise, logging back into the official app may invalidate the Home Assistant session. See [Recommended: a separate account for Home Assistant](#recommended-a-separate-account-for-home-assistant).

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

The full country list below (which countries exist, and which of the six clusters each
one is homed on) was read directly from Changan's own `intl-app-auth/api/country/register-list/v2`
endpoint - called once per cluster, with no account or login required - and cross-checked
against the official app binary. That confirms the *country belongs to that cluster*;
it does **not** confirm login actually succeeds for an account registered there, which is
a separate thing this integration has only verified for the four countries below.

* **Confirmed working:** Australia, Israel, Portugal, and the United Kingdom.
* **Belgium:** [danperks/ha-deepal](https://github.com/danperks/ha-deepal) reports Belgium working on the same European cluster this integration uses - Netherlands-delivered vehicles are often registered under Belgium (`BE`) rather than the Netherlands, and a Dutch-dealer account that gets "Account not registered" logging in under the Netherlands can succeed under Belgium instead. It has not been confirmed through this integration yet.
* **Spain:** the Spanish community integration [manuelem1984/dec_deepal](https://github.com/manuelem1984/dec_deepal) reports Spain working with an S05 on the same European cluster this integration uses. It has not been confirmed through this integration yet.
* **Added but unverified, European cluster:** Albania, Austria, Bosnia and Herzegovina, Bulgaria, Croatia, Cyprus, Czechia, Denmark, Estonia, Finland, France, Germany, Greece, Hungary, Iceland, Ireland, Italy, Latvia, Lithuania, Luxembourg, Malta, Montenegro, the Netherlands, North Macedonia, Norway, Poland, Romania, Serbia, Slovakia, Slovenia, Sweden, Switzerland and Turkey. Norway (`NO`, +47) was first ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT); the other 22 were added once the register-list call above confirmed they're on the same cluster.
* **Added but unverified, Singapore cluster:** Cambodia, Hong Kong, Indonesia, Laos, Macau, Malaysia, Mongolia, Nepal, New Zealand, Pakistan, the Philippines, Singapore, Sri Lanka, Thailand and Vietnam (assumed to share Australia's Singapore cluster; confirmed to share its register-list, not its login).
* **Added but unverified, Mexican cluster:** Brazil, Chile, Colombia, Costa Rica, Ecuador, Mexico and Peru. First ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), who note that whether Changan actually accepts an account from these countries is still up to their backend; the register-list call confirmed all seven (their list omitted Ecuador) and the two host URLs.
* **Added but unverified, Gulf cluster:** Bahrain, Egypt, Iraq, Jordan, Kuwait, Oman, Qatar and the United Arab Emirates. This cluster isn't in any other Deepal integration we know of - found entirely from the register-list call and the app binary.
* **Added but unverified, Saudi Arabia:** Saudi Arabia has its own cluster, separate from the Gulf one above - also found from the register-list call.
* **Added but unverified, CIS cluster:** Armenia, Azerbaijan, Belarus, Kazakhstan, Kyrgyzstan, Moldova, Russia, Tajikistan and Uzbekistan. This cluster's register-list advertises mobile/SMS login only (no email option), unlike every other cluster - login may behave differently here even once the cluster itself works.

If login fails for a region, the account may be homed on a different cluster: please open an issue with the country and the diagnostics file.

## Current Features

**All vehicles**
- Email-code, phone/SMS-code and (experimental) password login through Home Assistant, with native reauthentication/repair when the cloud session is invalidated. Email password login is confirmed on an Australian account; mobile password login is untested.
- Telemetry sensors and binary sensors with friendly names, including **Any door** and **Any window** (on if any door or window is open). Entities are only created for data your car actually reports, and added later if it first appears later.
- **Download diagnostics** on the device page: protocol detection, mapped and raw signals, and which signals no entity reads yet. VIN, plate, location and tokens are redacted.
- Manual *Refresh vehicle data* button. On MQTT vehicles it wakes a car whose last report is stale, at most once per 5 minutes; the periodic poll never wakes the car.

Commands run one at a time in order (up to four queued). Open/closed buttons have no confirmation prompt at integration level; if you want one, set a confirmation on the dashboard card's tap action.

## Features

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
| Outside temperature | 🧪³ ⁴ | ◐ | ➖ |
| Tyre pressure | ✅ | ✅ | ➖ |
| Tyre pressure warning flag | 🧪³ | ✅ | ➖ |
| Lights (beams, position, turn signals) | ✅ | ✅ | ✅ |
| Fog lamps | 🧪³ | ◐ | ➖ |
| Bonnet | 🧪³ | ◐ | ◐ |
| Front boot | 🧪³ | ➖ | ➖ |
| Speed | 🧪³ | ➖ | ◐ |
| Charging power (kW) | ✅³ | ➖ | ➖ |
| Dashboard warning lights | 🧪³ ⁵ | 🧪 | ➖ |
| Location (device tracker) | ✅⁶ | 🧪⁶ | ➖ |
| Live updates between polls | ✅³ | 🧪³ | ➖ |
| Seat heating / ventilation status | ✅ | ✅ | ◐ |
| Steering wheel heater status | ✅ | ➖ | ➖ |
| Odometer | ✅ | ✅ | ✅ |
| Vehicle image, VIN, OTA status | ✅ | ◐ | ◐ |

¹ Opt-in, and untested on a real S05.
² BEV only; not implemented for the S05 PHEV, whose charging-schedule plan behaves differently.
³ With **Keep a live MQTT connection** on. On the S07 these come from the live pushes; REST doesn't have them.
⁴ The scale is a best guess from one reading; see the changelog.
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
| Front defrost | 🧪⁴ | ➖ | ➖ |
| Manual refresh (wakes a stale car) | ✅ | ✅ | ➖³ |

¹ Opt-in, and untested on a real S05.
² BEV only; not implemented for the S05 PHEV, whose charging-schedule plan behaves differently.
³ The E07 uses a REST endpoint, which doesn't need a wake request.
⁴ Experimental: request shape ported from [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT), unconfirmed end-to-end on a real car - built on the same signed-command pattern already proven for doors/windows/trunk, with only the exact field names being a guess. Please report back (an issue, either way) once you've tried it.

> [!CAUTION]
> Commands act on a real car. You are responsible for how you use them and for any automations you build on them.

### Entities by platform

| Platform | Examples |
| --- | --- |
| Sensor | State of charge, Estimated range, Odometer, Charging status, Charging current, Remaining charge time, Tyre pressures, Lowest tyre pressure, Inside/Outside temperature, Cabin humidity, Power status, OTA status, Vehicle image URL |
| Binary sensor | Any door, Any window, individual doors/windows, Boot, Driver/Passenger door locked, Charging cable, DC charge gun, Charging, Charging schedule enabled, Vehicle connected, lights, Seat heater/ventilation on, Tyre pressure warning (S05), Low tyre pressure |
| Lock | Door lock (S07, opt-in S05) |
| Climate | Cabin climate (control on S07, read-only elsewhere) |
| Number | Charge limit, Seat heater/ventilation level (S07 only) |
| Switch | Charging schedule enabled, Steering wheel heater (S07 only), Front defrost (S07 only, experimental) |
| Time | Charging schedule start/end (S07 only) |
| Button | Refresh vehicle data, Flash lights, Honk horn, Lower/Raise windows, Open/Close boot |
| Image | Vehicle image (falls back to the Deepal logo when the picture is unavailable) |
| Device tracker | Location (S05 and S07, after location permission is authorised - see [Location](#location)) |

VIN is used as the device serial number. The car's firmware version shows as the device's Firmware/software version (REST/S07 only). An OTA status sensor is created where the car provides one. Remaining charge time is available both as minutes and as an `H:MM` sensor for dashboards. Entity names follow Home Assistant's sentence-case convention.

**Low tyre pressure.** The Lowest tyre pressure sensor and Low tyre pressure binary sensor are built in on every vehicle that reports any tyre pressure (not just the per-wheel warning flags, which are S05 MQTT only) - the same thing a `min_max` + `threshold` helper pair would do by hand. The warning threshold defaults to 230 kPa and is configurable per vehicle under **Configure**.

**`deepal.set_charge_window` service.** Sets the Charging schedule start and end times in one call, without disturbing whether each is currently on or off (the plain switch and the Time entities always set both together). Target the Charging schedule switch entity. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

**`deepal.send_test_ac_command` service (experimental, REST/S07 only).** Sends a raw, guessed `command` value to the air-conditioner control endpoint, keeping everything else the same as a normal AC-on command. For testing undocumented command strings found in the official app's code - `rapid_cool`/`rapid_warm`-style rapid cooling/warming, pre-defrost, air purification - that this integration has not confirmed do anything. Target the Cabin climate entity. Nothing in the integration sends anything other than the proven `"air"` command on its own; this is purely a tool for finding out what else the endpoint accepts. Please share what you find (or don't) in an issue.

### Diagnostics probes

Beyond the regular telemetry sensors, every **Download diagnostics** click also tries a handful of read-only endpoints found in the official app (v1.12.0) that this integration doesn't otherwise use, under `endpoint_probes` in the file. They're reported for visibility only - nothing in the integration acts on the result, and none of them ever change what you see in Home Assistant. This is the only way anything here gets upgraded from "found in the app binary" to "confirmed real data" - if you're on an S05 or E07 and willing to share a download, it directly helps close these gaps.

✅ confirmed to return data · ⚠️ confirmed to fail (reported why, harmless) · 🆕 untested, never tried against a real car

**REST (S07) and MQTT (S05) - same set, called the same way:**

| Probe | S07 | S05 |
| --- | :---: | :---: |
| `function-config` (v1) | ✅ | 🆕 |
| `function-config` (v2) | ⚠️ 404 - doesn't exist | 🆕 |
| `vehicle/condition` (v2) | ⚠️ generic server error | 🆕 |
| `departure-plans/plan-list` | ✅ (empty on every car seen so far) | 🆕 |
| `ota/check-latest-version` | ✅ | 🆕 |
| `charge/plans` | 🆕 | 🆕 |
| `car/detail` | 🆕 | 🆕 |
| `car/get-vehicle-model` | 🆕 | 🆕 |
| `car/setting` | 🆕 | 🆕 |
| `shares/vehicle-permissions` | 🆕 | 🆕 |

S05 probing is itself new - previously skipped entirely, since nobody had ever confirmed this fork works on a real S05 at all.

**SDA (E07) - a separate set, over the SDA gateway instead:**

| Probe | E07 |
| --- | :---: |
| `app-func/get-function` | 🆕 |
| `car-event/last` | 🆕 |
| `car-ctrl/get-mqtt-server-config` | 🆕 |
| `ota/get-task`, `ota/get-progress`, `ota/get-upgrade-history` | 🆕 |
| `res/ota/list` | 🆕 |
| `vin-charge/list`, `vin-charge/status` | 🆕 |
| `car/my-car-list`, `car/my-device-list` | 🆕 |
| `car-auth/get-car-auth-list` | 🆕 |
| `pin/get-pin-status` | 🆕 |

Every single E07 probe is untested - no diagnostics download with any of them has ever been shared (see [issue #5](https://github.com/BeauGiles/ha-deepal-cloud/issues/5)). The `ota/*` ones on both sides are of particular interest: the device's Firmware/software version only works on REST (S07) today (see [Entities by platform](#entities-by-platform) above), because that's the only vehicle type where an OTA version string has actually been confirmed. If `ota/check-latest-version` (S05) or any of the E07 OTA probes turn out to return a usable version too, that's the path to adding it there as well.

**Live, not just in a download:** the "SDA data" and "MQTT data" diagnostic sensors list every raw signal the car reports that no entity reads yet, live and continuously - not just once per diagnostics download. They're enabled by default while support for these cars is this early-stage.

| Car | Protocol | Raw-signal sensor | When it's created |
|---|---|---|---|
| S05 | `MQTT` | MQTT data | Always: the S05 gets its condition over MQTT on every poll |
| S07 | `TLV` | MQTT data | Only with **Keep a live MQTT connection** on, since the S07 otherwise polls over REST |
| E07 | `SDA-MQTT` | SDA data | Always: its condition comes from the SDA endpoint. The live option doesn't apply yet |
| Other cars | REST | None | Only the Raw condition data sensor (disabled by default) |

On an S07, changing the option reloads the integration, so the sensor appears or goes away straight away. It fills in after the first push (about 30 seconds while the car is awake) and stays unknown while the car sleeps. The diagnostics download's `live_mqtt` section tells a sleeping car apart from an error.

## Known Limitations

- **E07:** No remote controls. The app sends them over a separate MQTT broker that is not implemented. Tyre pressures, outside temperature and humidity are not mapped yet, and the charging-state mapping is inferred from one car's report.
- **S05:** The MQTT telemetry changes (including the charging-state mapping), the wake and the lock/window/boot commands in this fork have not been tested on a real S05. The command protocol comes from [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal), validated there on an Israel-market S05.
- **S05 live MQTT session (opt-in, off by default):** also untested on a real S05. Only for a vehicle reporting protocol `MQTT`; excluded for the E07, which is not known to work with it.
- **S07 live MQTT updates (opt-in, off by default):** confirmed on an Australian S07 only. The car pushes a report about every 30 seconds while it's awake, and nothing while it sleeps, so the normal poll keeps running underneath. Values checked against the REST data update live (doors, locks, windows, lights, tyres, range, odometer, charge level, charge limit, remaining charge time, charging currents and cabin temperature); the rest still comes from the poll. See [Polling, calls and data sources](docs/polling-and-data-sources.md) for the full list. S07s on other clusters may not have a broker, and the CA hosts for the Latin American, Middle Eastern, Saudi and CIS clusters are unknown (they still use the European one).
- **S05 charge schedule (BEV only, opt-in):** also untested on a real S05. Needs a plan already set in the official app before Home Assistant can read or change it, same limitation as the S07. Not implemented for the S05 PHEV, whose schedule plan behaves differently (reverse-engineered by [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative), MIT).
- **S05 cabin climate, seat heating/ventilation and steering-wheel heating (opt-in):** also untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal), who describe it as "limited live use" on their side too.
- **Location device tracker (requires location sharing on the head unit):** confirmed on an Australian S07, untested on a real S05. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal). The E07 does not report location.
- **The Lower/Raise windows and Open/Close boot buttons** are confirmed working on an S07. They are untested on the S05, and the command queue (several commands in quick succession) is covered by unit tests but has not been checked on a real car.
- **Other regions and models** are unverified (see above).
- Only the data the cloud provides is available; some cars report only while awake.

## Requirements and languages

- **Home Assistant 2026.3.0 or newer.** That is the first version that reads the integration's own brand icons, and the newest releases are what this integration is developed against; older versions are not tested.
- The setup, options and repair screens are available in English, Spanish, Portuguese, Italian and Dutch (first drafts, not reviewed by native speakers; corrections welcome). Entity names stay in English so entity IDs and the dashboard examples are the same for everyone.

## Recommended: a separate account for Home Assistant

Changan allows one session per account. When the same account logs in somewhere else, such as the Deepal app on your phone, Home Assistant is logged out ("logged in on another device") and needs a new login. The same happens the other way round.

[Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) recommends giving Home Assistant its own account, with the car shared to it. We haven't tried this ourselves yet.

1. In the Deepal app, create a second account with a different email address.
2. Signed in with your **main** account, open the car, tap **Share** and invite the new account.
3. Sign in to the app with the **new** account and accept the shared car.
4. For lock, window and boot commands, create the control PIN with the new account: try one of those commands in the app and it asks you to create a PIN. Climate, lights and horn don't need it.
5. Sign out of the app, then add the integration in Home Assistant with the **new** account. Your phone can stay signed in with the main account.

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

## Configuration

Once installed in HACS or manually:

[![Open your Home Assistant instance and start setting up Changan Deepal Cloud.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=deepal)

You can also configure it manually from **Settings -> Devices & services -> Add integration**, then search for **Changan Deepal Cloud**.

During setup, choose the same login method you use in the official Deepal app. If phone/SMS login says the account is not registered, try email-code login instead. If no SMS code ever arrives (Spanish testers report Deepal stopped delivering them in September 2026), cancel and start again with email-code login. You can choose whether to enable remote commands; they require the same control PIN used by the official Deepal app.

After setup, **Configure** holds the poll intervals and options, and only shows the settings that apply to your car (for example, an E07 has no remote command or live MQTT settings). To log in again without removing the integration, use **Reconfigure** in the integration's three-dot menu.

## Polling and intervals

**Configure** has two intervals, and shows only the ones that apply to your car:

- **Status poll interval** (default 60 s): how often Home Assistant reads the car's status from the cloud. It reads the cloud's copy and never wakes the car.
- **Vehicle refresh interval** (default 300 s, S07 with remote commands on): how often Home Assistant asks the car to send fresh data to the cloud. Each request is followed by a few quick status checks, so it costs more calls than a status poll. It's skipped while live pushes are arriving, since the data is already fresh. The S05 doesn't have it: it gets fresh data over MQTT.

The vehicle list is read hourly, and the S07's OTA status and firmware version every 6 hours, since they rarely change. All three are also read at startup.

**Keep a live MQTT connection** (S05 and S07) isn't an interval: the car pushes changes about every 30 seconds while it's awake, and the polls keep running underneath. Values the poll doesn't have, such as Speed and Charging power, go unknown five minutes after the pushes stop and come back with the next one.

[Polling, calls and data sources](docs/polling-and-data-sources.md) lists every call per model, what each costs, and which values come from the poll or from live MQTT.

## Location

**Off by default.** Turn on **Vehicle location** under **Configure** to get a **Location** device tracker for the car. While it is off, Home Assistant keeps no position for the car: the tracker is removed and the position is dropped from every update, including **Raw condition data**. Entries set up before this option existed keep their tracker until you turn it off.

**S05 and S07.** The S05 reports its GPS position over MQTT. The S07 (`TLV`) reports it in its REST condition, so the tracker updates with each poll, and with **Keep a live MQTT connection** on it also moves with each live push (about every 30 seconds while the car is awake). Confirmed on an Australian S07; untested on a real S05. The E07 (`SDA-MQTT`) does not report location, so it has no tracker or option. Ported from [danperks/ha-deepal](https://github.com/danperks/ha-deepal).

The tracker shows the car's zone (for example **Home**) or **Away**, with altitude, heading, satellite count, GPS time and whether location sharing is on as attributes. Speed is a separate **Speed** sensor. On the S07 it comes from the live MQTT `vehicleSpeed` signal, so it needs **Keep a live MQTT connection** on. That mapping is beta: it has only been seen at 0 on a parked car, and it keeps its last value between pushes, so it may lag after the car stops. The integration does not look up a street address, because that would send the car's position to a third-party service. If you want one, a reverse-geocoding integration such as [Places](https://github.com/custom-components/places) can read this tracker.

**Location sharing.** The car has to share its location. If it reports sharing as off, Home Assistant raises a repair.

- **S07:** turn location sharing on in the car's privacy settings. No QR code is needed, and the repair clears on the next refresh.
- **S05:** the head unit shares location only after you allow it under **Privacy → Location permission**. That screen shows a QR code. Paste the QR URL, or the bare `qrCode` value, into the repair, into **Location permission QR URL** under **Configure** (shown only on an S05 while sharing is off), or into the `deepal.authorize_qr` service (pass `qr_code`, and `entry_id` when more than one Deepal vehicle is set up). The URL is used once and is not saved. No control PIN is required.

The tracker stays unavailable until sharing is on and the car has reported a position.

## Troubleshooting

- **A sensor is missing:** entities are only created once your car reports the data. Download the diagnostics from the device page and check `unmapped_signals` for data no entity reads yet.
- **Logging:** under **Configure**, tick *Enable redacted API logging* and reproduce the problem. Then use **Download diagnostics** on the device page: its `api_capture` section holds the last 300 REST and MQTT exchanges, redacted, so that one file is enough for a bug report. The same exchanges also appear as `Deepal` lines in **Settings -> System -> Logs**. Tokens, PINs, keys, VIN, plate and location are filtered, but check before sharing. The capture is kept in memory only and is cleared when Home Assistant restarts or the integration reloads.
- **`APIGW_-1_7_01_004 invalided token` on an S05:** the cloud rejected the token for the MQTT setup. The integration tries the other token it knows about, then falls back to the REST condition (which may show less data) and retries MQTT every few minutes. If it persists, download the diagnostics (they show `mqtt_last_error`) and open an issue.
- **"The Deepal API rate limited the request":** the cloud asked the integration to slow down. It stops calling the API for the time the gateway asks (at least a minute) and carries on by itself; no action is needed.
- **`APP_1_1_02_005 ... logged in on another device`:** the official app or another client signed in with the same account. Use a separate Deepal account for Home Assistant, shared from your main account, and avoid repeated login attempts, which can trigger a rate limit.
- **"Power is not off" (result code 1032):** the car is powered on and refuses the remote command. Check the Power status entity; switch the car off, or wait for it to power down, and try again.
- **Commands fail while data still updates:** open the integration's three-dot menu, choose **Reconfigure** and log in again. That registers a fresh command-signing key and keeps your entities and settings.
- **Reporting a new model or region:** please attach the diagnostics file (while the car is charging if it is a charging problem) to a GitHub issue.

## Notes

- The integration polls cached cloud status every minute. S07 can also ask for refreshed vehicle data every 5 minutes when remote commands are enabled. MQTT vehicles read refreshed MQTT telemetry and do a fresh read after an acknowledged command. Both intervals are in **Configure**; see [Polling and intervals](#polling-and-intervals).
- A state change that both starts and ends between two polls (for example a quick unlock-and-lock) can be missed entirely. If something looks wrong only briefly, check whether it could have happened and reverted inside one polling interval before reporting it as a bug.
- After a command is accepted, the integration polls for the command result and refreshed vehicle state. It stops waiting once the cloud reports success, asking the car for fresh data once.
- If the account is used elsewhere, Home Assistant may need reauthentication.
- Developer notes on what the official app reveals about the E07 (SDA) interface: [docs/sda-app-findings.md](docs/sda-app-findings.md). Names only, unverified.
- Developer notes on MQTT for every car: what a real S07 sends, how the S05 differs (encryption, condition requests, commands), where the E07 stands, and which endpoints were tried: [docs/mqtt-app-findings.md](docs/mqtt-app-findings.md).
- Want your charging status on your Lock Screen (iOS Live Activities or Android Live Updates)? [docs/live-activities.md](docs/live-activities.md) has an automation that does it with just the official Home Assistant Companion app, no other integration needed.
- Looking for ideas for alerts (low tyre pressure, a door left open, lights left on, lost cloud connection...)? [docs/example-automations.md](docs/example-automations.md) has several, built on this integration's own entities.

## Credits

- [danperks/ha-deepal](https://github.com/danperks/ha-deepal) for the base integration, and for the seat and steering-wheel control requests and the Spain, Italy and Netherlands regions.
- [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal) for the S05 MQTT command protocol.
- [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT) for the E07 SDA request shape and signal mapping, S05 payload key names, and the ideas behind diagnostics, the wake, the image fallback and the `H:MM` sensor. See [NOTICE.md](NOTICE.md).
- [DylanTusler/ha-deepal](https://github.com/DylanTusler/ha-deepal) for Australia region support.
- @timalpipo for testing on a live AU E07.

The MIT licence in [LICENSE](LICENSE) covers my own work. danperks/ha-deepal, kobizz/ha-deepal and DylanTusler/ha-deepal don't publish a licence, so the parts that come from them stay their authors'. [NOTICE.md](NOTICE.md) has the details.

## Disclaimer

This is an independent project. It is not affiliated with, authorized by, endorsed by, or in any way officially connected with Changan Automobile Co., Ltd., Deepal, or any of their subsidiaries. Any trademarks mentioned are the property of their respective owners.

> [!WARNING]
> **Unofficial access.** It was built by reverse engineering how the Deepal app talks to Changan's servers. It does not use a published API. Changan or Deepal can change that at any time, with no warning and no migration path.

- **Terms of service.** Using it may breach the Deepal terms of service in some regions, and could lead to your account being limited or blocked. Consider using a secondary account that has been given access to your car, not your main one.
- **It controls a real car.** Commands such as lock, unlock, start climate and start charging act on your actual vehicle. You are responsible for how you use them, and for automations you build on them. Do not rely on this for anything safety critical.
- **Your credentials.** Sign-in tokens are stored in your Home Assistant configuration. Protect your Home Assistant backups and access accordingly.
- **No warranty and no support from Changan or Deepal.** Use it at your own risk. It is provided as is, as set out in the licence. The authors are not responsible for any consequences of using it, including vehicle malfunctions, warranty implications or account restrictions. **Please do not contact Changan, Deepal or your dealer for help with this integration**; open an issue here instead.

This is also early reverse-engineering work. Expect breaking changes, incomplete model support, and occasional cloud API/session issues. There is no official Home Assistant integration for Deepal at the time of writing; this project exists to fill that gap.
