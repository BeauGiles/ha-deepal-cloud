# Polling, calls and data sources

How often the integration talks to Changan's cloud, what each call does, and which values come from the REST poll or from live MQTT. Written for 0.4.7-beta11 and updated for 0.5.1-beta1, from the code and an Australian S07 (December 2026).

## The settings you can change

These are under **Settings → Devices & services → Changan Deepal Cloud → Configure**. Only the ones that apply to your car are shown.

| Setting | Default | What it controls | Shown for |
| --- | --- | --- | --- |
| **Status poll interval** | 60 s | How often Home Assistant reads the car's status from the cloud. This reads what the cloud already has; it doesn't wake the car. | Every model |
| **Vehicle refresh interval** | 300 s | How often Home Assistant sends a signed "send me fresh data" request to the car (`condition-inquiry`), so the cloud copy doesn't go stale while the car is awake. Only runs with **Enable remote commands** on, and is skipped while live pushes are arriving. | S07 with remote commands. The S05 gets fresh data over MQTT, so it doesn't have this setting. |
| **Parked refresh interval** | 30 min | How long to wait between vehicle refreshes while the car is parked, off and unplugged, with live MQTT on. 0 turns them off. Added in 0.5.1-beta15. | S07 with remote commands |
| **Keep a live MQTT connection** | On for the S07, off for the S05 | Keeps a connection open so the car pushes changes between polls. Not an interval: the car decides when to push (about every 30 s while awake; asleep, an S07 only shows a keep-alive about every 4 minutes, which is ignored; those line up with each reconnect, so they are probably the answer to logging in). | S05 and S07 |

**Longer live connection** is a switch on the S07's device page, not under Configure (see [Live MQTT](#live-mqtt-s05-and-s07)).

**Reconfigure**, in the integration's three-dot menu, is only for logging in again. The intervals stay under **Configure**.

The **Refresh vehicle data** button asks for fresh data on demand, whatever the intervals. On the S05 it wakes a car whose last report is stale, at most once every 5 minutes. The periodic poll never wakes the car.

## What one status poll does

Each poll is a fixed set of calls, and the set depends on the model. Changing which data you want (for example turning Vehicle location off) doesn't add or remove calls: every call returns a whole block of data, and the integration picks from it.

| Call | S07 (`TLV`) | S05 (`MQTT`) | E07 (`SDA-MQTT`) |
| --- | --- | --- | --- |
| Vehicle list (`car/vehicles`) | Hourly | Hourly | Hourly |
| Car status (REST `vehicle/condition`) | Every poll | Every 5 minutes while the car is on (for the airbag, ABS and power steering lights), hourly with remote commands on (for the charge schedule), at every poll for 3 minutes after a command, or as a fallback when MQTT fails | No |
| Car status over MQTT (one-shot connection) | No | Every poll | No |
| Car status over SDA | No | No | Every poll |
| OTA update status (`ota/status`) | Every 6 hours | No | No |
| Firmware version (`ota/current-version`) | Every 6 hours | No | No |
| MQTT setup: broker config (`getConnConf`) | Only for live MQTT | Reused for 11 minutes | No |
| MQTT setup: login token | Only for live MQTT | Reused for 5 minutes | No |

The slower reads also happen at startup, so after a restart or a new login everything is read once straight away. The first poll reads the cloud's copy, and an S07 with remote commands is asked for fresh data just after setup, so Home Assistant's startup doesn't wait for the car. A failed OTA read is retried at the next poll, keeping the last values on screen meanwhile. If only part of the firmware details fail, they are read again after 10 minutes.

While an S07 sleeps (parked, off, unplugged, no push for 2 minutes) and its live connection works, it is polled every 5 minutes instead. The first push, or a failed live connection, brings the normal interval back and polls at once. In one overnight log about 60% of the one-minute polls brought nothing new.

**S07 with the defaults: 1 call a minute** while awake (1 every 5 minutes asleep) for the car status, plus about 2 an hour for the vehicle list and OTA. Before beta11 it was 4 a minute (about 240 an hour), half of them the OTA checks.

## The vehicle refresh (S07 with remote commands)

Every 5 minutes by default, and only while live pushes aren't arriving: if a push came in the last 2 minutes, the car is awake and its data is fresh, so the refresh waits for the next poll. One refresh is:

1. Get a signing serial (1 call).
2. Send the signed `condition-inquiry` request (1 call).
3. Every 2 seconds, check the request's result and re-read the car status (2 calls each time), until the car's status timestamp changes or 30 seconds pass.
4. If the cloud says success but the data hasn't changed after 8 seconds: one more inquiry and status read (3 calls).

With live MQTT on, the interval stretches to the **Parked refresh interval** (30 minutes by default, 0 for never, and never shorter than the vehicle refresh interval) while the car reports Parked, power off and no plug. Each refresh wakes the car, which then pushes for about four minutes, so at 5 minutes it was awake most of the time while parked. Switching the car on or plugging it in starts pushes without a refresh, and the shorter interval applies again at the next poll.

So one refresh costs **about 4 to 33 calls**. When the car answers quickly it's at the low end; when it's asleep and the 30 seconds run out, it's at the high end. At the default 5 minutes, that's between about 50 and 400 calls an hour while live pushes aren't arriving, and a sixth of that while parked with live MQTT on.

