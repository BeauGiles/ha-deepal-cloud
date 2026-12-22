"""Fixes ported on 2026-12-22 from Sunek0/ha-deepal-alternative v1.10.0 and
manuelem1984/dec_deepal 2.6.0b18-b20 (both MIT)."""

import asyncio
import json

import pytest

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import DeepalClient, _mqtt_condition_from_params, _tlv_condition_overlay
from custom_components.deepal.const import region_for_country
from custom_components.deepal.sensor import _steering_wheel_heater_state
from tests.test_s07_live_mqtt import make_coordinator


class TestS05Humidity:
    @pytest.mark.parametrize(("raw", "cabin", "percent"), [(34, 27, 13), (97, 27, 38), (118, 27, 46), (157, 27, 61), (453, 45, 69)])
    def test_tenths_of_grams_per_cubic_metre(self, raw, cabin, percent):
        hvac = _mqtt_condition_from_params({"innerHumidity": raw, "vehicleTemperature": cabin})["hvac"]
        assert round(hvac["insideHumidity"]) == percent

    @pytest.mark.parametrize("params", [{"innerHumidity": 111}, {"innerHumidity": 0, "vehicleTemperature": 25}, {"innerHumidity": 1500, "vehicleTemperature": 25}])
    def test_unknown_without_a_temperature_or_a_reading(self, params):
        assert _mqtt_condition_from_params(params)["hvac"]["insideHumidity"] is None

    def test_s07_live_stays_a_percentage(self):
        overlay = _tlv_condition_overlay({"innerHumidity": 22, "vehicleTemperature": 27})
        assert overlay["hvac"]["insideHumidity"] == 22

    @pytest.mark.parametrize(("absolute", "expected"), [(True, 48), (False, 11)])
    def test_rest_follows_the_car(self, absolute, expected):
        client = object.__new__(DeepalClient)
        client.absolute_humidity = absolute

        async def post(path, payload):
            return {"hvac": {"insideHumidity": 111, "insideTemp": 250}}

        client._post = post
        assert round(asyncio.run(client.condition("car"))["hvac"]["insideHumidity"]) == expected


class TestS05SeatsAndSteeringWheel:
    @pytest.mark.parametrize(("raw", "level"), [(0, 0), (1, 1), (3, 3), (6, 0), (7, None), (None, None)])
    def test_six_is_off(self, raw, level):
        condition = _mqtt_condition_from_params({"driverSeatHeatStatus": raw, "passengerSeatAirStatus": raw}, "RHD")
        assert condition["seat"]["rightFront"]["heatStatus"] == level
        assert condition["seat"]["leftFront"]["ventStatus"] == level

    @pytest.mark.parametrize(("raw", "state"), [(0, "Off"), (1, "Off"), (2, "On"), (None, None), (7, None)])
    def test_only_two_is_on(self, raw, state):
        assert _steering_wheel_heater_state(_mqtt_condition_from_params({"steeringWheelHeating": raw})) == state

    def test_s07_rest_on_is_not_off(self):
        # REST has no level on the S07, which used to read as Off.
        assert _steering_wheel_heater_state({"vehicleStatus": {"steeringWheelHeater": 1}}) == "On"


def test_latin_america_uses_its_own_ca_host():
    assert region_for_country("MX")["ca_base_url"] == "https://m.mx.changanauto.link"


class FakeStore:
    """Home Assistant's Store, going through JSON like the real one."""

    saved: dict = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return json.loads(self.saved[self.key]) if self.key in self.saved else None

    def async_delay_save(self, data_func, delay):
        self.saved[self.key] = json.dumps(data_func())


class TestUnpluggedSurvivesARestart:
    STALE = {"chargeStatus": 6, "chargeConStatus": 3, "dcChargeGunConnectStatus": 1, "remainChargeTime": 89}
    UNPLUGGED = {"acChargeGunConnectionState": 0, "dcDhargeGunConnectionState": 0}

    def _rest(self, **charge):
        return {"lastUpdatedAt": "1", "vehicleStatus": {"status": 2}, "charge": {**self.STALE, **charge}}

    def _start(self, monkeypatch):
        monkeypatch.setattr(coordinator_module, "Store", FakeStore)
        coordinator, _ = make_coordinator(condition=self._rest())
        coordinator.hass = None
        coordinator.entry = type("Entry", (), {"entry_id": "abc", "data": {}, "options": {}})()
        asyncio.run(coordinator.async_load_saved_unplug())
        return coordinator

    def _unplug_then_restart(self, monkeypatch):
        FakeStore.saved = {}
        coordinator = self._start(monkeypatch)
        coordinator._on_live_condition(_tlv_condition_overlay(self.UNPLUGGED))
        coordinator._merge_live_into_rest(self._rest())
        return self._start(monkeypatch)

    def test_stale_charging_does_not_come_back(self, monkeypatch):
        coordinator = self._unplug_then_restart(monkeypatch)
        for _ in range(2):
            charge = coordinator._merge_live_into_rest(self._rest())["charge"]
            assert charge == {"chargeStatus": 1, "chargeConStatus": 0, "dcChargeGunConnectStatus": 0, "remainChargeTime": 0}

    def test_a_push_without_gun_states_keeps_it(self, monkeypatch):
        coordinator = self._unplug_then_restart(monkeypatch)
        coordinator._on_live_condition(_tlv_condition_overlay({"driverDoor": 1}))
        assert coordinator._merge_live_into_rest(self._rest())["charge"]["chargeStatus"] == 1

    def test_a_real_rest_change_ends_it_for_good(self, monkeypatch):
        coordinator = self._unplug_then_restart(monkeypatch)
        assert coordinator._merge_live_into_rest(self._rest(remainChargeTime=200))["charge"]["chargeStatus"] == 6
        assert coordinator._merge_live_into_rest(self._rest())["charge"]["chargeStatus"] == 6
        assert self._start(monkeypatch)._saved_unplug is None

    def test_plugging_in_live_ends_it(self, monkeypatch):
        coordinator = self._unplug_then_restart(monkeypatch)
        coordinator._on_live_condition(_tlv_condition_overlay({"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0}))
        merged = coordinator._merge_live_into_rest(self._rest())
        assert merged["charge"]["chargeConStatus"] == 3
        assert coordinator._saved_unplug is None

    def test_nothing_saved_changes_nothing(self, monkeypatch):
        FakeStore.saved = {}
        assert self._start(monkeypatch)._merge_live_into_rest(self._rest())["charge"] == self.STALE
