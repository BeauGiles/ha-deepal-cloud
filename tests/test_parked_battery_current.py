"""Battery power and current go to 0 when a parked S07 stops sending the current.

The pattern seen on an AU S07 on 2026-12-29: 75 signals with the current while
on, then 54 signals with the voltage alone once switched off, while the poll
kept repeating the last current.
"""

import asyncio

import pytest

from custom_components.deepal.api import _mqtt_publish_packet, _tlv_condition_overlay
from custom_components.deepal.sensor import DeepalBatteryPowerSensor
from tests.test_s05_live_mqtt import CONNACK_OK, SUBACK, FakeReader, FakeWriter, patch_connection
from tests.test_s07_live_mqtt import TLV_CONFIG, make_coordinator, make_stream_client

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


def _stream(monkeypatch, coordinator, captured, *reports):
    """Send reports through one live session, which merges each into the ones before it."""
    packets = [
        _mqtt_publish_packet(
            "$vdp/car-did/properties/report",
            {"r": f"c{number}", "e": 0, "z": "unzip", "sers": [{"service_code": "car_condition", "params": report}]},
        )
        for number, report in enumerate(reports)
    ]
    patch_connection(monkeypatch, FakeReader([CONNACK_OK, SUBACK, *packets]), FakeWriter())
    seen = []

    def on_condition(condition):
        coordinator._on_live_condition(condition)
        seen.append((_power(captured["condition"]), captured["condition"]["charge"]["dcChargeCurrent"]))

    asyncio.run(make_stream_client()._mqtt_read_condition_stream(TLV_CONFIG, "token", on_condition, 0.05, tlv=True))
    return seen


def test_both_go_to_zero_within_one_live_session(car, monkeypatch):
    # AU S07, 2026-12-29: 1.14 kW stayed for 21 minutes, as the session kept the drive's current.
    coordinator, captured = car
    seen = _stream(monkeypatch, coordinator, captured, ON, {"powerStatusFeedBack": 0}, OFF, {"positionLamp": 0}, OFF)
    assert seen == [(1.11, 3.0), (1.11, 3.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)]


def test_the_next_drive_in_the_same_session_shows_again(car, monkeypatch):
    coordinator, captured = car
    assert _stream(monkeypatch, coordinator, captured, ON, OFF, ON) == [(1.11, 3.0), (0.0, 0.0), (1.11, 3.0)]


def test_a_plugged_in_car_keeps_the_current_within_one_live_session(car, monkeypatch):
    coordinator, captured = car
    plugged = {**OFF, "acChargeGunConnectionState": 1}
    seen = _stream(monkeypatch, coordinator, captured, {**plugged, "totalCurrent": -27.4, "battDCChrgInCurr": -27.4}, plugged)
    assert seen == [(-10.16, -27.4), (-10.16, -27.4)]


# AU S07, 2026-12-30: the full push at the end of an AC charge said "complete"
# with no current from the charger, yet still carried the charge's last battery
# current. The poll repeated it, and Battery power read -5.8 kW for 83 seconds.
CHARGING = {
    "acChargeGunConnectionState": 1,
    "dcDhargeGunConnectionState": 0,
    "batteryChargeStatus": 1,
    "obcChrgInpAcI": 26.8,
    "battACChrgInCurr": 26.8,
    "totalCurrent": -14.8,
    "battDCChrgInCurr": -14.8,
    "totalVoltage": 401.0,
    "powerStatusFeedBack": 0,
    "carStatus": 2,
}
COMPLETE = {
    **CHARGING,
    "batteryChargeStatus": 2,
    "obcChrgInpAcI": 0.0,
    "battACChrgInCurr": 0.0,
    "totalCurrent": -14.5,
    "battDCChrgInCurr": -14.5,
    "totalVoltage": 401.2,
}
VOLTAGE_ONLY = {"totalVoltage": 400.6, "powerStatusFeedBack": 0, "carStatus": 2}


@pytest.fixture
def charging_car():
    rest = {**REST, "charge": {"chargeStatus": 6, "chargeConStatus": 3, "dcChargeCurrent": -14.8}}
    return make_coordinator(condition=rest)


@pytest.mark.parametrize("flag", [0, 2, 3, 4])
def test_the_charge_current_goes_to_zero_when_the_charge_stops(charging_car, flag):
    coordinator, captured = charging_car
    _push(coordinator, CHARGING)
    assert _power(captured["condition"]) == pytest.approx(-5.93)
    _push(coordinator, {**COMPLETE, "batteryChargeStatus": flag})
    assert captured["condition"]["charge"]["dcChargeCurrent"] == 0
    assert _power(captured["condition"]) == 0


def test_a_poll_does_not_bring_the_charge_current_back(charging_car):
    coordinator, _ = charging_car
    _push(coordinator, CHARGING)
    _push(coordinator, COMPLETE)
    for _ in range(2):
        merged = _poll(coordinator, -14.5)
        assert merged["charge"]["dcChargeCurrent"] == 0
        assert _power(merged) == 0


def test_the_end_of_a_charge_within_one_live_session(charging_car, monkeypatch):
    coordinator, captured = charging_car
    coordinator.hass = None
    monkeypatch.setattr("custom_components.deepal.coordinator.async_call_later", lambda *_: lambda: None)
    cable_blip = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0}
    seen = _stream(
        monkeypatch,
        coordinator,
        captured,
        CHARGING,
        {"batteryChargeStatus": 2},
        COMPLETE,
        VOLTAGE_ONLY,
        {"batteryChargeStatus": 0},
        cable_blip,
        {"acChargeGunConnectionState": 1},
    )
    assert seen == [(-5.93, -14.8)] * 2 + [(0.0, 0.0)] * 5


@pytest.mark.parametrize(
    "changes",
    [
        {"batteryChargeStatus": 1},
        {"obcChrgInpAcI": 2.3},
        {"dcDhargeGunConnectionState": 1},
        {"powerStatusFeedBack": 2},
        {"totalCurrent": 0.4},
    ],
)
def test_a_current_that_can_be_real_is_kept(charging_car, changes):
    coordinator, captured = charging_car
    sent = {**COMPLETE, **changes}
    _push(coordinator, sent)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == sent["totalCurrent"]


def test_the_next_charge_shows_straight_away(charging_car):
    # Charging itself waits 30 seconds, but the current doesn't.
    coordinator, captured = charging_car
    _push(coordinator, COMPLETE)
    _push(coordinator, CHARGING)
    assert captured["condition"]["charge"]["dcChargeCurrent"] == -14.8