The same follow-up (steps 3 and 4) runs after every command you send, such as locking or starting the climate.

## Live MQTT (S05 and S07)

With **Keep a live MQTT connection** on, the integration keeps one connection open for 4 minutes at a time, then reconnects. Each reconnect may fetch a login token (cached for 5 minutes since 0.5.1-beta1, up from 60 seconds, so a 4-minute session can often reuse the last one) and, every 11 minutes, the broker config. That was **about 20 calls an hour** with the 60-second cache, and should be fewer now, whether or not the car is awake. The pushes themselves don't cost any calls. An overnight log on beta13 showed about 12 calls an hour.

**Longer live connection** (S07 only, off by default, a trial since 0.5.1-beta15) keeps each connection open for 30 minutes, for about 4 calls an hour. On a parked AU S07 it held for a whole night, 20 connections of 30 minutes with no failures. It hasn't been tried on a drive yet. The switch takes effect within a few seconds. Its attributes, and `live_mqtt` in the diagnostics download, show the last and longest connection, completed connections, failures and the last error. With it on, a connection that stops answering pings is replaced after about 100 seconds. The S05 always uses 4 minutes, because its poll takes over the connection every minute.

## What's live and what's polled (S07)

With live MQTT on, each push is laid over the latest poll. For every value, the newer of the two wins.

| Value | REST poll | Live push | Notes |
| --- | --- | --- | --- |
| State of charge | Yes | Yes | Live is usually ahead (67% vs 66% in one check) |
| Range | Yes | Yes | |
| Odometer | Yes, whole km | Yes, with decimals | The decimals are kept |
| Charge limit | Yes | Yes | |
| Remaining charge time | Yes | Yes | |
| AC charging current | Yes | Yes | |
| Battery current | Yes | Yes | |
| Charging status (charging, complete) | Yes | Partly | Live uses different numbers, but both live plugs reading empty set Not Charging over a stale poll (beta12) |
| Plugged in / gun connected | Yes | Yes | Live 0 = empty, 1 = connected. Both empty clears a stale poll until the poll's charge data changes |
| Charge schedule | Yes | No | |
| Charging power | No | Yes | Voltage × current; live only |
| Battery power | No | Yes | Voltage × current, + out of the battery, - into it; live only, 0 once parked and off |
| Doors, front locks, windows | Yes | Yes | |
| Boot | Yes | Yes | Live is `energytrunk`, the powered rear boot. `trunk` always sends 3, "no reading" |
| Rear door locks | Yes | No | Live sends 3, "no reading" |
| Bonnet | No | Yes | |
| Lights, fog lamps | Yes | Yes | 3 means "no reading" on both |
| Tyre pressures | Yes, whole kPa | Yes, with decimals | The decimals are kept |
| Tyre warnings | Yes | Yes | |
| Cabin temperature, humidity | Yes | Yes | |
| Climate set temperature | Yes | Yes | |
| Climate on/off, defrost | Yes | Partly | Live `airStatus` and `frontDefrostStatus` read 1 in every report, so they aren't used. While pushes are fresh, a live `frontReqWindLevel` above 0 shows the climate on |
| Front seat heating and ventilation | Yes | Yes | Live 6 is off, 1 to 3 the level. A poll that repeats its old reading doesn't replace a live one |
| Steering wheel heating | Yes | Yes | Live 1 is off and 2 is on |
| Outside temperature | No | No | Live `environmentalTemp` reads 155 whatever the weather, so it isn't used |
| Speed | No | Yes (beta) | Unknown 5 minutes after pushes stop |
| Position (tracker) | Yes | Yes | Needs Vehicle location on |
| Location sharing on/off | Yes | No | |
| Power status | Yes | Yes | |
| Vehicle status (In use, Parked) | Yes, at a vehicle refresh | Yes (beta) | Live `carStatus`. In use means being driven: it comes with the first movement, not at power on. Use Power status for "switched on" |
| Cabin fan level | No | Yes (beta) | Diagnostic; looks like the fan speed |
| OTA updates, firmware version | Separate calls | No | |

Live-only values (Speed, Charging power, Battery power, Cabin fan level) go unknown at the first poll after 5 minutes without a push, and come back with the next push. Bonnet and position keep their last value, since they can't change while the car is asleep.

## Call budget

Changes made in beta11:

| Change | Calls saved (S07, per hour) |
| --- | --- |
| OTA status and firmware version every 6 hours (and at startup), instead of every poll | About 118 |
| Vehicle list hourly (and at startup), instead of every poll | About 59 |
| Vehicle refresh skipped while live pushes are arriving | Up to most of the 50 to 400 |

The status poll stays at 60 s: REST carries values live MQTT doesn't (charging status, plug state, seats, climate), and it's one call.

Altogether an S07 with live MQTT went from roughly 300 to 650 calls an hour to about 80 to 100 while awake and pushing. Nothing suggested the old rate was a problem (the only limits we've hit were on login codes), but fewer calls is kinder to the account and less likely to trip a limit later.

0.5.1-beta1 caches the MQTT login token for 5 minutes instead of 60 seconds, as an experiment. Nobody knows how long a token really lasts, so if live MQTT starts failing to reconnect, this is the first thing to suspect.
