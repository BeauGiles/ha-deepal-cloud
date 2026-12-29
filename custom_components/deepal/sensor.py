"""Sensors for Deepal vehicles."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL, PERCENTAGE, UnitOfLength, UnitOfPower, UnitOfTemperature, UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.recorder import get_instance as get_recorder_instance
from homeassistant.helpers.restore_state import RestoreEntity

from .api import (
    LIVE_CHARGE_STATES,
    absolute_humidity,
    mqtt_unmapped_attributes,
    sda_unmapped_attributes,
    tlv_unmapped_attributes,
)
from .capabilities import shows_charge_limit_number
from .const import (
    CONF_ENABLE_API_LOGGING,
    DOMAIN,
    live_mqtt_enabled,
    parked_address_enabled,
    vehicle_uses_mqtt,
    vehicle_uses_sda,
    vehicle_uses_tlv,
)
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity
from .gating import async_add_supported
from .parked_address import DeepalParkedAddressSensor

_RECORDER_EXCLUDE_KEY = f"{DOMAIN}_unrecorded_entity_ids"
_RECORDER_FILTER_WRAPPED = f"{DOMAIN}_recorder_filter_wrapped"


@callback
def _async_exclude_entity_from_recorder(hass: HomeAssistant, entity_id: str) -> Callable[[], None]:
    """Keep one entity out of history/logbook while leaving its live state available.

    Home Assistant has no first-class “don’t record this entity” flag for
    integrations yet, so we wrap the recorder’s entity filter the same way for
    every Deepal entity that opts out. Redacted API logging reloads the entry
    onto the recorded class instead.
    """
    excluded: set[str] = hass.data.setdefault(_RECORDER_EXCLUDE_KEY, set())
    excluded.add(entity_id)

    try:
        instance = get_recorder_instance(hass)
    except KeyError:
        return lambda: excluded.discard(entity_id)

    if not hass.data.get(_RECORDER_FILTER_WRAPPED):
        previous = instance.entity_filter

        def _filter(eid: str) -> bool:
            if eid in hass.data.get(_RECORDER_EXCLUDE_KEY, ()):
                return False
            return True if previous is None else previous(eid)

        instance.entity_filter = _filter
        hass.data[_RECORDER_FILTER_WRAPPED] = True

    return lambda: excluded.discard(entity_id)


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


def _temp_value(data: dict[str, Any], path: tuple[str | int, ...]) -> float | None:
    value = _path_value(data, path)
    return (value / 10) if isinstance(value, int | float) else None


def _millis_to_datetime(value: Any) -> datetime | None:
    try:
        millis = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(millis / 1000, UTC)


def _derived_charge_current(data: dict[str, Any]) -> float | None:
    """Fall back to whichever of AC/DC charge current is actually reporting.

    Only used when the car never sends a plain chargeCurrent field at all
    (confirmed absent from a real S07's diagnostics, while acChargeCurrent and
    dcChargeCurrent were both present). The inactive mode's field is 0 while
    not in use, so the larger of the two is the one actually charging. The DC
    field is the pack current, which is negative while charging.
    """
    ac = _path_value(data, ("charge", "acChargeCurrent"))
    dc = _path_value(data, ("charge", "dcChargeCurrent"))
    ac = ac if isinstance(ac, int | float) else None
    dc = dc if isinstance(dc, int | float) else None
    if ac is None and dc is None:
        return None
    return max(ac or 0.0, abs(dc or 0.0))


def _format_hours_minutes(minutes: Any) -> str | None:
    """Format remaining charge minutes as H:MM, "Not applicable", or None.

    The duration-style sensor shows seconds in the frontend; this text form is
    meant for dashboards. 8191 is the app's "no estimate" value - this sensor
    has no device_class/unit, so it can say "Not applicable" instead of
    falling back to a plain Unknown. Idea and format follow
    Sunek0/ha-deepal-alternative (MIT).
    """
    if minutes == 8191:
        return "Not applicable"
    if not isinstance(minutes, int | float) or minutes < 0:
        return None
    total = int(minutes)
    return f"{total // 60}:{total % 60:02d}"


@dataclass(frozen=True, kw_only=True)
class DeepalSensorDescription(SensorEntityDescription):
    path: tuple[str | int, ...]
    divide_by: float | None = None
    timestamp_ms: bool = False
    options: list[str] | None = None
    value_map: dict[int, str] | None = None


SENSOR_NAMES = {
    "charge_limit": "Charge limit",
    "fan_level": "Cabin fan level",
    "sunroof_position": "Sunroof position",
    "soc": "State of charge",
    "charging_type": "Charging type",
    "drv_mileage": "Estimated range",
    "total_mileage": "Odometer",
    "mileage_yesterday": "Distance yesterday",
    "trip_mileage": "Trip distance",
    "speed": "Speed",
    "last_updated_at": "Vehicle data timestamp",
    "inside_temp": "Inside temperature",
    "outside_temp": "Outside temperature",
    "ac_status": "Cabin climate mode",
    "inside_humidity": "Cabin humidity",
    "inside_pm25": "Cabin PM2.5",
    "inside_air_quality_level": "Cabin air quality index",
    "charge_status": "Charging status",
    "charge_current": "Charging current",
    "ac_charge_current": "AC charging current (all phases)",
    "dc_charge_current": "Battery current",
    "remain_charge_time": "Remaining charge time",
    "remain_charge_time_hhmm": "Remaining charge time (H:MM)",
    "tire_front_left_pressure": "Front left tyre pressure",
    "tire_front_right_pressure": "Front right tyre pressure",
    "tire_rear_left_pressure": "Rear left tyre pressure",
    "tire_rear_right_pressure": "Rear right tyre pressure",
    "tire_lowest_pressure": "Lowest tyre pressure",
    "fuel_level": "Fuel level",
    "fuel_volume": "Fuel volume",
    "fuel_range": "Fuel range",
    "fuel_tank_capacity": "Fuel tank capacity",
    "driver_seat_heater_level": "Driver seat heater level",
    "front_passenger_seat_heater_level": "Front passenger seat heater level",
    "rear_left_seat_heater_level": "Rear left seat heater level",
    "rear_right_seat_heater_level": "Rear right seat heater level",
    "steering_wheel_heater": "Steering wheel heater",
    "vehicle_status": "Vehicle status",
    "power_status": "Power status",
    "gear_signal": "Gear signal",
    "epb_sts": "Electronic parking brake status",
    "img_url": "Vehicle image URL",
    "refresh_failure_count": "Refresh failure count",
    "ota_status": "OTA status",
}


def _remaining_charge_minutes(condition: dict[str, Any]) -> int | float | None:
    """Minutes to full (8191 = no estimate); 0 whenever the car isn't charging.

    With no charge running there is nothing left to charge. A known "not
    charging" also wins over a leftover estimate: when an S07 charge ends the
    live report sends 8191 ("no estimate"), which is dropped, so the last
    figure (say 3 minutes) would otherwise stay on screen.
    """
    status = _path_value(condition, ("charge", "chargeStatus"))
    if status is not None and status != 6:
        return 0
    return _path_value(condition, ("charge", "remainChargeTime"))


SENSORS: tuple[DeepalSensorDescription, ...] = (
    DeepalSensorDescription(
        key="soc",
        translation_key="soc",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        path=("vehicleStatus", "soc"),
    ),
    DeepalSensorDescription(
        key="drv_mileage",
        translation_key="drv_mileage",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("vehicleStatus", "drvMileage"),
    ),
    DeepalSensorDescription(
        key="total_mileage",
        translation_key="total_mileage",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        path=("vehicleStatus", "totalMileage"),
    ),
    DeepalSensorDescription(
        key="mileage_yesterday",
        translation_key="mileage_yesterday",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("vehicleStatus", "mileageYesterday"),
    ),
    DeepalSensorDescription(
        key="trip_mileage",
        translation_key="trip_mileage",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        path=("vehicleStatus", "tripMileage"),
    ),
    DeepalSensorDescription(
        key="speed",
        translation_key="speed",
        native_unit_of_measurement="km/h",
        device_class=SensorDeviceClass.SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("vehicleStatus", "speed"),
    ),
    DeepalSensorDescription(
        key="inside_temp",
        translation_key="inside_temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("hvac", "insideTemp"),
        divide_by=10,
    ),
    DeepalSensorDescription(
        key="outside_temp",
        translation_key="outside_temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("hvac", "outsideTemp"),
        divide_by=10,
    ),
    DeepalSensorDescription(
        key="ac_status",
        translation_key="ac_status",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:air-conditioner",
        path=(),
        options=["off", "heat_cool"],
    ),
    DeepalSensorDescription(
        key="inside_humidity",
        translation_key="inside_humidity",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        path=("hvac", "insideHumidity"),
    ),
    DeepalSensorDescription(
        key="inside_pm25",
        translation_key="inside_pm25",
        native_unit_of_measurement="ug/m3",
        icon="mdi:air-filter",
        state_class=SensorStateClass.MEASUREMENT,
        path=("hvac", "insidePm25"),
    ),
    DeepalSensorDescription(
        key="inside_air_quality_level",
        translation_key="inside_air_quality_level",
        # Promoted out of Diagnostic: cabin air quality is a primary
        # Sensors-card reading, not a diagnostic one.
        path=("hvac", "insideAirQualityLevel"),
    ),
    DeepalSensorDescription(
        key="charge_status",
        translation_key="charge_status",
        # Promoted out of Diagnostic: charging status is a primary
        # Sensors-card reading, not a diagnostic one, and this tells more
        # than the plain Charging on/off binary sensor.
        path=("charge", "chargeStatus"),
    ),
    DeepalSensorDescription(
        key="charging_type",
        translation_key="charging_type",
        device_class=SensorDeviceClass.ENUM,
        options=["none", "ac", "dc"],
        path=("charge", "chargeConStatus"),
    ),
    # Three current readings, each a distinct point in the circuit so they
    # diverge during real charging:
    #   charge_current     - the headline "charging current" (0 when idle)
    #   ac_charge_current  - current drawn from the AC supply into the OBC,
    #                        summed over all phases: 43.5 A on an AU S07 on a
    #                        3-phase 11 kW charger (about 14.5 A a phase), with
    #                        the pack taking 365.5 V x 27.2 A = 9.9 kW
    #   dc_charge_current  - HV battery pack current (signed; -ve = charging)
    DeepalSensorDescription(
        key="charge_current",
        translation_key="charge_current",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("charge", "chargeCurrent"),
    ),
    DeepalSensorDescription(
        key="ac_charge_current",
        translation_key="ac_charge_current",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("charge", "acChargeCurrent"),
    ),
    DeepalSensorDescription(
        key="dc_charge_current",
        translation_key="dc_charge_current",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("charge", "dcChargeCurrent"),
    ),
    DeepalSensorDescription(
        key="insulation_resistance",
        translation_key="insulation_resistance",
        native_unit_of_measurement="kΩ",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_registry_enabled_default=False,
        path=("vehicleStatus", "insulateResistance"),
    ),
    DeepalSensorDescription(
        key="remain_charge_time",
        translation_key="remain_charge_time",
        native_unit_of_measurement="min",
        state_class=SensorStateClass.MEASUREMENT,
        path=("charge", "remainChargeTime"),
    ),
    DeepalSensorDescription(
        key="remain_charge_time_hhmm",
        translation_key="remain_charge_time_hhmm",
        icon="mdi:timer-outline",
        # A text copy of Remaining charge time: with no unit, Home Assistant
        # logs every minute of the countdown in the logbook. Off unless wanted.
        entity_registry_enabled_default=False,
        path=("charge", "remainChargeTime"),
    ),
    # The S07 has the Charge limit number instead, once remote commands are on.
    DeepalSensorDescription(
        key="charge_limit",
        translation_key="charge_limit",
        native_unit_of_measurement="%",
        path=("charge", "maxSocPercent"),
    ),
    # S05 only. The S07's fan level comes from DeepalCabinFanSensor.
    DeepalSensorDescription(
        key="fan_level",
        translation_key="cabin_fan_level",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.MEASUREMENT,
        path=("hvac", "fanLevel"),
    ),
    DeepalSensorDescription(
        key="sunroof_position",
        translation_key="sunroof_position",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        path=("window", "sunroofDegree"),
    ),
    DeepalSensorDescription(
        key="tire_front_left_pressure",
        translation_key="tire_front_left_pressure",
        native_unit_of_measurement="kPa",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("tire", "leftFront", "pressure"),
    ),
    DeepalSensorDescription(
        key="tire_front_right_pressure",
        translation_key="tire_front_right_pressure",
        native_unit_of_measurement="kPa",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("tire", "rightFront", "pressure"),
    ),
    DeepalSensorDescription(
        key="tire_rear_left_pressure",
        translation_key="tire_rear_left_pressure",
        native_unit_of_measurement="kPa",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("tire", "leftBack", "pressure"),
    ),
    DeepalSensorDescription(
        key="tire_rear_right_pressure",
        translation_key="tire_rear_right_pressure",
        native_unit_of_measurement="kPa",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=("tire", "rightBack", "pressure"),
    ),
    # The lowest of the four, so a dashboard or automation doesn't need four
    # separate thresholds - the same thing a min_max + threshold helper pair
    # would do, built in. Created only once at least one wheel reports a
    # pressure (see _sensor_supported below); hidden on cars with none.
    DeepalSensorDescription(
        key="tire_lowest_pressure",
        translation_key="tire_lowest_pressure",
        native_unit_of_measurement="kPa",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        path=(),
    ),
    # PHEV and range extender (EREV) only: from the S05 PHEV's live reports
    # and the REST fuel block (Sunek0/ha-deepal-alternative, MIT, for the raw
    # field names, hardware-validated against a real S05 PHEV). Absent on a
    # BEV, so hidden there.
    DeepalSensorDescription(
        key="fuel_level",
        translation_key="fuel_level",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("fuel", "levelPercent"),
    ),
    DeepalSensorDescription(
        key="fuel_volume",
        translation_key="fuel_volume",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("fuel", "volumeL"),
    ),
    DeepalSensorDescription(
        key="fuel_range",
        translation_key="fuel_range",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
        path=("fuel", "remainingRangeKm"),
    ),
    DeepalSensorDescription(
        key="fuel_tank_capacity",
        translation_key="fuel_tank_capacity",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        path=("fuel", "tankCapacityL"),
    ),
    DeepalSensorDescription(
        key="driver_seat_heater_level",
        translation_key="driver_seat_heater_level",
        path=("seat", "driver", "heatStatus"),
    ),
    DeepalSensorDescription(
        key="front_passenger_seat_heater_level",
        translation_key="front_passenger_seat_heater_level",
        path=("seat", "passenger", "heatStatus"),
    ),
    DeepalSensorDescription(
        key="rear_left_seat_heater_level",
        translation_key="rear_left_seat_heater_level",
        path=("seat", "leftBack", "heatStatus"),
    ),
    DeepalSensorDescription(
        key="rear_right_seat_heater_level",
        translation_key="rear_right_seat_heater_level",
        path=("seat", "rightBack", "heatStatus"),
    ),
    DeepalSensorDescription(
        key="steering_wheel_heater",
        translation_key="steering_wheel_heater",
        path=(),
    ),
    DeepalSensorDescription(
        key="vehicle_status",
        translation_key="vehicle_status",
        entity_category=EntityCategory.DIAGNOSTIC,
        # Undecoded upstream. On an AU S07 (2026-12-04 to 11) it read 1 for
        # every drive and 2 while parked, in step with the cabin climate.
        # "In use" means being driven, not switched on: over 57 drives (2026-12-15
        # to 24) it came with the first movement or in a live report before it,
        # 17 s to 4 min after Power status went on.
        path=("vehicleStatus", "status"),
        value_map={1: "In use", 2: "Parked"},
    ),
    DeepalSensorDescription(
        key="power_status",
        translation_key="power_status",
        # Promoted out of Diagnostic: it's a primary Sensors-card entity, not Diagnostic.
        #
        # This is a power/ignition state, not a gear or drive-mode indicator -
        # it reads "On" whenever the HV system is awake (driving, parked with
        # accessories on, pre-conditioning, etc.), not only while driving.
        # Sunek0/ha-deepal-alternative (MIT) reverse-engineered this field with
        # a real test suite and verified 0 = off, non-zero = on; the actual
        # gear/drive state lives in the separate, still-undecoded
        # ``vehicleStatus.gearSignal`` field (see the Gear signal sensor).
        # Previously mislabeled here as "Idle"/"Drive", which implied the
        # wrong thing.
        path=("vehicleStatus", "powerStatus"),
        # Sunek0's SDK treats 3 as On as well.
        value_map={0: "Off", 2: "On", 3: "On"},
    ),
    DeepalSensorDescription(
        key="gear_signal",
        translation_key="gear_signal",
        entity_category=EntityCategory.DIAGNOSTIC,
        path=("vehicleStatus", "gearSignal"),
    ),
    DeepalSensorDescription(
        key="epb_sts",
        translation_key="epb_sts",
        entity_category=EntityCategory.DIAGNOSTIC,
        path=("vehicleStatus", "epbSts"),
    ),
    DeepalSensorDescription(
        key="refresh_failure_count",
        translation_key="refresh_failure_count",
        entity_category=EntityCategory.DIAGNOSTIC,
        state_class=SensorStateClass.TOTAL_INCREASING,
        path=(),
    ),
    DeepalSensorDescription(
        key="img_url",
        translation_key="img_url",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        path=(),
    ),
    DeepalSensorDescription(
        key="ota_status",
        translation_key="ota_status",
        icon="mdi:update",
        entity_category=EntityCategory.DIAGNOSTIC,
        path=(),
    ),
)


# Sensors that are always created: they do not come from the vehicle's condition.
ALWAYS_SENSORS = frozenset({"refresh_failure_count", "img_url"})


def _condition(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("condition") or {}


_TIRE_PATHS: tuple[tuple[str, ...], ...] = (
    ("tire", "leftFront", "pressure"),
    ("tire", "rightFront", "pressure"),
    ("tire", "leftBack", "pressure"),
    ("tire", "rightBack", "pressure"),
)


def _tire_pressures(condition: dict[str, Any]) -> list[float]:
    values = (_path_value(condition, path) for path in _TIRE_PATHS)
    return [value for value in values if isinstance(value, int | float)]


def _humidity_attributes(condition: dict[str, Any]) -> dict[str, Any] | None:
    """S05 only: the absolute humidity the car sends, which the percentage is worked out from."""
    hvac = condition.get("hvac") or {}
    raw = hvac.get("insideHumidityRaw")
    if not isinstance(raw, int | float):
        return None
    inside = hvac.get("insideTemp")
    return {
        "raw_value": raw,
        "absolute_humidity_g_m3": absolute_humidity(raw),
        "cabin_temperature": inside / 10 if isinstance(inside, int | float) else None,
    }


def _sensor_supported(description: DeepalSensorDescription):
    """Return a predicate telling whether the vehicle reports this sensor's data."""
    key = description.key
    if key in ALWAYS_SENSORS:
        return lambda data: True
    if key == "ota_status":
        return lambda data: bool(data.get("ota"))
    if key == "ac_status":
        return lambda data: _path_value(_condition(data), ("hvac", "acStatus")) is not None
    if key == "steering_wheel_heater":
        return lambda data: _path_value(_condition(data), ("vehicleStatus", "steeringWheelHeater")) is not None
    if key == "tire_lowest_pressure":
        return lambda data: bool(_tire_pressures(_condition(data)))
    if key == "charging_type":
        return lambda data: _plugged_in(_condition(data)) is not None
    if key == "charge_current":
        return lambda data: (
            _path_value(_condition(data), ("charge", "chargeCurrent")) is not None
            or _derived_charge_current(_condition(data)) is not None
        )
    path = description.path
    return lambda data: _path_value(_condition(data), path) is not None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    has_charge_limit_number = shows_charge_limit_number(coordinator)
    async_add_entities([DeepalRawConditionSensor(coordinator)])
    vehicle = (coordinator.data or {}).get("vehicle") or {}
    settings = entry.data | entry.options
    # With redacted API logging on, the raw-signal sensors keep their
    # attributes in history too, for debugging. Changing the option reloads
    # the entry, which picks the class again. The vehicle-data timestamp uses
    # the same switch so it only fills history while debugging.
    recorded = bool(settings.get(CONF_ENABLE_API_LOGGING, False))
    stamp_sensor = DeepalLastUpdatedSensorRecorded if recorded else DeepalLastUpdatedSensor
    async_add_entities([stamp_sensor(coordinator)])
    sda_sensor = DeepalSdaDataSensorRecorded if recorded else DeepalSdaDataSensor
    mqtt_sensor = DeepalMqttDataSensorRecorded if recorded else DeepalMqttDataSensor
    if vehicle_uses_sda(vehicle):
        async_add_entities([sda_sensor(coordinator)])
    elif vehicle_uses_mqtt(vehicle):
        async_add_entities([mqtt_sensor(coordinator)])
    elif vehicle_uses_tlv(vehicle) and live_mqtt_enabled(settings, vehicle):
        # S07: only the live session produces raw MQTT signals.
        async_add_entities(
            [
                mqtt_sensor(coordinator, tlv=True),
                DeepalChargingPowerSensor(coordinator),
                DeepalBatteryPowerSensor(coordinator),
                DeepalCabinFanSensor(coordinator),
            ]
        )
    if parked_address_enabled(settings, vehicle):
        async_add_entities([DeepalParkedAddressSensor(coordinator)])
    else:
        _remove_parked_address(hass, coordinator.vehicle_id)
    await async_add_supported(
        hass,
        entry,
        coordinator,
        async_add_entities,
        [
            (
                (DeepalOdometerSensor if description.key == "total_mileage" else DeepalSensor)(coordinator, description),
                _sensor_supported(description),
            )
            for description in SENSORS
            if not (description.key == "charge_limit" and has_charge_limit_number)
        ]
        + [
            (
                DeepalChargeFinishSensor(coordinator),
                lambda data: _path_value(_condition(data), ("charge", "remainChargeTime")) is not None,
            )
        ],
        "sensor",
    )


