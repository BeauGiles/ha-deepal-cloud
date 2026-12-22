"""0.5.1-beta7 (feature list, humidity, odometer): feature-list refresh and diagnostics, raw humidity, odometer decimals."""

from __future__ import annotations

import asyncio
import types

from custom_components.deepal.api import _mqtt_condition_from_params
from custom_components.deepal.capabilities import REFRESH_AFTER_S, RETRY_AFTER_S, async_refresh_feature_codes
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from custom_components.deepal.sensor import _humidity_attributes


def _coordinator(codes, read_at, answers):
    calls = []

    async def probe(vehicle_id):
        calls.append(vehicle_id)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"confList": answer}

    coordinator = types.SimpleNamespace(
        vehicle_id="1",
        feature_codes=codes,
        feature_codes_read_at=read_at,
        client=types.SimpleNamespace(probe_function_config=probe),
    )
    return coordinator, calls


class TestFeatureListRefresh:
    def test_known_list_is_reread_daily(self):
        coordinator, calls = _coordinator(["ACSW"], 0, [["ACSW", "DoorLock"]])
        asyncio.run(async_refresh_feature_codes(coordinator, REFRESH_AFTER_S - 1))
        assert calls == []
        asyncio.run(async_refresh_feature_codes(coordinator, REFRESH_AFTER_S))
        assert coordinator.feature_codes == ["ACSW", "DoorLock"]

    def test_unknown_list_is_retried_hourly(self):
        coordinator, calls = _coordinator(None, 0, [["ACSW"]])
        asyncio.run(async_refresh_feature_codes(coordinator, RETRY_AFTER_S))
        assert coordinator.feature_codes == ["ACSW"]

    def test_failed_reread_keeps_the_last_good_list(self):
        coordinator, _ = _coordinator(["ACSW"], 0, [RuntimeError("404")])
        asyncio.run(async_refresh_feature_codes(coordinator, REFRESH_AFTER_S))
        assert coordinator.feature_codes == ["ACSW"]
        assert coordinator.feature_codes_read_at == REFRESH_AFTER_S


class TestHumidityAttributes:
    def test_s05_raw_value_and_absolute_reading(self):
        condition = _mqtt_condition_from_params({"innerHumidity": "150", "vehicleTemperature": "25"})
        attributes = _humidity_attributes(condition)
        assert attributes["raw_value"] == 150
        assert attributes["cabin_temperature"] == 25
        assert attributes["absolute_humidity_g_m3"] == 15.0
        # 15.0 g/m3 at 25 C is about 65 % relative humidity.
        assert round(condition["hvac"]["insideHumidity"]) == 65

    def test_no_raw_value_no_attributes(self):
        assert _humidity_attributes({"hvac": {"insideHumidity": 40}}) is None


def _odometer(coordinator, km):
    condition = coordinator._hold_odometer({"vehicleStatus": {"totalMileage": km}})
    return condition["vehicleStatus"]["totalMileage"]


class TestOdometerDecimals:
    def test_rest_whole_km_keeps_the_live_fraction(self):
        coordinator = object.__new__(DeepalDataUpdateCoordinator)
        assert _odometer(coordinator, 18498.4) == 18498.4
        assert _odometer(coordinator, 18498.0) == 18498.4

    def test_new_kilometre_and_higher_readings_pass_through(self):
        coordinator = object.__new__(DeepalDataUpdateCoordinator)
        _odometer(coordinator, 18498.4)
        assert _odometer(coordinator, 18498.6) == 18498.6
        assert _odometer(coordinator, 18499.0) == 18499.0

    def test_a_drop_across_kilometres_is_not_hidden(self):
        coordinator = object.__new__(DeepalDataUpdateCoordinator)
        _odometer(coordinator, 18498.4)
        assert _odometer(coordinator, 18400.0) == 18400.0
