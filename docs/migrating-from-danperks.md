# Moving from danperks/ha-deepal

This page lists how entities differ between [danperks/ha-deepal](https://github.com/danperks/ha-deepal) and this fork, so you can fix dashboards, automations and scripts after switching. For a short summary of the differences, see [What this adds over danperks/ha-deepal](whats-different.md). The install steps come first, then the renamed entities.


## Switching over

This fork is built on [danperks/ha-deepal](https://github.com/danperks/ha-deepal). I started from it because it already had account login, instead of capturing cookies and tokens as my original integration did, and remote commands, instead of read-only data. I kept the same integration name (`deepal`) so anyone already on this fork keeps their setup and history when they upgrade. The catch is that the two cannot be installed side by side. On Home Assistant 2026.11 and newer the Marketplace refuses to install this repository over the original, with a message like "The deepal directory belongs to danperks/ha-deepal".

There are two ways round it.

> [!CAUTION]
> Take a backup first either way.

- **Start clean (the route the Marketplace itself asks for, recommended).** Delete the Deepal entry under **Settings -> Devices & services**, uninstall danperks/ha-deepal, install this repository, then set the integration up again. You will need to sign in again.
- **Replace the files by hand.** Download the source of the release you want, copy its `custom_components/deepal` folder over the one in your `config` folder (File editor, Samba or SSH) and restart. This keeps the existing entry. It is **not tested** on the 2026.11 Marketplace, which may still list the old repository as the owner.

The Marketplace warns that uninstalling removes the integration's devices and entities. Your recorded history should stay in the database. Once you set the integration up again, any entity that comes back with the same ID picks its history up again, and automations and dashboards that use it work again. Some entity IDs will differ from the original, so expect to fix a few. The table below lists every entity that was renamed. Per-entity settings such as renames, areas and labels are lost.

## How this was compared

The tables come from the entity keys in each repository's code and the English names in its `translations/en.json`: danperks `main` at `3628dd0` (0.5.0, 18 Dec 2026) and this fork at 0.5.1-beta26 (29 Dec 2026). This fork was rebased in August 2026 on [DylanTusler's fork](https://github.com/DylanTusler/ha-deepal), and both projects have changed a lot since, so a difference below can come from either side. The tables list keys and names only. I have not tested switching on a live install.

## What this means for entity IDs

Both integrations use the domain `deepal` and build each entity's unique ID from the vehicle ID plus the entity's key. So:

- **Same key:** if you swap the code in place, Home Assistant keeps the existing entity and its entity ID, even where the name changed. If you delete the integration and set it up again, the entity ID comes from this fork's name instead.
- **Different key:** Home Assistant sees a new entity, with an entity ID made from this fork's name. The danperks entity is left behind as unavailable; remove it from **Settings → Devices & services → Entities**.

Check the actual IDs on your own system before editing automations.

## Why the names differ

- **Australian/UK wording:** Boot, Bonnet, Odometer, Tyre.
- **Keys that match the Deepal API fields**, for example `connectStatus` is `connect_status` and `drvMileage` is `drv_mileage`.
- **Front/Rear before Left/Right** for doors, windows, tyres and seats.
- **Shorter names:** "on" and "open" are dropped where the entity type already says it.

## Binary sensors with a new key

| danperks key | danperks name | fork key | fork name |
|---|---|---|---|
| `charge_cable_connected` | Charge cable connected | `charge_con_status` | Charging cable |
| `charging` | Charging | `charge_status` | Charging |
| `connected` | Vehicle connected | `connect_status` | Vehicle connected |
| `dc_charge_gun_connected` | DC charge gun connected | `dc_charge_gun_connect_status` | DC charge gun |
| `defrost_on` | Defrost on | `defrost_status` | Defrost status |
| `driver_door_locked` | Driver door locked | `driver_lock` | Driver door locked |
| `engine_on` | Engine on | `engine_sts` | Engine on |
| `high_beam_on` | High beam on | `high_beam` | High beam |
| `left_turn_signal_on` | Left turn signal on | `left_turn` | Left turn signal |
| `low_beam_on` | Low beam on | `low_beam` | Low beam |
| `passenger_door_locked` | Passenger door locked | `passenger_lock` | Passenger door locked |
| `position_lamp_on` | Position lamp on | `position_lamp` | Position lamp |
| `right_turn_signal_on` | Right turn signal on | `right_turn` | Right turn signal |
| `tire_left_front_warning` | Left front tire pressure warning | `tire_front_left_warning` | Front left tyre pressure warning |
| `tire_right_front_warning` | Right front tire pressure warning | `tire_front_right_warning` | Front right tyre pressure warning |
| `tire_left_rear_warning` | Left rear tire pressure warning | `tire_rear_left_warning` | Rear left tyre pressure warning |
| `tire_right_rear_warning` | Right rear tire pressure warning | `tire_rear_right_warning` | Rear right tyre pressure warning |
| `trunk_open` | Trunk open | `trunk` | Boot |
| `charge_schedule_enabled` | Charge schedule enabled | none | Use the **Charging schedule** switch |

## Sensors with a new key

| danperks key | danperks name | fork key | fork name |
|---|---|---|---|
| `cabin_climate_mode` | Cabin climate mode | `ac_status` | Cabin climate mode |
| `cabin_humidity` | Cabin humidity | `inside_humidity` | Cabin humidity |
| `epb_status` | Electronic parking brake status | `epb_sts` | Electronic parking brake status |
| `inside_temperature` | Inside temperature | `inside_temp` | Inside temperature |
| `last_updated` | Vehicle data timestamp | `last_updated_at` | Vehicle data timestamp |
| `left_rear_seat_heater_level` | Left rear seat heater level | `rear_left_seat_heater_level` | Rear left seat heater level |
| `right_rear_seat_heater_level` | Right rear seat heater level | `rear_right_seat_heater_level` | Rear right seat heater level |
| `outside_temperature` | Outside temperature | `outside_temp` | Outside temperature |
| `range` | Estimated range | `drv_mileage` | Estimated range |
| `remaining_charge_time` | Remaining charge time | `remain_charge_time` | Remaining charge time |
| `tire_left_front_pressure` | Left front tire pressure | `tire_front_left_pressure` | Front left tyre pressure |
| `tire_right_front_pressure` | Right front tire pressure | `tire_front_right_pressure` | Front right tyre pressure |
| `tire_left_rear_pressure` | Left rear tire pressure | `tire_rear_left_pressure` | Rear left tyre pressure |
| `tire_right_rear_pressure` | Right rear tire pressure | `tire_rear_right_pressure` | Rear right tyre pressure |
| `vehicle_image_url` | Vehicle image URL | `img_url` | Vehicle image URL |
| `charge_limit` | Charge limit | `charge_limit` | On the S07 with remote commands on, use the **Charge limit** number. The sensor is only there on the E07, and on the S07 while remote commands are off |
| `charge_schedule_start_time` | Charge schedule start time | none | Use the **Charging schedule start** time entity |
| `charge_schedule_end_time` | Charge schedule end time | none | Use the **Charging schedule end** time entity |

## Same key, different name

These keep their entity ID if you swap the code in place.

| platform | key | danperks name | fork name |
|---|---|---|---|
| binary sensor | `any_door_open` | Any door open | Any door |
| binary sensor | `front_left_door_open` | Front left door open | Front left door |
| binary sensor | `front_right_door_open` | Front right door open | Front right door |
| binary sensor | `rear_left_door_open` | Rear left door open | Rear left door |
| binary sensor | `rear_right_door_open` | Rear right door open | Rear right door |
| binary sensor | `front_left_window_open` | Front left window open | Front left window |
| binary sensor | `front_right_window_open` | Front right window open | Front right window |
| binary sensor | `rear_left_window_open` | Rear left window open | Rear left window |
| binary sensor | `rear_right_window_open` | Rear right window open | Rear right window |
| sensor | `soc` | Battery | State of charge |
| sensor | `total_mileage` | Total mileage | Odometer |
| sensor | `charge_status` | Charge status | Charging status |
| sensor | `ac_charge_current` | AC input current | AC charging current (all phases) |
| sensor | `charge_current` | Reported charge current | Charging current |
| sensor | `inside_air_quality_level` | Cabin air quality level | Cabin air quality index |
| switch | `charge_schedule_control` | Charge schedule | Charging schedule |
| time | `charge_schedule_start_time` | Charge schedule start | Charging schedule start |
| time | `charge_schedule_end_time` | Charge schedule end | Charging schedule end |

## Same key and name

Unchanged: the Refresh vehicle data, Flash lights and Honk horn buttons, Cabin climate, the Doors lock, Location, Charge limit, the four seat heating and ventilation numbers, Steering wheel heating, the four seat heater and ventilation "on" binary sensors, and the sensors Battery current, Driver and Front passenger seat heater level, Fuel level, Fuel range, Fuel volume, Gear signal, Cabin PM2.5, Power status, Raw condition data, Refresh failure count, Speed, Steering wheel heater and Vehicle status.

## Windows and boot controls

danperks has `cover` entities named Windows and Boot. This fork replaced them in 0.4.0 with buttons: Lower windows, Raise windows, Open boot and Close boot. A cover's up arrow means "open", which for windows is the wrong way round. Automations that call cover services on these need updating.

## Entities only in danperks

- **Front defrost switch** (`defrost_control`), added in 0.5.0 for cars whose feature list includes defrost. This fork removed its own in 0.5.1-beta19, because Changan's cloud refused the command on an S07.

## Entities only in this fork

- **Binary sensors:** Any window, Bonnet, Front fog lamps, Rear fog lamp, Low tyre pressure, Awake (S07), Key fob battery, Air recirculation and Charge flap (S05), and eleven dashboard warning lights (12 V battery, tyre pressure, brake fluid, brake, power limit, power system, low traction battery, coolant temperature, airbag, ABS, power steering).
- **Sensors:** Charging power, Battery power, Charging type, Lowest tyre pressure, Remaining charge time (H:MM), Charge finish time, Trip distance, Distance yesterday, Parked address, Fuel tank capacity, Sunroof position (S05), OTA status, Insulation resistance, Cabin fan level, and MQTT data (or SDA data on an E07).
- **Switches:** Charging schedule until full (S05 plug-in hybrid) and Longer live connection (S07).
- **Other:** the Firmware entity, the Vehicle image entity, and a diagnostic test button (E07).

See [entities](entities.md) for which cars get each one.

## Behaviour that differs

Beyond names, a few things work differently after switching:

- **Front left and front right may swap.** On a right-hand-drive S07, this fork puts the front door and window sensors on the correct side. danperks reads them in the car's own order, which starts with the driver's side. Check any automation that uses one side.
- **Controls need remote commands.** The lock, climate control, numbers, control switches, times and control buttons only appear once remote commands are on with the control PIN.
- **Vehicle status** reads In use or Parked, not 1 or 2.
- **Location is opt-in for new setups.** Turn on **Vehicle location** in Configure to get the tracker.
- **Live MQTT is on by default on the S07.** Untick **Keep a live MQTT connection** in Configure to turn it off. On the S05 it is off until you tick it.
- **Reconfigure** in the integration's menu logs in again without losing entities or settings.

The [changelog](../CHANGELOG.md) has the full list.
