"""Beta 22: plugging in clears the "not charging" left by an unplugged push."""

import time

from custom_components.deepal.api import _tlv_condition_overlay
from tests.test_s07_live_mqtt import make_coordinator

UNPLUGGED = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0}
PLUGGED_AC = {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0}
# The poll during the 2026-12-12 charge: charging, AC gun in, 100 minutes left.
REST_CHARGING = {
    "lastUpdatedAt": "1",
    "vehicleStatus": {"status": 2, "powerStatus": 0},
    "charge": {"chargeStatus": 6, "chargeConStatus": 3, "dcChargeGunConnectStatus": 1, "remainChargeTime": 100},
}


def _push(coordinator, signals):
    coordinator._on_live_condition(_tlv_condition_overlay(signals))


def test_plugging_in_clears_the_stale_not_charging():
    coordinator, captured = make_coordinator(condition=dict(REST_CHARGING))
    _push(coordinator, UNPLUGGED)
    assert captured["condition"]["charge"]["chargeStatus"] == 1
    _push(coordinator, PLUGGED_AC)
    charge = captured["condition"]["charge"]
    assert charge["chargeStatus"] == 6
    assert charge["chargeConStatus"] == 3
    assert charge["remainChargeTime"] == 100
    assert "chargeStatus" not in coordinator._live_overlay["charge"]


def test_live_time_left_is_kept_when_plugged_in():
    coordinator, captured = make_coordinator(condition=dict(REST_CHARGING))
    _push(coordinator, UNPLUGGED)
    _push(coordinator, {**PLUGGED_AC, "chargDeltMins": 107})
    assert captured["condition"]["charge"]["remainChargeTime"] == 107


def test_a_push_without_gun_states_changes_nothing():
    coordinator, captured = make_coordinator(condition=dict(REST_CHARGING))
    _push(coordinator, UNPLUGGED)
    _push(coordinator, {"soc": 69})
    assert captured["condition"]["charge"]["chargeStatus"] == 1


def test_unplugging_still_wins_over_a_stale_charging_poll():
    coordinator, captured = make_coordinator(condition=dict(REST_CHARGING))
    coordinator.hass = None
    _push(coordinator, PLUGGED_AC)
    _push(coordinator, UNPLUGGED)
    coordinator._unplug_now(None)  # the wait is over (see test_cable_blip.py)
    charge = captured["condition"]["charge"]
    assert charge["chargeStatus"] == 1
    assert charge["chargeConStatus"] == 0


def test_newer_poll_path_after_plugging_in():
    coordinator, _ = make_coordinator(condition=dict(REST_CHARGING))
    _push(coordinator, UNPLUGGED)
    _push(coordinator, PLUGGED_AC)
    coordinator._live_overlay_at_ms = int(time.time() * 1000) - 30_000
    merged = coordinator._merge_live_into_rest({**REST_CHARGING, "lastUpdatedAt": "9999999999999"})
    assert merged["charge"]["chargeStatus"] == 6
