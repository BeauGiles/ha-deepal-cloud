"""Beta 13: live Vehicle status, Cabin fan level, raw signal history while debugging."""

import time
import types

import pytest

from custom_components.deepal import sensor
from custom_components.deepal.api import _tlv_condition_overlay
from tests.test_s07_live_mqtt import make_coordinator

# Live signals from an AU S07 (2026-12-11).
END_OF_DRIVE = {"carStatus": 1, "powerStatusFeedBack": 2, "frontReqWindLevel": 7, "airConditioningHairRatings": 7}
PARKED = {"carStatus": 2, "powerStatusFeedBack": 0, "frontReqWindLevel": 0, "airConditioningHairRatings": 0}
STALE_REST = {"lastUpdatedAt": "9999999999999", "vehicleStatus": {"status": 2, "powerStatus": 0}}


class TestLiveCarStatus:
    @pytest.mark.parametrize(("raw", "status"), [(1, 1), (2, 2), (0, None), (3, None), (None, None)])
    def test_only_vehicle_status_codes_are_used(self, raw, status):
        overlay = _tlv_condition_overlay({"carStatus": raw, "powerStatusFeedBack": 2})
        assert overlay["vehicleStatus"].get("status") == status

    def _coordinator(self, age_s, signals=END_OF_DRIVE):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = _tlv_condition_overlay(signals)
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - age_s * 1000
        return coordinator

    def test_in_use_beats_a_stale_parked_poll_while_pushing(self):
        merged = self._coordinator(30)._merge_live_into_rest(STALE_REST)
        assert merged["vehicleStatus"]["status"] == 1

    def test_the_poll_decides_once_pushes_stop(self):
        merged = self._coordinator(3600)._merge_live_into_rest(STALE_REST)
        assert merged["vehicleStatus"]["status"] == 2

    def test_newer_live_push_applies_directly(self):
        coordinator = self._coordinator(0)
        merged = coordinator._merge_live_into_rest({"lastUpdatedAt": "1", "vehicleStatus": {"status": 2}})
        assert merged["vehicleStatus"]["status"] == 1


def _fan_sensor(raw):
    entity = sensor.DeepalCabinFanSensor.__new__(sensor.DeepalCabinFanSensor)
    entity.coordinator = types.SimpleNamespace(data={"condition": {"rawMqtt": raw}})
    return entity


class TestCabinFanLevel:
    def test_fan_running(self):
        entity = _fan_sensor(END_OF_DRIVE)
        assert entity.native_value == 7
        assert entity.extra_state_attributes["fan_rating"] == 7

    def test_fan_off(self):
        assert _fan_sensor(PARKED).native_value == 0

    def test_no_signal_is_unknown(self):
        assert _fan_sensor({}).native_value is None

    def test_no_live_fan_but_parked_and_off_reports_zero(self):
        # No live push, but a parked powered-off car has its fan off: report 0
        # so history has a flat baseline instead of a gap.
        entity = sensor.DeepalCabinFanSensor.__new__(sensor.DeepalCabinFanSensor)
        entity.coordinator = types.SimpleNamespace(
            data={"condition": {"vehicleStatus": {"status": 2, "powerStatus": 0}}}
        )
        assert entity.native_value == 0

    def test_no_live_fan_and_not_parked_stays_unknown(self):
        entity = sensor.DeepalCabinFanSensor.__new__(sensor.DeepalCabinFanSensor)
        entity.coordinator = types.SimpleNamespace(
            data={"condition": {"vehicleStatus": {"status": 1, "powerStatus": 2}}}
        )
        assert entity.native_value is None

    def test_fan_level_has_no_decimals(self):
        assert sensor.DeepalCabinFanSensor._attr_suggested_display_precision == 0

    def test_fan_level_expires_with_the_other_live_only_values(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"rawMqtt": dict(END_OF_DRIVE)}
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - 3600 * 1000
        coordinator._expire_volatile_live_values()
        raw = coordinator._live_overlay["rawMqtt"]
        assert "frontReqWindLevel" not in raw
        assert "airConditioningHairRatings" not in raw
        assert raw["carStatus"] == 1

    def test_parked_zero_speed_survives_expiry(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"vehicleStatus": {"speed": 0.0}, "rawMqtt": {"vehicleSpeed": 0, "totalVoltage": 400}}
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - 3600 * 1000
        coordinator._expire_volatile_live_values()
        assert coordinator._live_overlay["vehicleStatus"]["speed"] == 0
        assert coordinator._live_overlay["rawMqtt"] == {"vehicleSpeed": 0}

    def test_moving_speed_still_expires(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"vehicleStatus": {"speed": 60.0}, "rawMqtt": {"vehicleSpeed": 60}}
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - 3600 * 1000
        coordinator._expire_volatile_live_values()
        assert "speed" not in coordinator._live_overlay["vehicleStatus"]
        assert coordinator._live_overlay["rawMqtt"] == {}


def test_raw_signal_sensors_record_history_only_while_debugging():
    from homeassistant.const import MATCH_ALL

    assert sensor.DeepalMqttDataSensor._unrecorded_attributes == frozenset({MATCH_ALL})
    assert sensor.DeepalSdaDataSensor._unrecorded_attributes == frozenset({MATCH_ALL})
    assert sensor.DeepalMqttDataSensorRecorded._unrecorded_attributes == frozenset()
    assert sensor.DeepalSdaDataSensorRecorded._unrecorded_attributes == frozenset()
    assert sensor.DeepalLastUpdatedSensor._record_history is False
    assert sensor.DeepalLastUpdatedSensorRecorded._record_history is True


class TestLiveClimateOn:
    REST_OFF = {"lastUpdatedAt": "9999999999999", "vehicleStatus": {"status": 2}, "hvac": {"acStatus": 0}}

    def _coordinator(self, age_s, signals):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = _tlv_condition_overlay(signals)
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - age_s * 1000
        return coordinator

    def test_fan_running_shows_on_over_a_stale_off_poll(self):
        merged = self._coordinator(30, END_OF_DRIVE)._merge_live_into_rest(self.REST_OFF)
        assert merged["hvac"]["acStatus"] == 1

    def test_fan_running_shows_on_when_the_push_is_newer(self):
        rest = {**self.REST_OFF, "lastUpdatedAt": "1"}
        merged = self._coordinator(0, END_OF_DRIVE)._merge_live_into_rest(rest)
        assert merged["hvac"]["acStatus"] == 1

    def test_fan_off_leaves_the_poll_alone(self):
        rest = {**self.REST_OFF, "hvac": {"acStatus": 1}}
        merged = self._coordinator(30, PARKED)._merge_live_into_rest(rest)
        assert merged["hvac"]["acStatus"] == 1

    def test_the_poll_decides_once_pushes_stop(self):
        merged = self._coordinator(3600, END_OF_DRIVE)._merge_live_into_rest(self.REST_OFF)
        assert merged["hvac"]["acStatus"] == 0

    def test_live_air_status_is_not_used(self):
        assert "acStatus" not in _tlv_condition_overlay({"airStatus": 1}).get("hvac", {})
