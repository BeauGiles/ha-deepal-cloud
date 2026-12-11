"""Beta 12: the S07's live plug state, and regen braking is not charging."""

import time
import types

from custom_components.deepal.api import _tlv_condition_overlay
from custom_components.deepal.sensor import DeepalChargingPowerSensor
from tests.test_s07_live_mqtt import make_coordinator

# Live signals from an AU S07 a few minutes after unplugging (2026-12-11).
UNPLUGGED = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0, "chargeStatus": 3, "chargDeltMins": 8191}
CHARGING = {"acChargeGunConnectionState": 1, "chargeStatus": 1, "chargDeltMins": 98}
# What REST still said at the same time: charging, gun in, 89 minutes left.
STALE_REST = {
    "lastUpdatedAt": "9999999999999",
    "charge": {"chargeStatus": 6, "chargeConStatus": 3, "dcChargeGunConnectStatus": 1, "remainChargeTime": 89},
}


class TestLivePlugState:
    def test_both_guns_empty_means_not_charging_with_no_time_left(self):
        charge = _tlv_condition_overlay(UNPLUGGED)["charge"]
        assert charge["chargeConStatus"] == 0
        assert charge["dcChargeGunConnectStatus"] == 0
        assert charge["chargeStatus"] == 1
        assert charge["remainChargeTime"] == 0

    def test_a_connected_gun_leaves_the_charging_status_to_rest(self):
        charge = _tlv_condition_overlay(CHARGING)["charge"]
        assert charge["chargeConStatus"] == 3
        assert charge.get("chargeStatus") is None
        assert charge.get("dcChargeGunConnectStatus") is None
        assert charge["remainChargeTime"] == 98

    def test_a_dc_gun_at_1_marks_only_dc(self):
        charge = _tlv_condition_overlay({"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 1}).get("charge", {})
        assert charge["dcChargeGunConnectStatus"] == 3
        assert charge.get("chargeConStatus") is None
        assert charge.get("chargeStatus") is None

    def test_one_gun_missing_changes_nothing(self):
        charge = _tlv_condition_overlay({"acChargeGunConnectionState": 0, "chargeStatus": 3}).get("charge", {})
        assert charge.get("chargeConStatus") is None
        assert charge.get("chargeStatus") is None

    def test_other_values_change_nothing(self):
        charge = _tlv_condition_overlay({"acChargeGunConnectionState": 2, "dcDhargeGunConnectionState": 2}).get("charge", {})
        assert charge.get("chargeConStatus") is None
        assert charge.get("dcChargeGunConnectStatus") is None


class TestLivePlugStateBeatsStaleRest:
    def _coordinator(self, age_s, overlay=UNPLUGGED):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = _tlv_condition_overlay(overlay)
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - age_s * 1000
        return coordinator

    def _rest(self, **charge):
        return {"lastUpdatedAt": "9999999999999", "charge": {**STALE_REST["charge"], **charge}}

    def test_todays_drive_unplugged_beats_the_stale_poll(self):
        charge = self._coordinator(30)._merge_live_into_rest(self._rest())["charge"]
        assert charge["chargeStatus"] == 1
        assert charge["chargeConStatus"] == 0
        assert charge["dcChargeGunConnectStatus"] == 0
        assert charge["remainChargeTime"] == 0

    def test_a_later_stale_poll_after_the_car_sleeps_stays_unplugged(self):
        coordinator = self._coordinator(30)
        coordinator._merge_live_into_rest(self._rest())
        coordinator._live_overlay_at_ms -= 3600 * 1000  # pushes stopped an hour ago
        charge = coordinator._merge_live_into_rest(self._rest())["charge"]
        assert charge["chargeStatus"] == 1
        assert charge["chargeConStatus"] == 0

    def test_a_real_change_in_rest_wins(self):
        coordinator = self._coordinator(30)
        coordinator._merge_live_into_rest(self._rest())
        coordinator._live_overlay_at_ms -= 3600 * 1000
        # Plugged in again later while the live session was down.
        charge = coordinator._merge_live_into_rest(self._rest(remainChargeTime=240))["charge"]
        assert charge["chargeStatus"] == 6
        assert charge["chargeConStatus"] == 3
        assert charge["remainChargeTime"] == 240

    def test_a_connected_gun_only_holds_while_pushes_are_fresh(self):
        rest = self._rest(chargeConStatus=0, chargeStatus=1)
        assert self._coordinator(30, CHARGING)._merge_live_into_rest(dict(rest))["charge"]["chargeConStatus"] == 3
        assert self._coordinator(600, CHARGING)._merge_live_into_rest(dict(rest))["charge"]["chargeConStatus"] == 0


def _power_sensor(raw, charge, speed=None):
    sensor = object.__new__(DeepalChargingPowerSensor)
    status = {} if speed is None else {"speed": speed}
    sensor.coordinator = types.SimpleNamespace(
        data={"condition": {"rawMqtt": raw, "charge": charge, "vehicleStatus": status}}
    )
    return sensor


class TestRegenIsNotCharging:
    PLUGGED = {"chargeConStatus": 3}

    def test_regen_while_moving_reads_zero(self):
        # 14:39 on the drive: -98.9 A at 40.2 km/h would have read 37 kW.
        sensor = _power_sensor({"totalVoltage": 377.4, "totalCurrent": -98.9}, self.PLUGGED, speed=40.2)
        assert sensor.native_value == 0.0
        assert sensor.extra_state_attributes["battery_power"] > 30

    def test_charging_while_parked_still_reads(self):
        sensor = _power_sensor({"totalVoltage": 363.2, "totalCurrent": -27.4}, self.PLUGGED, speed=0.0)
        assert sensor.native_value == 9.95

    def test_unknown_speed_does_not_block_it(self):
        sensor = _power_sensor({"totalVoltage": 363.2, "totalCurrent": -27.4}, self.PLUGGED)
        assert sensor.native_value == 9.95
