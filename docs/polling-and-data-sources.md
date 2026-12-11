# Polling, calls and data sources

How often the integration talks to Changan's cloud, what each call does, and which values come from the REST poll or from live MQTT. Written for 0.4.7-beta10, from the code and an Australian S07 (December 2026).

## The settings you can change

All three are under **Settings → Devices & services → Changan Deepal Cloud → Configure**. Only the ones that apply to your car are shown.

| Setting | Default | What it controls | Shown for |
| --- | --- | --- | --- |
| **Status poll interval** | 60 s | How often Home Assistant reads the car's status from the cloud. This reads what the cloud already has; it doesn't wake the car. | Every model |
| **Vehicle refresh interval** | 300 s | How often Home Assistant sends a signed "send me fresh data" request to the car (`condition-inquiry`), so the cloud copy doesn't go stale while the car is awake. Only runs with **Enable remote commands** on. | Cars with remote commands. Only the S07 uses it: the S05 gets fresh data over MQTT instead, so the field has no effect there. |
| **Keep a live MQTT connection** | Off | Keeps a connection open so the car pushes changes between polls. Not an interval: the car decides when to push (about every 30 s while awake, nothing while asleep). | S05 and S07 |

**Reconfigure**, in the integration's three-dot menu, is only for logging in again. The intervals stay under **Configure**.

The **Refresh vehicle data** button asks for fresh data on demand, whatever the intervals. On the S05 it wakes a car whose last report is stale, at most once every 5 minutes. The periodic poll never wakes the car.

## What one status poll does

Each poll is a fixed set of calls, and the set depends on the model. Changing which data you want (for example turning Vehicle location off) doesn't add or remove calls: every call returns a whole block of data, and the integration picks from it.

| Call | S07 (`TLV`) | S05 (`MQTT`) | E07 (`SDA-MQTT`) |
| --- | --- | --- | --- |
| Vehicle list (`car/vehicles`) | Every poll | Every poll | Every poll |
| Car status (REST `vehicle/condition`) | Every poll | Only with remote commands on (for the charge schedule), or as a fallback when MQTT fails | No |
| Car status over MQTT (one-shot connection) | No | Every poll | No |
| Car status over SDA | No | No | Every poll |
| OTA update status (`ota/status`) | **Every poll** | No | No |
| Firmware version (`ota/current-version`) | **Every poll** | No | No |
| MQTT setup: broker config (`getConnConf`) | Only for live MQTT | Reused for 11 minutes | No |
| MQTT setup: login token | Only for live MQTT | Reused for 60 seconds | No |

**S07 with the defaults: 4 calls a minute**, about 240 an hour. Half of those are the two OTA calls.

## The vehicle refresh (S07 with remote commands)

Every 5 minutes by default. One refresh is:

1. Get a signing serial (1 call).
2. Send the signed `condition-inquiry` request (1 call).
3. Every 2 seconds, check the request's result and re-read the car status (2 calls each time), until the car's status timestamp changes or 30 seconds pass.
4. If the cloud says success but the data hasn't changed after 8 seconds: one more inquiry and status read (3 calls).

So one refresh costs **about 4 to 33 calls**. When the car answers quickly it's at the low end; when it's asleep and the 30 seconds run out, it's at the high end. At the default 5 minutes, that's between about 50 and 400 calls an hour, which can be more than the status poll itself.

The same follow-up (steps 3 and 4) runs after every command you send, such as locking or starting the climate.

## Live MQTT (S05 and S07)

With **Keep a live MQTT connection** on, the integration keeps one connection open for 4 minutes at a time, then reconnects. Each reconnect fetches a login token (they're reused for only 60 seconds, so each 4-minute session needs a new one) and, every 11 minutes, the broker config. That's **about 20 calls an hour**, whether or not the car is awake. The pushes themselves don't cost any calls.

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
| Charging status (charging, complete) | Yes | No | Live uses different numbers |
| Plugged in / gun connected | Yes | No | Live uses different numbers |
| Charge schedule | Yes | No | |
| Charging power | No | Yes | Voltage × current; live only |
| Doors, front locks, windows | Yes | Yes | |
| Boot, rear door locks | Yes | No | Live sends 3, "no reading" |
| Bonnet, front boot | No | Yes | |
| Lights, fog lamps | Yes | Yes | 3 means "no reading" on both |
| Tyre pressures | Yes | Yes | |
| Tyre warnings | Yes | Yes | |
| Cabin temperature, humidity | Yes | Yes | |
| Climate set temperature | Yes | Yes | |
| Climate on/off, defrost | Yes | No | Live uses different numbers |
| Seat heating and ventilation | Yes | No | Live sends 6 while REST says off |
| Steering wheel heating | Yes | No | Live sends 1 while REST says off |
| Outside temperature | No | Yes (beta) | Scale not confirmed |
| Speed | No | Yes (beta) | Unknown 5 minutes after pushes stop |
| Position (tracker) | Yes | Yes | Needs Vehicle location on |
| Location sharing on/off | Yes | No | |
| Power status | Yes | Yes | |
| OTA updates, firmware version | Separate calls | No | |

Live-only values (Speed, Charging power) go unknown at the first poll after 5 minutes without a push, and come back with the next push. Bonnet, front boot and position keep their last value, since they can't change while the car is asleep.

## Suggested changes

| Change | Calls saved (S07, per hour) | Risk |
| --- | --- | --- |
| **Check OTA status and firmware version every 6 hours** (and at startup), instead of every poll | About 118 | Very low. An update can take up to 6 hours to show, but they arrive weeks apart and take a while to install. |
| **Read the vehicle list every hour** (and at startup and after a login), instead of every poll | About 59 | Low. It holds the car's name, model, protocol and drive side, which don't change. |
| **Skip the vehicle refresh while live pushes are arriving** (a push in the last 2 minutes) | Up to most of the 50 to 400 | Low. While the car pushes, its data is already fresh; the refresh only matters when it isn't. |
| Keep the status poll at 60 s | | REST still carries values live MQTT doesn't (charging status, plug state, seats, climate), and it's one call. |
| Reuse the MQTT login token for longer | About 10 | Unknown: nobody knows how long the token lasts, so this needs a test first. |

Together, the first three would take an S07 with live MQTT from roughly 300 to 650 calls an hour down to about 80 to 100. Nothing so far suggests the current rate is a problem: the only limits we've hit were on login codes, never on polling. But fewer calls is kinder to the account and the cloud, and less likely to trip a limit later.