def _remove_parked_address(hass: HomeAssistant, vehicle_id: str) -> None:
    """Remove the Parked address sensor once its option, or Vehicle location, is off."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{vehicle_id}_parked_address")
    if entity_id:
        registry.async_remove(entity_id)


class DeepalSensor(DeepalEntity, SensorEntity):
    """Deepal sensor."""

    entity_description: DeepalSensorDescription

    def __init__(self, coordinator: DeepalDataUpdateCoordinator, description: DeepalSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._attr_name = SENSOR_NAMES.get(description.key)
        if description.options:
            self._attr_options = description.options

    @property
    def native_value(self) -> Any:
        if self.entity_description.key == "ac_status":
            return _cabin_climate_mode_state(self.condition)
        if self.entity_description.key == "charge_status":
            return _charge_status_state(self.condition)
        if self.entity_description.key == "charging_type":
            return _charging_type(self.condition)
        if self.entity_description.key == "charge_current":
            # 0 rather than a stale/idle reading whenever the car says it
            # isn't charging: on the S07 the raw chargeCurrent field tracks
            # the pack current and sits non-zero even when parked, which read
            # as a duplicate of Battery current. This makes it a clean "how
            # many amps is it charging at", correct in both AC and DC modes.
            status = _path_value(self.condition, ("charge", "chargeStatus"))
            if status is not None and status != 6:
                return 0
            value = _path_value(self.condition, self.entity_description.path)
            if value is not None:
                return value
            # Some cars never send the combined chargeCurrent field at all
            # (confirmed on a real S07's diagnostics), only the AC/DC
            # breakdown - fall back to whichever of those is actually
            # reporting a charge (the other is 0 while not in use).
            return _derived_charge_current(self.condition)
        if self.entity_description.key == "ac_charge_current":
            # No current flows from the supply unless the car is charging; a
            # stale REST reading (about 44 A after an S07 charge) must not stay.
            status = _path_value(self.condition, ("charge", "chargeStatus"))
            if status is not None and status != 6:
                return 0
            return _path_value(self.condition, self.entity_description.path)
        if self.entity_description.key in ("remain_charge_time", "remain_charge_time_hhmm"):
            minutes = _remaining_charge_minutes(self.condition)
            if self.entity_description.key == "remain_charge_time_hhmm":
                return _format_hours_minutes(minutes)
            return None if minutes == 8191 else minutes  # 8191: "no estimate"
        if self.entity_description.key == "steering_wheel_heater":
            return _steering_wheel_heater_state(self.condition)
        if self.entity_description.key == "tire_lowest_pressure":
            pressures = _tire_pressures(self.condition)
            return min(pressures) if pressures else None
        if self.entity_description.key == "refresh_failure_count":
            return self.coordinator.refresh_failure_count
        if self.entity_description.key == "img_url":
            return ((self.coordinator.data or {}).get("vehicle") or {}).get("imgUrl")
        if self.entity_description.key == "ota_status":
            ota = (self.coordinator.data or {}).get("ota")
            if not ota:
                return None
            state = ota.get("state", "Unknown")
            process = ota.get("process", 0)
            if state == "INSTALLED":
                return "Up to date"
            if state == "DOWNLOADING":
                return f"Downloading {process}%"
            if state == "INSTALLING":
                return f"Installing {process}%"
            return state
        if self.entity_description.timestamp_ms:
            return _millis_to_datetime(_path_value(self.condition, self.entity_description.path))
        value = _path_value(self.condition, self.entity_description.path)
        if self.entity_description.value_map is not None and value is not None:
            return self.entity_description.value_map.get(value, f"Unknown ({value})")
        if self.entity_description.divide_by and isinstance(value, int | float):
            return value / self.entity_description.divide_by
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "refresh_failure_count":
            return {"last_failure": self.coordinator.last_refresh_failure}
        if self.entity_description.key == "inside_humidity":
            return _humidity_attributes(self.condition)
        if self.entity_description.key == "img_url":
            vehicle = ((self.coordinator.data or {}).get("vehicle") or {})
            return {
                "series": vehicle.get("seriesName") or vehicle.get("seriesCode"),
                "model": vehicle.get("modelName") or vehicle.get("modelCode"),
            }
        if self.entity_description.key == "ota_status":
            ota = (self.coordinator.data or {}).get("ota")
            if not ota:
                return {}
            return {
                "stage": ota.get("stage"),
                "process": ota.get("process"),
                "state": ota.get("state"),
                "task_id": (ota.get("taskBase") or {}).get("taskId"),
            }
        if self.entity_description.key == "ac_status":
            hvac = self.condition.get("hvac") or {}
            return {
                "raw_ac_status": hvac.get("acStatus"),
                "target_temperature": _temp_value(self.condition, ("hvac", "remoteTemp")),
            }
        if self.entity_description.key == "steering_wheel_heater":
            vehicle_status = self.condition.get("vehicleStatus") or {}
            return {
                "raw_switch": vehicle_status.get("steeringWheelHeater"),
                "raw_level": vehicle_status.get("steeringWheelHeaterLevel"),
                "levels": {"0": "Off", "1": "Low", "2": "Medium", "3": "High"},
            }
        return None


#: The car's estimate moves by a minute or two between reports; keep the shown
#: finish time until it is out by this much, so it doesn't change every minute.
FINISH_TIME_STEP = timedelta(minutes=3)


class DeepalChargeFinishSensor(DeepalEntity, SensorEntity):
    """When the car expects the running charge to end, from Remaining charge time.

    Unknown while it isn't charging or has no estimate.
    """

    _attr_translation_key = "charge_finish_time"
    _attr_name = "Charge finish time"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "charge_finish_time")
        self._minutes: float | None = None
        self._finish: datetime | None = None
        self._update_finish(datetime.now(UTC))

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_finish(datetime.now(UTC))
        super()._handle_coordinator_update()

    def _update_finish(self, now: datetime) -> None:
        minutes = _number(_remaining_charge_minutes(self.condition))
        if minutes is None or not 0 < minutes < 8191:  # 8191: "no estimate"
            self._minutes = self._finish = None
            return
        if minutes == self._minutes:
            return  # the same report again: counting on from now would push it later
        self._minutes = minutes
        finish = (now + timedelta(minutes=minutes)).replace(second=0, microsecond=0)
        if self._finish is None or abs(finish - self._finish) >= FINISH_TIME_STEP:
            self._finish = finish

    @property
    def native_value(self) -> datetime | None:
        return self._finish


class DeepalLastUpdatedSensor(DeepalEntity, SensorEntity):
    """Vehicle data timestamp for the card; history only while debugging.

    Enabled by default so the vehicle card can show “Updated … ago” when
    telematics are stale. The value changes on every poll and live push, so by
    default it is kept out of the recorder (live state still updates). With
    redacted API logging on, ``DeepalLastUpdatedSensorRecorded`` keeps history.
    """

    _attr_translation_key = "last_updated_at"
    _attr_name = "Vehicle data timestamp"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_registry_enabled_default = True
    _record_history = False

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "last_updated_at")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if not self._record_history:
            self.async_on_remove(_async_exclude_entity_from_recorder(self.hass, self.entity_id))

    @property
    def native_value(self) -> datetime | None:
        return _millis_to_datetime(self.condition.get("lastUpdatedAt"))


class DeepalLastUpdatedSensorRecorded(DeepalLastUpdatedSensor):
    """Vehicle data timestamp kept in history (API logging on)."""

    _record_history = True


class DeepalRawConditionSensor(DeepalEntity, SensorEntity):
    """Diagnostic sensor exposing the complete condition payload."""

    _attr_translation_key = "raw_condition"
    _attr_name = "Raw condition data"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_registry_enabled_default = False
    # The whole condition, location included, changes on every poll and push:
    # keep it out of the recorder (it still shows live).
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "raw_condition")

    @property
    def native_value(self) -> datetime | None:
        return _millis_to_datetime(self.condition.get("lastUpdatedAt"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"condition": self.condition}


def _plugged_in(condition: dict[str, Any]) -> bool | None:
    """Return whether a charging plug is in (3 = connected), or None when unknown."""
    charge = condition.get("charge")
    charge = charge if isinstance(charge, dict) else {}
    statuses = [charge.get("chargeConStatus"), charge.get("dcChargeGunConnectStatus")]
    if all(status is None for status in statuses):
        return None
    return 3 in statuses


def _charging_type(condition: dict[str, Any]) -> str | None:
    """Return none, ac or dc from which plug the car reports connected (3)."""
    charge = condition.get("charge")
    charge = charge if isinstance(charge, dict) else {}
    if charge.get("dcChargeGunConnectStatus") == 3:
        return "dc"
    if charge.get("chargeConStatus") == 3:
        return "ac"
    return None if _plugged_in(condition) is None else "none"


_CHARGE_STATUS_NAMES = {0: "Charge Complete", 1: "Not Charging", 6: "Charging"}
#: S05 ChrgSts values with a more specific name than Not Charging.
S05_CHARGE_STATE_NAMES = {5: "Paused", 8: "Waiting"}


def _as_live_state(value: Any) -> int | None:
    """A known live charging flag (see LIVE_CHARGE_STATES), or None."""
    if isinstance(value, bool) or not isinstance(value, int | float) or int(value) != value:
        return None
    return int(value) if int(value) in LIVE_CHARGE_STATES else None


def _charge_status_state(condition: dict[str, Any]) -> str | None:
    """Return the Charging status text.

    The S07 poll also reports 0 ("Charge Complete") with no plug in, usually
    while the car is awake after a drive (seen on an AU S07, 2026-12-11), so
    0 only reads as Charge Complete while a plug is connected.
    """
    value = _path_value(condition, ("charge", "chargeStatus"))
    if value is None:
        return None
    if value != 6 and _plugged_in(condition):
        # The car's own reason for not charging. S07 live MQTT: its charging
        # flag (a solar pause read as Charge Complete from REST's 0 before).
        # S05: ChrgSts 5 (stopped with the cable in, seen with the wallbox
        # switched off) and 8 (waiting for the charge schedule).
        raw = condition.get("rawMqtt")
        raw = raw if isinstance(raw, dict) else {}
        live = _as_live_state(raw.get("batteryChargeStatus"))
        if live is not None and live != 1:
            return LIVE_CHARGE_STATES[live]
        s05 = raw.get("ChrgSts")
        if s05 in S05_CHARGE_STATE_NAMES and not isinstance(s05, bool):
            return S05_CHARGE_STATE_NAMES[s05]
    if value == 0 and _plugged_in(condition) is False:
        return "Not Charging"
    return _CHARGE_STATUS_NAMES.get(value, f"Unknown ({value})")


def _number(value: Any) -> float | None:
    """Return a finite number, or None for missing, text or bool values."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


