# Deepal vehicle card

A Lovelace card that recreates the official Deepal app **home** screen: large range, last-updated time, charging status, vehicle image, four circular controls, and Temperature / Battery tiles.

It ships inside this integration. After you install or upgrade, restart Home Assistant so the card script is registered. No separate HACS frontend repository is required.

## Add the card

In a dashboard, **Add card → Manual**, or edit the YAML:

```yaml
type: custom:deepal-vehicle-card
entity: sensor.my_car_estimated_range
```

`entity` can be **any** entity that belongs to your Deepal device (Estimated range, State of charge, Doors lock, and so on). The card looks up that entity’s device in the registry and fills in the siblings it needs.

### Optional entity overrides

If auto-resolve misses something (renamed entities, unusual setups), pass an `entities` map. Keys are slot names or the integration’s unique-id suffixes:

```yaml
type: custom:deepal-vehicle-card
entity: sensor.my_car_estimated_range
entities:
  range: sensor.my_car_estimated_range
  soc: sensor.my_car_state_of_charge
  charge_status: sensor.my_car_charging_status
  charging: binary_sensor.my_car_charging
  last_updated_at: sensor.my_car_vehicle_data_timestamp
  image: image.my_car_vehicle_image
  connected: binary_sensor.my_car_vehicle_connected
  lock: lock.my_car_doors
  windows_lower: button.my_car_lower_windows
  windows_raise: button.my_car_raise_windows
  boot_open: button.my_car_open_boot
  boot_close: button.my_car_close_boot
  flash_lights: button.my_car_flash_lights
  honk_horn: button.my_car_honk_horn
  inside_temp: sensor.my_car_inside_temperature
  climate: climate.my_car_cabin_climate
  remain_charge_time_hhmm: sensor.my_car_remaining_charge_time_h_mm
  any_window_open: binary_sensor.my_car_any_window
  trunk: binary_sensor.my_car_boot
```

You only need to override the slots that are wrong; the rest still resolve from the device.

## What each control does

| Control | Behaviour |
| --- | --- |
| Lock | Toggles `lock.*_doors` (lock / unlock) |
| Windows | Lowers if all closed, raises if any window is open |
| Boot | Opens if closed, closes if open |
| Find car | Tap = flash lights; hold ≈ 0.5 s = horn |
| Temperature tile | Opens more-info on Cabin climate (or Inside temperature) |
| Battery tile | Opens more-info on State of charge |

Share and Manual from the phone app are not included (no Home Assistant equivalent).

## Layout

1. **Range** — Estimated range, optional Bluetooth icon from Vehicle connected  
2. **Updated on …** — Vehicle data timestamp  
3. **Status** — Charging status text when available  
4. **Hero** — Vehicle image entity  
5. **Vehicle control** — connectivity pill + four circular buttons  
6. **Tiles** — Temperature (cabin °C + climate power affordance) and Battery (teal SOC ring, remaining time while charging)

Colours follow the app’s light home screen (grey page background, white cards, teal battery ring). The card does **not** ship proprietary assets from the official app; it uses your integration’s vehicle image and Material Design icons.

## Troubleshooting

- **Card type doesn’t appear:** restart Home Assistant after installing or upgrading this integration, then hard-refresh the browser (or the Companion app).
- **Empty image / disabled buttons:** open the Deepal device page and confirm the Vehicle image and the control entities exist. Remote commands need commands enabled (and the control PIN where the app requires it).
- **Wrong car on multi-vehicle setups:** point `entity` at an entity that belongs to the car you want; resolution is per device.
