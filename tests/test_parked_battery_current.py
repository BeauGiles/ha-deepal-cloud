"""Battery power and current go to 0 when a parked S07 stops sending the current.

The pattern seen on an AU S07 on 2026-12-29: 75 signals with the current while
on, then 54 signals with the voltage alone once switched off, while the poll
kept repeating the last current.
"""

import pytest

from custom_components.deepal.api import _tlv_condition_overlay
from custom_components.deepal.sensor import DeepalBatteryPowerSensor
from tests.test_s07_live_mqtt import make_coordinator

GUNS_OUT = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0}
ON = {**GUNS_OUT, "totalVoltage": 370.7, "totalCurrent": 3.0, "battDCChrgInCurr": 3.0, "powerStatusFeedBack": 2, "carStatus": 1}
OFF = {**GUNS_OUT, "totalVoltage": 370.8, "powerStatusFeedBack": 0, "carStatus": 2}
REST = {
    "lastUpdatedAt": "1",
    "vehicleStatus": {"status": 2, "powerStatus": 0},
    "charge": {"chargeStatus": 1, "dcChargeCurrent": 3.0},
}


def _push(coordinator, signals):
    coordinator._on_live_condition(_tlv_condition_overlay(signals))


def _poll(coordinator, current):
    rest = {**REST, "lastUpdatedAt": "9999999999999", "charge": {**REST["charge"], "dcChargeCurrent": current}}
    return coordinator._merge_live_into_rest(rest)


def _power(condition):
    sensor = object.__new__(DeepalBatteryPowerSensor)
    sensor.coordinator = type("C", (), {"data": {"condition": condition}})()
    return sensor.native_value


@pytest.fixture
def car():
    return make_coordinator(condition=dict(REST))


def test_both_go_to_zero_when_the_current_stops(car):
    coordinator, captured = car
    _push(coordinator, ON)
    assert _power(captured["condition"]) == pytest.approx(1.11)
    _push(coordinator, OFF)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 0
    assert _power(captured["condition"]) == 0


def test_the_last_poll_does_not_bring_an_older_current_back(car):
    # The coordinator's data keeps the raw signals from the last poll during the drive.
    coordinator, captured = car
    _push(coordinator, {**ON, "totalCurrent": -5.0})
    coordinator.data = {**coordinator.data, "condition": _poll(coordinator, -5.0)}
    _push(coordinator, ON)
    _push(coordinator, OFF)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 0
    assert _power(captured["condition"]) == 0


def test_a_newer_poll_does_not_bring_the_old_current_back(car):
    coordinator, _ = car
    _push(coordinator, ON)
    _push(coordinator, OFF)
    for _ in range(2):
        merged = _poll(coordinator, 3.0)
        assert merged["charge"]["dcChargeCurrent"] == 0
        assert _power(merged) == 0


def test_a_poll_with_a_new_current_wins(car):
    coordinator, _ = car
    _push(coordinator, ON)
    _push(coordinator, OFF)
    _poll(coordinator, 3.0)
    assert _poll(coordinator, -27.4)["charge"]["dcChargeCurrent"] == -27.4


def test_a_current_sent_while_off_is_used(car):
    coordinator, captured = car
    _push(coordinator, ON)
    _push(coordinator, {**OFF, "totalCurrent": 0.6})
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 0.6
    assert _power(captured["condition"]) == pytest.approx(0.22)


def test_the_next_drive_shows_again(car):
    coordinator, captured = car
    _push(coordinator, ON)
    _push(coordinator, OFF)
    _push(coordinator, {**ON, "totalCurrent": 50.0})
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 50
    assert _poll(coordinator, 49.0)["charge"]["dcChargeCurrent"] == 49


@pytest.mark.parametrize("push", [{"powerStatusFeedBack": 0}, {"totalVoltage": 370.8, "powerStatusFeedBack": 2}])
def test_small_pushes_and_a_car_that_is_on_keep_the_current(car, push):
    coordinator, captured = car
    _push(coordinator, ON)
    _push(coordinator, push)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 3


def test_a_plugged_in_car_keeps_the_current(car):
    coordinator, captured = car
    plugged = {**OFF, "acChargeGunConnectionState": 1}
    _push(coordinator, {**plugged, "totalCurrent": -27.4})
    _push(coordinator, plugged)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == -27.4