class DeepalOdometerSensor(DeepalSensor, RestoreEntity):
    """The odometer, which must never step back.

    REST sends whole kilometres and live reports a decimal, and the coordinator
    keeps the decimal within the same kilometre. That memory was lost on a
    restart, so the first REST poll stepped back (18540.7 to 18540 on an AU S07,
    2026-12-17), which a total-increasing sensor records as a reset. The last
    state is restored and seeds the coordinator's hold.
    """

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        try:
            restored = float(last.state) if last is not None else None
        except (TypeError, ValueError):
            restored = None
        if restored is None:
            return
        self.coordinator.seed_odometer(restored)
        self._restored_odometer = restored

    @property
    def native_value(self) -> Any:
        value = super().native_value
        return held_odometer(value, getattr(self, "_restored_odometer", None))


def held_odometer(value: Any, restored: float | None) -> Any:
    """Keep a restored reading over a lower one within the same kilometre."""
    if isinstance(value, int | float) and not isinstance(value, bool) and restored is not None:
        if restored > value and math.floor(restored) == math.floor(value):
            return restored
    return value


class DeepalCabinFanSensor(DeepalEntity, SensorEntity):
    """Cabin fan level from the S07's live pushes (beta, diagnostic).

    ``frontReqWindLevel`` and ``airConditioningHairRatings`` both read 7 just
    after power-on on an AU S07 (2026-12-11) and both 0 once it was switched
    off, so they look like the fan speed. The MQTT data sensor's attributes
    aren't kept in history, so this sensor exists to record the value over
    time and check whether it can tell when the climate is running. Both raw
    values stay on the MQTT data sensor too.
    """

    _attr_translation_key = "cabin_fan_level"
    _attr_name = "Cabin fan level"
    _attr_icon = "mdi:fan"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "cabin_fan_level")

    def _raw(self) -> dict[str, Any]:
        raw = self.condition.get("rawMqtt")
        return raw if isinstance(raw, dict) else {}

    @property
    def native_value(self) -> float | None:
        live = _number(self._raw().get("frontReqWindLevel"))
        if live is not None:
            return live
        # No live push: a parked, powered-off car has its fan off, so report 0
        # rather than going unavailable and leaving gaps in the history. Matches
        # the battery-power and charging-power sensors. Any other state (awake
        # but momentarily quiet) stays unknown rather than guess a value.
        status = self.condition.get("vehicleStatus")
        status = status if isinstance(status, dict) else {}
        if status.get("status") == 2 and status.get("powerStatus") == 0:
            return 0.0
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        raw = self._raw()
        return {
            "fan_rating": raw.get("airConditioningHairRatings"),
            "air_direction": raw.get("airConditioningHairDirection"),
        }


