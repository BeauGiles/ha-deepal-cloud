"""Binary sensors for Deepal vehicles."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .api import POWER_READY, door_locked
from .const import (
    CONF_LOW_TYRE_PRESSURE_KPA,
    DEFAULT_LOW_TYRE_PRESSURE_KPA,
    live_mqtt_enabled,
    vehicle_uses_tlv,
)
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity
from .gating import async_add_supported

#: Car-reported fault flags that must stay set this long before they show as
#: a problem. The car runs a self-test when it wakes and briefly raises
#: warnings that clear on their own; without this, every wake could fire a
#: "tyre warning" automation. A cleared flag turns the sensor off at once.
WARNING_SETTLE_SECONDS = 60
#: The S07 blinks its position lamps for up to 6 seconds as it powers on.
LAMP_START_SECONDS = 10
_SETTLED_WARNING_KEYS = frozenset(
    {
        "tire_front_left_warning",
        "tire_front_right_warning",
        "tire_rear_left_warning",
        "tire_rear_right_warning",
        "warning_12v_battery",
        "warning_tpms",
        "warning_brake_fluid",
        "warning_brake",
        "warning_power_limit",
        "warning_power_system",
        "warning_traction_battery_low",
        "warning_coolant_temperature",
        "warning_airbag",
        "warning_abs",
        "warning_eps",
    }
)


#: S05 dashboard warning lights: sensor key -> where the light is read.
#: Most come from the MQTT bits; airbag, ABS and power steering come from the
#: REST registers (0 healthy), since their MQTT bits glitch on a healthy car.
_WARNING_LIGHTS: dict[str, tuple[str, ...]] = {
    "warning_12v_battery": ("warningLights", "battery12v"),
    "warning_tpms": ("warningLights", "tpms"),
    "warning_brake_fluid": ("warningLights", "brakeFluid"),
    "warning_brake": ("warningLights", "brake"),
    "warning_power_limit": ("warningLights", "powerLimit"),
    "warning_power_system": ("warningLights", "powerSystem"),
    "warning_traction_battery_low": ("warningLights", "tractionBatteryLow"),
    "warning_coolant_temperature": ("warningLights", "coolantTemperature"),
    "warning_airbag": ("vehicleStatus", "airBagSysStatus"),
    "warning_abs": ("vehicleStatus", "absAntiLockBrakingSysStatus"),
    "warning_eps": ("vehicleStatus", "powerSteeringSysStatus"),
}


def _warning_light(data: dict[str, Any], key: str) -> bool | None:
    """Return a warning light as reported, or None where it can't be trusted.

    A lit light is unknown unless the car is ready (power state 2): a sleeping
    or waking car reports lights on a healthy vehicle. The S05 PHEV reports the
    coolant light lit all the time, so it is unknown on a car with a fuel tank.
    """
    value = _path_value(data, _WARNING_LIGHTS[key])
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if key == "warning_coolant_temperature" and _is_phev(data):
        return None
    if value == 0:
        return False
    power = _path_value(data, ("vehicleStatus", "powerStatus"))
    return True if power == POWER_READY else None


def _is_phev(data: dict[str, Any]) -> bool:
    fuel = data.get("fuel")
    return isinstance(fuel, dict) and any(fuel.get(k) is not None for k in ("levelPercent", "volumeL"))


def _path_value(data: dict[str, Any], path: tuple[str | int, ...]) -> Any:
    value: Any = data
    for key in path:
        if isinstance(key, int):
            if not isinstance(value, list) or len(value) <= key:
                return None
            value = value[key]
            continue
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _door(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("door") or {}


def _any_open(values: list[Any]) -> bool | None:
    """Return whether any known value is non-zero (open); None if none is known.

    A value the vehicle did not report counts as unknown, not as open.
    """
    known = [value for value in values if value is not None]
    if not known:
        return None
    return any(value != 0 for value in known)


def _charge(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("charge") or {}


def _charge_gun_connected(data: dict[str, Any]) -> bool | None:
    # chargeConStatus == 3 is the confirmed "connected" value (reverse-engineered
    # against a Deepal S07 AU-market account). Dylan's original (charge_connection
    # not in (0, 1)) over-fires on other status codes that aren't actually connected.
    charge_connection = _charge(data).get("chargeConStatus")
    if charge_connection is None:
        return None
    return charge_connection == 3


_TIRE_PRESSURE_PATHS: tuple[tuple[str, ...], ...] = (
    ("tire", "leftFront", "pressure"),
    ("tire", "rightFront", "pressure"),
    ("tire", "leftBack", "pressure"),
    ("tire", "rightBack", "pressure"),
)


def _tire_pressures(data: dict[str, Any]) -> list[float]:
    values = (_path_value(data, path) for path in _TIRE_PRESSURE_PATHS)
    return [value for value in values if isinstance(value, int | float)]


@dataclass(frozen=True, kw_only=True)
class DeepalBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], bool | None]


BINARY_SENSOR_NAMES = {
    "any_door_open": "Any door",
    "front_left_door_open": "Front left door",
    "front_right_door_open": "Front right door",
    "rear_left_door_open": "Rear left door",
    "rear_right_door_open": "Rear right door",
    "any_window_open": "Any window",
    "trunk": "Boot",
    "driver_lock": "Driver door locked",
    "passenger_lock": "Passenger door locked",
    "front_left_window_open": "Front left window",
    "front_right_window_open": "Front right window",
    "rear_left_window_open": "Rear left window",
    "rear_right_window_open": "Rear right window",
    "charge_con_status": "Charging cable",
    "dc_charge_gun_connect_status": "DC charge gun",
    "charge_status": "Charging",
    "defrost_status": "Defrost status",
    "air_recirculation": "Air recirculation",
    "charge_flap": "Charge flap",
    "connect_status": "Vehicle connected",
    "engine_sts": "Engine on",
    "key_battery_low": "Key fob battery",
    "high_beam": "High beam",
    "low_beam": "Low beam",
    "position_lamp": "Position lamp",
    "left_turn": "Left turn signal",
    "right_turn": "Right turn signal",
    "front_fog_lamp": "Front fog lamps",
    "rear_fog_lamp": "Rear fog lamp",
    "hood": "Bonnet",
    "driver_seat_heater_on": "Driver seat heater on",
    "front_passenger_seat_heater_on": "Front passenger seat heater on",
    "driver_seat_ventilation_on": "Driver seat ventilation on",
    "front_passenger_seat_ventilation_on": "Front passenger seat ventilation on",
    "tire_front_left_warning": "Front left tyre pressure warning",
    "tire_front_right_warning": "Front right tyre pressure warning",
    "tire_rear_left_warning": "Rear left tyre pressure warning",
    "tire_rear_right_warning": "Rear right tyre pressure warning",
    "tire_low_pressure": "Low tyre pressure",
    "warning_12v_battery": "12 V battery warning light",
    "warning_tpms": "Tyre pressure warning light",
    "warning_brake_fluid": "Brake fluid warning light",
    "warning_brake": "Brake warning light",
    "warning_power_limit": "Power limit warning light",
    "warning_power_system": "Power system warning light",
    "warning_traction_battery_low": "Low traction battery warning light",
    "warning_coolant_temperature": "Coolant temperature warning light",
    "warning_airbag": "Airbag warning light",
    "warning_abs": "ABS warning light",
    "warning_eps": "Power steering warning light",
}


# The car reports 3 for a lamp it has no valid reading for: the AU S07 sends it
# for every lamp while parked, in REST and MQTT alike. It is not "on".
_LAMP_NO_READING = 3


_LAMP_KEYS = {
    "high_beam": "highBeam",
    "low_beam": "lowBeam",
    "position_lamp": "positionLamp",
    "left_turn": "leftTurn",
    "right_turn": "rightTurn",
    "front_fog_lamp": "frontFoglamp",
    "rear_fog_lamp": "rearFoglamp",
}


def _open_unless_no_reading(data: dict[str, Any], path: tuple[str, ...]) -> bool | None:
    """Open unless 0; the S07's 3 ("no reading", as for its lamps) is unknown."""
    value = _path_value(data, path)
    if value is None or value == _LAMP_NO_READING:
        return None
    return value != 0


