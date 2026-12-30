# Changan Deepal Cloud for Home Assistant

<p align="center">
  <img src="https://raw.githubusercontent.com/BeauGiles/ha-deepal-cloud/main/icon.png" alt="Deepal logo" width="160">
</p>

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)

Custom Home Assistant integration for the Changan Deepal cloud API.

It supports the **Deepal S07** (telemetry and remote controls), the **Deepal S05** (MQTT telemetry, with opt-in remote controls) and the **Deepal E07** (telemetry only). See [Supported Vehicles](#supported-vehicles) for what has actually been tested on each.

> [!IMPORTANT]
> **Upgrading from 0.5.0?** Live MQTT is now on by default on the S07, S07 controls need remote commands enabled, and a few entities were removed or changed. See the [0.5.1 upgrade notes](CHANGELOG.md#051---2026-12-31) before updating. Coming from 0.4.6 or earlier, read the [0.5.0 upgrade notes](CHANGELOG.md#050---2026-12-15) too.

## About

This is version 2 of my original Deepal integration, rebuilt on [danperks/ha-deepal](https://github.com/danperks/ha-deepal) (by way of [DylanTusler's fork](https://github.com/DylanTusler/ha-deepal)), which is why GitHub shows it as a fork. The history and everyone whose work is included are in [NOTICE.md](NOTICE.md).

> [!WARNING]
> **Unofficial and unsupported.** Not endorsed by or affiliated with Changan or Deepal. It works by talking to the same cloud the official app uses, which can change or be blocked at any time. It cannot be used to drive the car. See the [Disclaimer](#disclaimer).

## Supported Vehicles

| Vehicle | Protocol | Telemetry | Remote controls | Tested |
| --- | --- | --- | --- | --- |
| **Deepal S07** | `TLV` | REST cloud API, plus live MQTT updates (on by default) | Lock, windows, boot, climate, charging, lights, horn, seat and steering-wheel heating | UK and AU S07 |
| **Deepal S05** | `MQTT` | MQTT, plus opt-in live updates | Lock, windows, boot, climate, seat and steering-wheel heating, and charging schedule; off until you enable commands with the control PIN | Telemetry by upstream authors (Portugal, Israel). The MQTT commands, wake and changes in this fork have **not** been tested on an S05 |
| **Deepal E07** | `SDA-MQTT` | SDA REST endpoint | **None** | Telemetry confirmed on an AU E07 |
| **Other models** (SL03, L07 and others) | Whatever the car reports | Depends on the protocol | Depends on the protocol | **Untested.** Reports welcome |

**Protocol** is the `protocolType` the car reports to Deepal's cloud, which decides how the integration talks to it. **Download diagnostics** shows it under `detection`.

The integration chooses its behaviour from the `protocolType` the cloud reports for your car, not from its model name. A model that reports `TLV` should behave like the S07, `MQTT` like the S05 and `SDA-MQTT` like the E07, but none has been tried. If you have one, a **Download diagnostics** file (with **Enable redacted API logging** on) shows what it reports.

## Supported Regions

Login has been confirmed in **Australia, Israel, Portugal and the United Kingdom**. Belgium and Spain are reported working by other Deepal integrations on the same European cluster. Many more countries across six regional clusters are listed but unverified: see [Supported regions](docs/regions.md).

If login fails for a region, the account may be homed on a different cluster: please open an issue with the country and the diagnostics file.

## Requirements and languages

- **Home Assistant 2026.3.0 or newer.** That is the first version that reads the integration's own brand icons, and the newest releases are what this integration is developed against; older versions are not tested.
- The setup, options and repair screens are available in English, Spanish, Portuguese, Italian and Dutch (first drafts, not reviewed by native speakers; corrections welcome). Entity names stay in English so entity IDs and the dashboard examples are the same for everyone.

## Installation

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=BeauGiles&repository=ha-deepal-cloud&category=integration)

Or in HACS, open the three-dot menu, choose **Custom repositories**, add `https://github.com/BeauGiles/ha-deepal-cloud` as an **Integration**, install **Changan Deepal Cloud** and restart Home Assistant. For a manual install, copy `custom_components/deepal` into your `custom_components` folder and restart.

**Coming from danperks/ha-deepal?** The two can't be installed side by side. See [Migrating from danperks/ha-deepal](docs/migrating-from-danperks.md) before you switch.

## Setup

[![Open your Home Assistant instance and start setting up Changan Deepal Cloud.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=deepal)

Or go to **Settings -> Devices & services -> Add integration** and search for **Changan Deepal Cloud**. Log in with an email code, SMS code or password (experimental), using the same account as the official Deepal app. Remote commands are optional and need the app's control PIN. If the account has more than one car, choose which to add, then run it again for the next one.

> [!TIP]
> **Use a separate Deepal account for Home Assistant**, with the car shared to it from your main account. Changan allows one session per account, so sharing one account between the app and Home Assistant keeps logging one of them out. [Here's how to set it up](docs/troubleshooting.md#a-separate-account-for-home-assistant).

**Configure** holds the poll intervals and options, and shows only what applies to your car. **Reconfigure** (three-dot menu) logs in again without losing entities or settings. How often each value is read is in [Polling, calls and data sources](docs/polling-and-data-sources.md).

## Features

- Email-code, phone/SMS-code and (experimental) password login through Home Assistant, with native reauthentication/repair when the cloud session is invalidated, and **Reconfigure** to log in again without losing entities or settings. Email password login is confirmed on an Australian account; mobile password login is untested.
- Telemetry sensors and binary sensors with friendly names, including **Any door** and **Any window** (on if any door or window is open). Entities are only created for data your car actually reports, and added later if it first appears later.
- Controls appear once remote commands are enabled with your control PIN. They follow the car's own feature list (the one the official app uses), so you only get the buttons your car offers.
- **Download diagnostics** on the device page: protocol detection, mapped and raw signals, and which signals no entity reads yet. With *Enable redacted API logging* on, it also holds the last 2000 cloud and MQTT exchanges (about 4 hours of charging or driving). VIN, plate, location and tokens are redacted.
- Manual *Refresh vehicle data* button. On MQTT vehicles it wakes a car whose last report is stale, at most once per 5 minutes; the periodic poll never wakes the car.

Commands run one at a time in order (up to eight at once). Open/closed buttons have no confirmation prompt at integration level; if you want one, set a confirmation on the dashboard card's tap action.

✅ supported · 🧪 experimental (inferred from one car's report) · ◐ only on cars that report it · ➖ not available

### Read

| Feature | S07 | S05 | E07 |
| --- | :---: | :---: | :---: |
| State of charge, range | ✅ | ✅ | ✅ |
| Charging status, current, remaining charge time | ✅ | ✅ | 🧪 |
| Charging cable / gun connected | ✅ | ✅ | 🧪 |
| Charge limit (read) | ✅ | ➖ | 🧪 |
| Charging schedule (read) | ✅⁸ | 🧪¹ ² | ➖ |
| Doors, windows, boot, Any door/Any window | ✅ | ✅ | ✅ |
| Door lock status | ✅ | ✅ | ◐ |
| Cabin climate status | ✅ | ✅ | ✅ |
| Inside temperature, cabin humidity | ✅ | ◐ | ◐ |
| Cabin fan level | ✅³ | 🧪 | ➖ |
| Air recirculation, sunroof position, charge flap | ➖ | 🧪 | ➖ |
| Cabin air quality / PM2.5 | ◐ | ◐ | ➖ |
| Outside temperature | ➖ | ◐ | ➖ |
| Tyre pressure | ✅ | ✅ | ➖ |
| Tyre pressure warning flag | 🧪³ | ✅ | ➖ |
| Lights (beams, position, turn signals) | ✅ | ✅ | ✅ |
| Fog lamps | 🧪³ | ◐ | ➖ |
| Bonnet | 🧪³ | ◐ | ◐ |
| Speed | ✅³ | ➖ | ◐ |
| Charging power (kW) | ✅³ | ➖ | ➖ |
| Battery power (kW, driving and regen) | ✅³ | ➖ | ➖ |
| Dashboard warning lights | 🧪³ ⁵ | 🧪 | ➖ |
| Location (device tracker) | 🧪⁶ | 🧪⁶ | ➖ |
| Parked address | ✅⁹ | 🧪⁹ | ➖ |
| Live updates between polls | ✅³ | 🧪³ | ➖ |
| Seat heating / ventilation status | ✅ | ✅ | ◐ |
| Steering wheel heater status | ✅ | ◐ | ◐ |
| Odometer | ✅ | ✅ | ✅ |
| Fuel level, volume, range, tank capacity (PHEV and range extender) | 🧪⁷ | ◐ | 🧪⁷ |
| Vehicle image, VIN, OTA status | ✅ | ◐ | ◐ |
| Firmware update entity (read-only) | ✅ | ➖ | ➖ |

¹ Opt-in, and untested on a real S05.
² A schedule set in the Deepal app or on an S05 PHEV can only be changed there. See [Known limitations](docs/troubleshooting.md#known-limitations).
³ With **Keep a live MQTT connection** on. On the S07 these come from the live pushes; REST doesn't have them. On by default for the S07.
⁵ Only if the car sends the same signals as the S05. Not seen on an S07 yet.
⁶ With **Vehicle location** on in **Configure** (off for new setups). See [Location](docs/location.md).
⁷ Asked for over REST from every car and only created once real fuel readings arrive, so a BEV never shows them. Not yet seen on a PHEV or range extender other than the S05 PHEV.
⁸ With remote commands enabled, as part of the schedule controls.
⁹ With **Look up parked address** also on (off by default). It sends the parked position to OpenStreetMap. See [Parked address](docs/location.md#parked-address).

### Control

These need **Enable remote commands** and your control PIN, set during setup or under **Configure**. Until then no controls are created, and Cabin climate is read-only.

| Feature | S07 | S05 | E07 |
| --- | :---: | :---: | :---: |
| Lock / unlock | ✅ | 🧪¹ | ➖ |
| Windows, boot (open/close) | ✅ | 🧪¹ | ➖ |
| Flash lights, honk horn | ✅ | ➖ | ➖ |
| Cabin climate start/stop, target temperature | ✅ | 🧪¹ | ➖ |
| Charge limit | ✅ | ➖ | ➖ |
| Charging schedule | ✅ | 🧪¹ ² | ➖ |
| Seat heating/ventilation level, steering wheel heater | ✅ | 🧪¹ | ➖ |
| Manual refresh (wakes a stale car) | ✅ | ✅ | ➖³ |

¹ Opt-in, and untested on a real S05.
² A schedule set in the Deepal app or on an S05 PHEV can only be changed there. See [Known limitations](docs/troubleshooting.md#known-limitations).
³ The E07 uses a REST endpoint, which doesn't need a wake request.

> [!CAUTION]
> Commands act on a real car. You are responsible for how you use them and for any automations you build on them.

Entities by platform, and the services, are listed in [Entities and services](docs/entities.md).

## Help and more documentation

- [Troubleshooting and known limitations](docs/troubleshooting.md): login problems, error codes, what to attach to a bug report, and what is still untested per model.
- [Entities and services](docs/entities.md): every entity by platform, and the services.
- [Location](docs/location.md): the experimental device tracker, the optional parked address and what it sends, and turning on location sharing in the car.
- [Polling, calls and data sources](docs/polling-and-data-sources.md): every call per model, and which values come from the poll or from live MQTT.
- [Diagnostics](docs/diagnostics.md): what Download diagnostics contains.
- [Supported regions](docs/regions.md): every country and its cluster.
- [Example automations](docs/example-automations.md) and [charging on your Lock Screen](docs/live-activities.md).
- [Engineering menu code](docs/engineering-code.md): unofficial, at your own risk.
- [Testing](TESTING.md): what has been checked on a real car, and what you can help check. [TODO](TODO.md): open work.
- For developers: [Development](docs/development.md) (code layout and tests), [S07 REST API](docs/s07-api.md), [MQTT](docs/mqtt-app-findings.md) and [the E07 (SDA) interface](docs/sda-app-findings.md).

## Credits

- [danperks/ha-deepal](https://github.com/danperks/ha-deepal) for the base integration, and for the seat and steering-wheel control requests and the Spain, Italy and Netherlands regions.
- [kobizz/ha-deepal](https://github.com/kobizz/ha-deepal) for the S05 MQTT command protocol.
- [Sunek0/ha-deepal-alternative](https://github.com/Sunek0/ha-deepal-alternative) (MIT) for the E07 SDA request shape and signal mapping, S05 payload key names, and the ideas behind diagnostics, the wake, the image fallback and the `H:MM` sensor. See [NOTICE.md](NOTICE.md).
- [DylanTusler/ha-deepal](https://github.com/DylanTusler/ha-deepal) for Australia region support.
- [vladpopovv/deepal-s07-code-generator](https://github.com/vladpopovv/deepal-s07-code-generator) and [safeboxever/deepal_engineer_code](https://github.com/safeboxever/deepal_engineer_code) for the community-researched engineering menu code method. `deepal.get_engineering_code` is a fresh Python implementation of that method, with no code copied from either repo.
- @timalpipo for testing on a live AU E07.

The MIT licence in [LICENSE](LICENSE) covers my own work. danperks/ha-deepal, kobizz/ha-deepal and DylanTusler/ha-deepal don't publish a licence, so the parts that come from them stay their authors'. [NOTICE.md](NOTICE.md) has the details.

## Disclaimer

This is an independent project, not affiliated with, authorized by or endorsed by Changan Automobile Co., Ltd. or Deepal. Trademarks belong to their owners.

- **Unofficial access.** It was built by reverse engineering how the Deepal app talks to Changan's servers, not from a published API, so it can stop working at any time without warning.
- **Terms of service.** Using it may breach the Deepal terms of service in some regions and could get your account limited or blocked. A secondary account shared from your main one lowers that risk.
- **It controls a real car.** Lock, unlock, climate and charging commands act on your actual vehicle. You are responsible for how you use them and for automations you build on them. Don't rely on it for anything safety critical.
- **Your credentials.** Sign-in tokens are stored in your Home Assistant configuration, so protect your backups and access.
- **No warranty.** Provided as is, under the licence. The authors are not responsible for any consequences of using it, including vehicle faults, warranty or account issues. **Please don't contact Changan, Deepal or your dealer about it**; open an issue here instead.
