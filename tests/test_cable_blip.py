"""The S07 reports no cable for under a second as the wallbox starts again."""

import pytest

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import _tlv_condition_overlay
from custom_components.deepal.sensor import _charge_status_state, _charging_type
from tests.test_s07_live_mqtt import make_coordinator

CHARGED = {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0, "batteryChargeStatus": 2}
NO_CABLE = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0, "batteryChargeStatus": 0}
REST_COMPLETE = {
    "lastUpdatedAt": "1",
    "vehicleStatus": {"status": 2, "powerStatus": 0},
    "charge": {"chargeStatus": 0, "chargeConStatus": 3, "dcChargeGunConnectStatus": 0, "remainChargeTime": 0},
}


class Timers:
    """Stands in for async_call_later: holds each callback until it's run or cancelled."""

    def __init__(self):
        self.waiting = []

    def __call__(self, _hass, delay, action):
        timer = (delay, action)
        self.waiting.append(timer)
        return lambda: self.waiting.remove(timer)

    def run(self):
        for timer in list(self.waiting):
            self.waiting.remove(timer)
            timer[1](None)


@pytest.fixture
def car(monkeypatch):
    timers = Timers()
    monkeypatch.setattr(coordinator_module, "async_call_later", timers)
    coordinator, captured = make_coordinator(condition=dict(REST_COMPLETE))
    coordinator.hass = None
    publish = coordinator._async_set_live_data

    def set_data(data):
        coordinator.data = data
        publish(data)

    coordinator._async_set_live_data = set_data

    def push(signals):
        coordinator._on_live_condition(_tlv_condition_overlay(signals))
        return captured["condition"]

    push(CHARGED)
    return coordinator, captured, push, timers


def test_a_blip_keeps_the_cable_in(car):
    _, captured, push, timers = car
    during = push(NO_CABLE)
    assert _charging_type(during) == "ac"
    assert _charge_status_state(during) == "Not Charging"
    push(CHARGED)
    assert not timers.waiting
    timers.run()
    assert _charging_type(captured["condition"]) == "ac"
    assert _charge_status_state(captured["condition"]) == "Charge Complete"


def test_a_real_unplug_shows_without_another_push(car):
    coordinator, captured, push, timers = car
    push(NO_CABLE)
    assert [delay for delay, _ in timers.waiting] == [coordinator_module.UNPLUG_SETTLE_SECONDS]
    timers.run()
    charge = captured["condition"]["charge"]
    assert (charge["chargeConStatus"], charge["dcChargeGunConnectStatus"], charge["chargeStatus"]) == (0, 0, 1)
    # A poll that still says plugged in doesn't bring the cable back.
    assert coordinator._merge_live_into_rest(dict(REST_COMPLETE))["charge"]["chargeConStatus"] == 0


def test_more_unplugged_pushes_do_not_restart_the_wait(car):
    _, _, push, timers = car
    push(NO_CABLE)
    push(NO_CABLE)
    push({"soc": 90})
    assert len(timers.waiting) == 1


def test_a_poll_during_the_wait_keeps_the_cable_in(car):
    coordinator, _, push, _ = car
    push(NO_CABLE)
    assert coordinator._merge_live_into_rest(dict(REST_COMPLETE))["charge"]["chargeConStatus"] == 3


def test_charging_stops_at_once(car):
    _, _, push, _ = car
    push({**CHARGED, "batteryChargeStatus": 1})
    assert push(NO_CABLE)["charge"]["chargeStatus"] == 1


def test_a_dc_gun_waits_too(car):
    _, captured, push, timers = car
    push({"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 1, "batteryChargeStatus": 1})
    push(NO_CABLE)
    assert captured["condition"]["charge"]["dcChargeGunConnectStatus"] == 3
    timers.run()
    assert _charging_type(captured["condition"]) == "none"


def test_a_car_already_unplugged_does_not_wait(car):
    _, _, push, timers = car
    push(NO_CABLE)
    timers.run()
    push(NO_CABLE)
    assert not timers.waiting


def test_stopping_the_live_session_cancels_the_wait(car):
    coordinator, _, push, timers = car
    push(NO_CABLE)
    coordinator._stop_waiting_to_unplug()
    assert not timers.waiting


# At its charge limit the S07 also reports charging for moments at a time.
STARTED = {**CHARGED, "batteryChargeStatus": 1}
PAUSED = {**CHARGED, "batteryChargeStatus": 3}


def test_a_charging_blip_never_shows(car):
    _, captured, push, timers = car
    push(PAUSED)
    during = push(STARTED)
    assert during["charge"]["chargeStatus"] == 1
    assert _charge_status_state(during) == "Paused"
    push(CHARGED)
    assert not timers.waiting
    timers.run()
    assert captured["condition"]["charge"]["chargeStatus"] != 6


def test_charging_shows_once_it_lasts(car):
    coordinator, captured, push, timers = car
    push(PAUSED)
    push(STARTED)
    push(STARTED)
    push({"soc": 80})
    assert [delay for delay, _ in timers.waiting] == [coordinator_module.CHARGING_SETTLE_SECONDS]
    timers.run()
    assert captured["condition"]["charge"]["chargeStatus"] == 6
    assert captured["condition"]["rawMqtt"]["batteryChargeStatus"] == 1
    assert coordinator._merge_live_into_rest(dict(REST_COMPLETE))["charge"]["chargeStatus"] == 6
    assert push(STARTED)["charge"]["chargeStatus"] == 6
    assert not timers.waiting


def test_unplugging_or_stopping_cancels_a_charging_wait(car):
    coordinator, _, push, timers = car
    push(STARTED)
    push(NO_CABLE)
    assert [delay for delay, _ in timers.waiting] == [coordinator_module.UNPLUG_SETTLE_SECONDS]
    timers.run()
    push(STARTED)
    coordinator._stop_waiting_to_charge()
    assert not timers.waiting
