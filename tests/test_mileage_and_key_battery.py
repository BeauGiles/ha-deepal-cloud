"""Yesterday's distance, trip distance and key fob battery are created only when reported."""

from __future__ import annotations

import pytest

from custom_components.deepal.api import _mqtt_condition_from_params
from custom_components.deepal.binary_sensor import BINARY_SENSORS, _binary_supported
from custom_components.deepal.sensor import SENSORS, _sensor_supported

SENSOR = {d.key: d for d in SENSORS}
BINARY = {d.key: d for d in BINARY_SENSORS}


def _data(**params):
    return {"condition": _mqtt_condition_from_params(params)}


def test_reported_values_create_the_sensors():
    data = _data(totalMeterYesterday="42.5", igniteCumulativeMileage="12.3", keyLowPower="0")
    status = data["condition"]["vehicleStatus"]
    assert status["mileageYesterday"] == 42.5
    assert status["tripMileage"] == 12.3
    assert _sensor_supported(SENSOR["mileage_yesterday"])(data)
    assert _sensor_supported(SENSOR["trip_mileage"])(data)
    assert _binary_supported(BINARY["key_battery_low"])(data)
    # A reported 0 means the fob battery is fine: created, and off.
    assert BINARY["key_battery_low"].value_fn(data["condition"]) is False


def test_key_battery_low_is_on_when_flagged():
    data = _data(keyLowPower="1")
    assert BINARY["key_battery_low"].value_fn(data["condition"]) is True


@pytest.mark.parametrize("value", ["", None])
def test_listed_but_empty_is_not_created(value):
    # An AU S07 lists all three fields with "" (2026-12-16 diagnostics).
    data = _data(totalMeterYesterday=value, igniteCumulativeMileage=value, keyLowPower=value)
    assert not _sensor_supported(SENSOR["mileage_yesterday"])(data)
    assert not _sensor_supported(SENSOR["trip_mileage"])(data)
    assert not _binary_supported(BINARY["key_battery_low"])(data)


def test_absent_is_not_created():
    data = _data()
    assert not _sensor_supported(SENSOR["mileage_yesterday"])(data)
    assert not _sensor_supported(SENSOR["trip_mileage"])(data)
    assert not _binary_supported(BINARY["key_battery_low"])(data)