class DeepalChargingPowerSensor(DeepalEntity, SensorEntity):
    """Power going into the traction battery, from the S07's live MQTT signals.

    ``totalVoltage`` x ``totalCurrent`` (the pack voltage and current; the
    current is negative while charging). Checked 2026-12-11 on an AU S07:
    363.2 V x -27.4 A = 9.95 kW while the wall charger read 10.4 kW, the
    difference being onboard charger losses. REST's ``dcChargeCurrent`` is the
    same battery current, not a DC charger.

    Shows 0 when the car reports no charging gun connected, so a last push
    from a charging session can't leave a stale value once unplugged, and 0
    while driving: the pack is discharging then, and regenerative braking
    (seen at -98.9 A, which would read as 37 kW) is not charging. The signed
    pack power is in the attributes.
    """

    _attr_translation_key = "charging_power"
    _attr_name = "Charging power"
    _attr_icon = "mdi:flash"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "charging_power")

    def _readings(self) -> tuple[float | None, float | None]:
        raw = self.condition.get("rawMqtt")
        raw = raw if isinstance(raw, dict) else {}
        return _number(raw.get("totalVoltage")), _number(raw.get("totalCurrent"))

    def _plugged_in(self) -> bool | None:
        return _plugged_in(self.condition)

    @property
    def native_value(self) -> float | None:
        # 0 rather than unknown whenever the car says it isn't charging: the
        # live current stops arriving once it sleeps.
        if self._plugged_in() is False or self._moving() or self._not_charging():
            return 0.0
        voltage, current = self._readings()
        if voltage is None or current is None:
            return None
        return round(max(-voltage * current, 0.0))

    def _not_charging(self) -> bool:
        status = _path_value(self.condition, ("charge", "chargeStatus"))
        return status is not None and status != 6

    def _moving(self) -> bool:
        """Regenerative braking also pushes current into the pack: never count it."""
        status = self.condition.get("vehicleStatus")
        speed = _number(status.get("speed")) if isinstance(status, dict) else None
        return speed is not None and speed > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        voltage, current = self._readings()
        raw = self.condition.get("rawMqtt")
        raw = raw if isinstance(raw, dict) else {}
        charge = self.condition.get("charge")
        charge = charge if isinstance(charge, dict) else {}
        return {
            "battery_voltage": voltage,
            "battery_current": current,
            # Watts, positive into the battery, negative out of it (driving).
            "battery_power": None if voltage is None or current is None else round(-voltage * current),
            "ac_charge_current": _number(charge.get("acChargeCurrent")),
            "ac_input_current": _number(raw.get("obcChrgInpAcI")),
            "plugged_in": self._plugged_in(),
        }


