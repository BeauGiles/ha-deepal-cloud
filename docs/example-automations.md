# Example automations

A handful of alerts people commonly want, built as plain Home Assistant
automations on this integration's own entities. No extra integration, card or
dashboard is needed.

Replace `<car>` with your entity prefix (**Settings -> Devices & services ->
Deepal -> Entities**) and `notify.my_phone` with your own notify target or a
[notify group](https://www.home-assistant.io/integrations/group/#notify-groups).
Not every entity below exists on every model; skip an automation if yours is
missing.

The IDs below are the ones a new install gets. An older install keeps the IDs
it had, for example `_trunk` for `_boot`, `_charge_status` for
`_charging_status`, `_total_mileage` for `_odometer`, or
`_tire_front_left_warning` for `_front_left_tyre_pressure_warning`. Check
yours on the Entities page.

## A reliable "parked" condition

Two sensors tell you directly:

- **Vehicle status** reads `Parked` or `In use`. In use means being driven, not
  just switched on. It has only been decoded on the S07.
- **Power status** reads `Off` or `On`. An S07 can stay `On` for a while after
  you walk away.

Both update live on an S07 with **Keep a live MQTT connection** on. Otherwise
they follow the regular poll.

So treat the car as parked when either says so:

```yaml
condition: or
conditions:
  - condition: state
    entity_id: sensor.<car>_vehicle_status
    state: Parked
  - condition: state
    entity_id: sensor.<car>_power_status
    state: "Off"
```

> [!NOTE]
> Power status read `Idle` / `Drive` before 0.4.6, and Vehicle status read
> `1` / `2` before 0.5.0. Automations written for those values no longer fire;
> update them to the ones above.

Every automation below that should stay quiet while you're driving uses this
condition block.

## Lost cloud connection

When Home Assistant can't reach Deepal's cloud, the car's entities become
`unavailable`:

```yaml
alias: Alert - Deepal cloud not answering
triggers:
  - trigger: state
    entity_id: sensor.<car>_state_of_charge
    to: unavailable
    for: "00:15:00"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: Home Assistant has had no answer from Deepal's cloud for 15 minutes.
mode: single
```

A cloud hiccup of a few minutes is normal; the delay keeps this from firing on
every blip. Don't use **Vehicle connected** for this: it shows what the cloud
last said about the car, and a sleeping car can still read as connected.

## Door, window or boot left open

```yaml
alias: Alert - car left open
triggers:
  - trigger: state
    entity_id:
      - binary_sensor.<car>_any_door
      - binary_sensor.<car>_any_window
      - binary_sensor.<car>_boot
    to: "on"
    for: "00:10:00"
conditions:
  - condition: or
    conditions:
      - condition: state
        entity_id: sensor.<car>_vehicle_status
        state: Parked
      - condition: state
        entity_id: sensor.<car>_power_status
        state: "Off"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: A door, window or the boot has been open for 10 minutes.
mode: single
```

## Lights left on

```yaml
alias: Alert - car lights left on
triggers:
  - trigger: state
    entity_id:
      - binary_sensor.<car>_position_lamp
      - binary_sensor.<car>_low_beam
      - binary_sensor.<car>_high_beam
    to: "on"
    for: "00:05:00"
conditions:
  - condition: or
    conditions:
      - condition: state
        entity_id: sensor.<car>_vehicle_status
        state: Parked
      - condition: state
        entity_id: sensor.<car>_power_status
        state: "Off"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: The lights have been on for 5 minutes while parked.
mode: single
```

## Seat heater or ventilation left on

```yaml
alias: Alert - seat heater or ventilation left on
triggers:
  - trigger: state
    entity_id:
      - binary_sensor.<car>_driver_seat_heater_on
      - binary_sensor.<car>_front_passenger_seat_heater_on
      - binary_sensor.<car>_driver_seat_ventilation_on
      - binary_sensor.<car>_front_passenger_seat_ventilation_on
    to: "on"
    for: "00:15:00"
conditions:
  - condition: state
    entity_id: sensor.<car>_power_status
    state: "Off"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: A seat heater or fan has been left on for 15 minutes.
mode: single
```

> [!NOTE]
> This one checks Power status alone, not the full parked condition above:
> seat heating only matters once the car is actually switched off.

## Low tyre pressure

**Low tyre pressure** turns on when any tyre is below the threshold set under
**Configure** (230 kPa by default). Set it to suit your car's placard:

```yaml
alias: Alert - low tyre pressure
triggers:
  - trigger: state
    entity_id: binary_sensor.<car>_low_tyre_pressure
    to: "on"
    for: "00:10:00"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: "Lowest tyre is {{ states('sensor.<car>_lowest_tyre_pressure') }} {{ state_attr('sensor.<car>_lowest_tyre_pressure', 'unit_of_measurement') }}."
mode: single
```

The S05, and the S07 with **Keep a live MQTT connection** on, also have the
car's own warning for each wheel, such as
`binary_sensor.<car>_front_left_tyre_pressure_warning`. To use those as well,
add them to the trigger's `entity_id` list. Nobody has seen one turn on yet.

## Low battery

```yaml
alias: Alert - low battery
triggers:
  - trigger: numeric_state
    entity_id: sensor.<car>_state_of_charge
    below: 20
conditions:
  - condition: state
    entity_id: binary_sensor.<car>_charging_cable
    state: "off"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: "Battery is at {{ states('sensor.<car>_state_of_charge') }}%."
mode: single
```

The condition keeps this quiet while you're already charging through that
level.

## Charging complete or interrupted

See [docs/live-activities.md](live-activities.md) for a Lock Screen Live
Activity that covers charging start, pause and completion with a running
countdown. These alerts are a plainer, banner-notification alternative if you
don't want a Live Activity:

```yaml
alias: Alert - charging finished or stopped early
triggers:
  - trigger: state
    entity_id: sensor.<car>_charging_status
    to: Charge Complete
    for: "00:02:00"
    id: finished
  - trigger: state
    entity_id: sensor.<car>_charging_status
    to: Not Charging
    for: "00:02:00"
    id: stopped
conditions:
  - condition: state
    entity_id: binary_sensor.<car>_charging_cable
    state: "on"
actions:
  - action: notify.my_phone
    data:
      title: Your car
      message: >-
        {{ 'Charging complete' if trigger.id == 'finished' else 'Charging stopped early' }}
        at {{ states('sensor.<car>_state_of_charge') }}%.
mode: single
```

The 2-minute delay matches the one in the Live Activity automation, for the
same reason: the cloud can briefly report the wrong status while the car and
charger renegotiate.
