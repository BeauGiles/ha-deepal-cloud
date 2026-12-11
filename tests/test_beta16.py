"""Beta 16: slower active refresh while parked, live Battery power."""

import types

import pytest

from custom_components.deepal import sensor
from tests.test_s07_live_mqtt import make_coordinator

PARKED = {"vehicleStatus": {"status": 2, "powerStatus": 0}, "charge": {"chargeConStatus": 1, "dcChargeGunConnectStatus": 1, "chargeStatus": 1}}


def _coordinator(condition, *, live=True, configured=300):
    coordinator, _ = make_coordinator(condition=condition)
    coordinator.entry = types.SimpleNamespace(options={"active_refresh_interval": configured})
    coordinator._live_mqtt_task = types.SimpleNamespace(done=lambda: False) if live else None
    return coordinator


class TestParkedRefresh:
    def test_parked_off_and_unplugged_waits_30_minutes(self):
        assert _coordinator(PARKED)._active_refresh_interval() == 1800

    def test_a_longer_setting_is_kept(self):
        assert _coordinator(PARKED, configured=3600)._active_refresh_interval() == 3600

    @pytest.mark.parametrize(
        "change",
        [
            {"vehicleStatus": {"status": 1, "powerStatus": 2}},
            {"vehicleStatus": {"status": 2, "powerStatus": 2}},
            {"charge": {"chargeConStatus": 3, "dcChargeGunConnectStatus": 1, "chargeStatus": 1}},
            {"charge": {"chargeConStatus": 1, "dcChargeGunConnectStatus": 3, "chargeStatus": 1}},
            {"charge": {"chargeConStatus": 1, "dcChargeGunConnectStatus": 1, "chargeStatus": 6}},
            {"charge": {"chargeStatus": 1}},
            {"vehicleStatus": {}},
        ],
    )
    def test_in_use_plugged_in_or_unknown_keeps_the_setting(self, change):
        assert _coordinator({**PARKED, **change})._active_refresh_interval() == 300

    def test_without_the_live_session_the_setting_is_kept(self):
        assert _coordinator(PARKED, live=False)._active_refresh_interval() == 300


def _power(condition):
    entity = sensor.DeepalBatteryPowerSensor.__new__(sensor.DeepalBatteryPowerSensor)
    entity.coordinator = types.SimpleNamespace(data={"condition": condition})
    return entity.native_value


class TestBatteryPower:
    # Readings from an AU S07 drive, 2026-12-11.
    def test_driving_draws_power(self):
        assert _power({"rawMqtt": {"totalVoltage": 373.9, "totalCurrent": 115.6}}) == pytest.approx(43.22, abs=0.01)

    def test_regen_and_charging_are_negative(self):
        assert _power({"rawMqtt": {"totalVoltage": 373.9, "totalCurrent": -124.4}}) < -46
        assert _power({"rawMqtt": {"totalVoltage": 363.2, "totalCurrent": -27.4}}) == pytest.approx(-9.95, abs=0.01)

    def test_parked_with_no_readings_is_zero(self):
        assert _power(PARKED) == 0.0

    def test_no_readings_while_on_or_charging_is_unknown(self):
        assert _power({"vehicleStatus": {"status": 1, "powerStatus": 2}}) is None
        assert _power({**PARKED, "charge": {"chargeStatus": 6}}) is None

    def test_translated_name_and_icon(self):
        import json
        from pathlib import Path

        base = Path(sensor.__file__).parent
        for name in ("strings.json", "translations/en.json"):
            assert json.loads((base / name).read_text())["entity"]["sensor"]["battery_power"]["name"] == "Battery power"
        assert json.loads((base / "icons.json").read_text())["entity"]["sensor"]["battery_power"]["default"] == "mdi:car-battery"