class DeepalBatteryPowerSensor(DeepalEntity, SensorEntity):
    """Power in or out of the traction battery, from the S07's live pack readings.

    ``totalVoltage`` x ``totalCurrent``: positive while the battery is
    supplying power (driving, or the car just being on), negative while power
    goes in (regenerative braking or charging). On an AU S07 drive it ran from
    about +43 kW to -46 kW at 374 V. Reads 0 once the car is parked, off and
    not charging, when the live readings stop arriving.
    """

    _attr_translation_key = "battery_power"
    _attr_name = "Battery power"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "battery_power")

    @property
    def native_value(self) -> float | None:
        raw = self.condition.get("rawMqtt")
        raw = raw if isinstance(raw, dict) else {}
        voltage, current = _number(raw.get("totalVoltage")), _number(raw.get("totalCurrent"))
        if voltage is not None and current is not None:
            return round(voltage * current / 1000, 2)
        status = self.condition.get("vehicleStatus")
        status = status if isinstance(status, dict) else {}
        charging = _path_value(self.condition, ("charge", "chargeStatus")) == 6
        if status.get("status") == 2 and status.get("powerStatus") == 0 and not charging:
            return 0.0
        return None


class DeepalSdaDataSensor(DeepalEntity, SensorEntity):
    """E07 signals no entity reads yet, one flat attribute per signal.

    The state is how many such signals the car reported. The attributes change
    with every report and can be large, so they are kept out of the recorder
    (they show live but are not written to the database history). Enabled by
    default while E07 support is this early-stage - revisit once it's
    confirmed working and more owners are running this normally.
    """

    _attr_translation_key = "sda_data"
    _attr_name = "SDA data"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # A unit keeps the changing count out of the device's Activity log
    # (the logbook skips sensors with one).
    _attr_native_unit_of_measurement = "signals"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "sda_data")

    @property
    def _signals(self) -> dict[str, Any]:
        return sda_unmapped_attributes(self.condition.get("rawSda"))

    @property
    def native_value(self) -> int | None:
        if not isinstance(self.condition.get("rawSda"), dict):
            return None
        return len(self._signals)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._signals