def _lamp_on(data: dict[str, Any], key: str) -> bool | None:
    value = _path_value(data, ("lamp", key))
    if value is None or value == _LAMP_NO_READING:
        return None
    return value != 0


BINARY_SENSORS: tuple[DeepalBinarySensorDescription, ...] = (
    DeepalBinarySensorDescription(
        key="any_door_open",
        translation_key="any_door_open",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _any_open(_door(data).get("doors") or []),
    ),
    DeepalBinarySensorDescription(
        key="any_window_open",
        translation_key="any_window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _any_open((data.get("window") or {}).get("windows") or []),
    ),
    DeepalBinarySensorDescription(
        key="front_left_door_open",
        translation_key="front_left_door_open",
        icon="mdi:car-door",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _path_value(data, ("door", "doors", 0)) != 0 if _path_value(data, ("door", "doors", 0)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="front_right_door_open",
        translation_key="front_right_door_open",
        icon="mdi:car-door",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _path_value(data, ("door", "doors", 1)) != 0 if _path_value(data, ("door", "doors", 1)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="rear_left_door_open",
        translation_key="rear_left_door_open",
        icon="mdi:car-door",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _path_value(data, ("door", "doors", 2)) != 0 if _path_value(data, ("door", "doors", 2)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="rear_right_door_open",
        translation_key="rear_right_door_open",
        icon="mdi:car-door",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _path_value(data, ("door", "doors", 3)) != 0 if _path_value(data, ("door", "doors", 3)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="trunk",
        translation_key="trunk",
        device_class=BinarySensorDeviceClass.DOOR,
        icon="mdi:car-back",
        value_fn=lambda data: (_door(data).get("trunk") != 0) if _door(data).get("trunk") is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="driver_lock",
        translation_key="driver_lock",
        value_fn=lambda data: door_locked(_door(data).get("driverLock")),
    ),
    DeepalBinarySensorDescription(
        key="passenger_lock",
        translation_key="passenger_lock",
        value_fn=lambda data: door_locked(_door(data).get("passengerLock")),
    ),
    DeepalBinarySensorDescription(
        key="front_left_window_open",
        translation_key="front_left_window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _path_value(data, ("window", "windows", 0)) != 0 if _path_value(data, ("window", "windows", 0)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="front_right_window_open",
        translation_key="front_right_window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _path_value(data, ("window", "windows", 1)) != 0 if _path_value(data, ("window", "windows", 1)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="rear_left_window_open",
        translation_key="rear_left_window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _path_value(data, ("window", "windows", 2)) != 0 if _path_value(data, ("window", "windows", 2)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="rear_right_window_open",
        translation_key="rear_right_window_open",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _path_value(data, ("window", "windows", 3)) != 0 if _path_value(data, ("window", "windows", 3)) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="charge_con_status",
        translation_key="charge_con_status",
        icon="mdi:ev-plug-type2",
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=_charge_gun_connected,
    ),
    DeepalBinarySensorDescription(
        key="dc_charge_gun_connect_status",
        translation_key="dc_charge_gun_connect_status",
        icon="mdi:ev-plug-ccs2",
        device_class=BinarySensorDeviceClass.PLUG,
        # == 3 is "connected", matching the AC chargeConStatus convention above.
        # Dylan's original checked == 0, which is inverted.
        value_fn=lambda data: (_charge(data).get("dcChargeGunConnectStatus") == 3) if _charge(data).get("dcChargeGunConnectStatus") is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="charge_status",
        translation_key="charge_status",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        # chargeStatus == 6 is "Charging" (0 = Charge Complete, 1 = Not Charging).
        # Dylan's original (!= 0) treated "Not Charging" (1) as charging too.
        value_fn=lambda data: (_charge(data).get("chargeStatus") == 6) if _charge(data).get("chargeStatus") is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="defrost_status",
        translation_key="defrost_status",
        value_fn=lambda data: _path_value(data, ("hvac", "defrostStatus")) != 0 if _path_value(data, ("hvac", "defrostStatus")) is not None else None,
    ),
    # S05 MQTT only.
    DeepalBinarySensorDescription(
        key="air_recirculation",
        translation_key="air_recirculation",
        value_fn=lambda data: {0: False, 1: True}.get(_path_value(data, ("hvac", "airRecycleStatus"))),
    ),
    DeepalBinarySensorDescription(
        key="charge_flap",
        translation_key="charge_flap",
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda data: _open_unless_no_reading(data, ("charge", "chargeCoverStatus")),
    ),
    DeepalBinarySensorDescription(
        key="connect_status",
        translation_key="connect_status",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _path_value(data, ("vehicleStatus", "connectStatus")) == 1 if _path_value(data, ("vehicleStatus", "connectStatus")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="engine_sts",
        translation_key="engine_sts",
        value_fn=lambda data: _path_value(data, ("vehicleStatus", "engineSts")) != 0 if _path_value(data, ("vehicleStatus", "engineSts")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="key_battery_low",
        translation_key="key_battery_low",
        device_class=BinarySensorDeviceClass.BATTERY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _path_value(data, ("vehicleStatus", "keyLowPower")) != 0 if _path_value(data, ("vehicleStatus", "keyLowPower")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="high_beam",
        translation_key="high_beam",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "highBeam"),
    ),
    DeepalBinarySensorDescription(
        key="low_beam",
        translation_key="low_beam",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "lowBeam"),
    ),
    DeepalBinarySensorDescription(
        key="position_lamp",
        translation_key="position_lamp",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "positionLamp"),
    ),
    DeepalBinarySensorDescription(
        key="left_turn",
        translation_key="left_turn",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "leftTurn"),
    ),
    DeepalBinarySensorDescription(
        key="right_turn",
        translation_key="right_turn",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "rightTurn"),
    ),
    # Fog lamps and bonnet: S05 MQTT and S07 live MQTT (beta).
    DeepalBinarySensorDescription(
        key="front_fog_lamp",
        translation_key="front_fog_lamp",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "frontFoglamp"),
    ),
    DeepalBinarySensorDescription(
        key="rear_fog_lamp",
        translation_key="rear_fog_lamp",
        device_class=BinarySensorDeviceClass.LIGHT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _lamp_on(data, "rearFoglamp"),
    ),
    DeepalBinarySensorDescription(
        key="hood",
        translation_key="hood",
        icon="mdi:car",
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda data: _open_unless_no_reading(data, ("door", "hood")),
    ),
    DeepalBinarySensorDescription(
        key="driver_seat_heater_on",
        translation_key="driver_seat_heater_on",
        value_fn=lambda data: _path_value(data, ("seat", "driver", "heatStatus")) > 0 if _path_value(data, ("seat", "driver", "heatStatus")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="front_passenger_seat_heater_on",
        translation_key="front_passenger_seat_heater_on",
        value_fn=lambda data: _path_value(data, ("seat", "passenger", "heatStatus")) > 0 if _path_value(data, ("seat", "passenger", "heatStatus")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="driver_seat_ventilation_on",
        translation_key="driver_seat_ventilation_on",
        value_fn=lambda data: _path_value(data, ("seat", "driver", "ventStatus")) > 0 if _path_value(data, ("seat", "driver", "ventStatus")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="front_passenger_seat_ventilation_on",
        translation_key="front_passenger_seat_ventilation_on",
        value_fn=lambda data: _path_value(data, ("seat", "passenger", "ventStatus")) > 0 if _path_value(data, ("seat", "passenger", "ventStatus")) is not None else None,
    ),
    # S05 MQTT only: the per-wheel warning flags (lfPressureWarning etc.) are
    # parsed into tire.<wheel>.warning already, but nothing read them until now.
    # S07/E07 condition data has no such field, so these stay hidden there.
    DeepalBinarySensorDescription(
        key="tire_front_left_warning",
        translation_key="tire_front_left_warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data: _path_value(data, ("tire", "leftFront", "warning")) != 0 if _path_value(data, ("tire", "leftFront", "warning")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="tire_front_right_warning",
        translation_key="tire_front_right_warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data: _path_value(data, ("tire", "rightFront", "warning")) != 0 if _path_value(data, ("tire", "rightFront", "warning")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="tire_rear_left_warning",
        translation_key="tire_rear_left_warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data: _path_value(data, ("tire", "leftBack", "warning")) != 0 if _path_value(data, ("tire", "leftBack", "warning")) is not None else None,
    ),
    DeepalBinarySensorDescription(
        key="tire_rear_right_warning",
        translation_key="tire_rear_right_warning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data: _path_value(data, ("tire", "rightBack", "warning")) != 0 if _path_value(data, ("tire", "rightBack", "warning")) is not None else None,
    ),
    # Built-in equivalent of a min_max + threshold helper pair: on when any
    # wheel is below _LOW_TIRE_PRESSURE_KPA. Unlike a threshold helper this is
    # stateless (no hysteresis), so it can flip on and off right at the edge of
    # the cutoff; the warning flags above (where the car reports them) don't
    # have that problem since the car decides. Available on every vehicle that
    # reports any tyre pressure, not just S05.
    DeepalBinarySensorDescription(
        key="tire_low_pressure",
        translation_key="tire_low_pressure",
        device_class=BinarySensorDeviceClass.PROBLEM,
        # Only used to decide whether this entity exists at all (see
        # _binary_supported below); the real, per-vehicle-configurable value
        # comes from DeepalBinarySensor.is_on's special case for this key.
        value_fn=lambda data: (
            min(_tire_pressures(data)) < DEFAULT_LOW_TYRE_PRESSURE_KPA if _tire_pressures(data) else None
        ),
    ),
    # S05 dashboard warning lights (beta). Hidden on cars that don't report them.
    DeepalBinarySensorDescription(
        key="warning_12v_battery",
        translation_key="warning_12v_battery",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_12v_battery": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_tpms",
        translation_key="warning_tpms",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_tpms": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_brake_fluid",
        translation_key="warning_brake_fluid",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_brake_fluid": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_brake",
        translation_key="warning_brake",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_brake": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_power_limit",
        translation_key="warning_power_limit",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_power_limit": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_power_system",
        translation_key="warning_power_system",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_power_system": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_traction_battery_low",
        translation_key="warning_traction_battery_low",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_traction_battery_low": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_coolant_temperature",
        translation_key="warning_coolant_temperature",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_coolant_temperature": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_airbag",
        translation_key="warning_airbag",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_airbag": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_abs",
        translation_key="warning_abs",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_abs": _warning_light(data, key),
    ),
    DeepalBinarySensorDescription(
        key="warning_eps",
        translation_key="warning_eps",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data, key="warning_eps": _warning_light(data, key),
    ),
)


def _binary_supported(description: DeepalBinarySensorDescription):
    """Return a predicate telling whether the vehicle reports this sensor's data."""
    light_path = _WARNING_LIGHTS.get(description.key)
    if light_path is not None:
        # Created whenever the car reports the light, even while it is unknown;
        # never for the PHEV's always-lit coolant light.
        def _light_supported(data: dict[str, Any]) -> bool:
            condition = data.get("condition") or {}
            if description.key == "warning_coolant_temperature" and _is_phev(condition):
                return False
            return _path_value(condition, light_path) is not None

        return _light_supported
    lamp_key = _LAMP_KEYS.get(description.key)
    if lamp_key is not None:
        # Created only once the car reports a real reading. The 3 ("no reading")
        # placeholder it sends for every lamp while parked does not count, so a
        # cloud-polled parked car never gains a shelf of permanently-Unknown
        # lamps; gating adds each one later, the first time it reports on/off.
        return lambda data: _path_value(data.get("condition") or {}, ("lamp", lamp_key)) not in (None, _LAMP_NO_READING)
    return lambda data: description.value_fn(data.get("condition") or {}) is not None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    await async_add_supported(
        hass,
        entry,
        coordinator,
        async_add_entities,
        [(DeepalBinarySensor(coordinator, description), _binary_supported(description)) for description in BINARY_SENSORS],
        "binary_sensor",
    )
    vehicle = (coordinator.data or {}).get("vehicle") or {}
    if vehicle_uses_tlv(vehicle) and live_mqtt_enabled(entry.data | entry.options, vehicle):
        async_add_entities([DeepalAwakeBinarySensor(coordinator)])


class DeepalAwakeBinarySensor(DeepalEntity, BinarySensorEntity):
    """S07: whether the car is awake and sending live data.

    Turns on at the first live message and off at the first poll after two
    minutes without one.
    """

    _attr_translation_key = "awake"
    _attr_name = "Awake"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "awake")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.car_awake


class DeepalBinarySensor(DeepalEntity, BinarySensorEntity):
    """Deepal binary sensor."""

    entity_description: DeepalBinarySensorDescription

    def __init__(self, coordinator: DeepalDataUpdateCoordinator, description: DeepalBinarySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._attr_name = BINARY_SENSOR_NAMES.get(description.key)
        self._fault_since: float | None = None
        self._last_power: int | None = None
        self._lamp_held_until = 0.0
        self._steady_lamp: bool | None = None
        self._cancel_lamp_update: CALLBACK_TYPE | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()
        wait = self._lamp_held_until - time.monotonic()
        if wait > 0 and self._cancel_lamp_update is None:
            self._cancel_lamp_update = async_call_later(self.hass, wait, self._show_steady_lamp)

    @callback
    def _show_steady_lamp(self, _now: datetime) -> None:
        self._cancel_lamp_update = None
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._cancel_lamp_update is not None:
            self._cancel_lamp_update()
            self._cancel_lamp_update = None
        await super().async_will_remove_from_hass()

    @property
    def is_on(self) -> bool | None:
        if self.entity_description.key == "tire_low_pressure":
            pressures = _tire_pressures(self.condition)
            if not pressures:
                return None
            threshold = (self.coordinator.entry.data | self.coordinator.entry.options).get(
                CONF_LOW_TYRE_PRESSURE_KPA, DEFAULT_LOW_TYRE_PRESSURE_KPA
            )
            return min(pressures) < threshold
        value = self.entity_description.value_fn(self.condition)
        if self.entity_description.key in _SETTLED_WARNING_KEYS:
            return self._settled(value)
        if self.entity_description.key == "position_lamp":
            return self._without_start_blinks(value)
        return value

    def _without_start_blinks(self, value: bool | None) -> bool | None:
        """Keep the lamp's last reading for the first seconds after power on."""
        now = time.monotonic()
        power = _path_value(self.condition, ("vehicleStatus", "powerStatus"))
        if power == POWER_READY and self._last_power not in (None, POWER_READY):
            self._lamp_held_until = now + LAMP_START_SECONDS
        if power is not None:
            self._last_power = power
        if now < self._lamp_held_until:
            return self._steady_lamp
        self._steady_lamp = value
        return value

    def _settled(self, value: bool | None) -> bool | None:
        """Report a fault only once it has been raised for WARNING_SETTLE_SECONDS."""
        if not value:
            self._fault_since = None
            return value
        now = time.monotonic()
        if self._fault_since is None:
            self._fault_since = now
        return now - self._fault_since >= WARNING_SETTLE_SECONDS