class DeepalMqttDataSensor(DeepalEntity, SensorEntity):
    """S05 (or S07 live MQTT) signals no entity reads yet, one flat attribute per signal.

    Same idea as ``DeepalSdaDataSensor`` for the E07, for the S05's MQTT
    signals instead. The state is how many such signals the car reported. The
    attributes change with every report and can be large, so they are kept
    out of the recorder (they show live but are not written to the database
    history). Enabled by default while S05 support is this early-stage -
    revisit once it's confirmed working and more owners are running this
    normally.
    """

    _attr_translation_key = "mqtt_data"
    _attr_name = "MQTT data"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # A unit keeps the changing count out of the device's Activity log
    # (the logbook skips sensors with one).
    _attr_native_unit_of_measurement = "signals"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({MATCH_ALL})
    _tlv = False

    def __init__(self, coordinator: DeepalDataUpdateCoordinator, *, tlv: bool = False) -> None:
        super().__init__(coordinator, "mqtt_data")
        self._tlv = tlv

    @property
    def _signals(self) -> dict[str, Any]:
        raw = self.condition.get("rawMqtt")
        return tlv_unmapped_attributes(raw) if self._tlv else mqtt_unmapped_attributes(raw)

    @property
    def native_value(self) -> int | None:
        if not isinstance(self.condition.get("rawMqtt"), dict):
            return None
        return len(self._signals)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._signals


class DeepalSdaDataSensorRecorded(DeepalSdaDataSensor):
    """SDA data sensor whose attributes are kept in history (API logging on)."""

    _unrecorded_attributes = frozenset()


class DeepalMqttDataSensorRecorded(DeepalMqttDataSensor):
    """MQTT data sensor whose attributes are kept in history (API logging on)."""

    _unrecorded_attributes = frozenset()


def _steering_wheel_heater_state(data: dict[str, Any]) -> str | None:
    vehicle_status = data.get("vehicleStatus") or {}
    heater_on = vehicle_status.get("steeringWheelHeater")
    level = vehicle_status.get("steeringWheelHeaterLevel")
    if heater_on is None and level is None:
        return None
    if not heater_on:
        return "Off"
    if level is None:
        return "On"  # the S05 and S07 only say on or off
    if level == 0:
        return "Off"
    if level == 1:
        return "Low"
    if level == 2:
        return "Medium"
    if level == 3:
        return "High"
    return None


def _cabin_climate_mode_state(data: dict[str, Any]) -> str | None:
    ac_status = (data.get("hvac") or {}).get("acStatus")
    if ac_status is None:
        return None
    return "off" if ac_status == 0 else "heat_cool"
