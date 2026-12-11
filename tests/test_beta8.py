"""Beta8: S05 dashboard warning lights and the code rate-limit message."""

from __future__ import annotations

import pytest

from custom_components.deepal import binary_sensor as bs
from custom_components.deepal.api import _mqtt_condition_from_params, drop_stale_warning_lights


def _desc(key):
    return next(d for d in bs.BINARY_SENSORS if d.key == key)


class TestWarningLights:
    def test_bits_are_mapped(self):
        condition = _mqtt_condition_from_params({"brakeLightStatus": 1, "tpmsLightStatus": 0, "powerStatusFeedBack": 2})
        assert condition["warningLights"]["brake"] == 1
        assert condition["warningLights"]["tpms"] == 0

    @pytest.mark.parametrize(("bit", "power", "expected"), [(0, 0, False), (0, 2, False), (1, 2, True), (1, 0, None), (1, 3, None), (1, None, None)])
    def test_lit_only_counts_while_ready(self, bit, power, expected):
        data = {"warningLights": {"brake": bit}, "vehicleStatus": {"powerStatus": power}}
        assert _desc("warning_brake").value_fn(data) is expected

    def test_airbag_reads_the_rest_register(self):
        data = {"vehicleStatus": {"powerStatus": 2, "airBagSysStatus": 0}, "warningLights": {}}
        assert _desc("warning_airbag").value_fn(data) is False
        data["vehicleStatus"]["airBagSysStatus"] = 4
        assert _desc("warning_airbag").value_fn(data) is True

    def test_phev_coolant_light_is_never_created(self):
        phev = {"condition": {"warningLights": {"coolantTemperature": 1}, "fuel": {"levelPercent": 60}}}
        bev = {"condition": {"warningLights": {"coolantTemperature": 0}}}
        supported = bs._binary_supported(_desc("warning_coolant_temperature"))
        assert supported(phev) is False
        assert supported(bev) is True

    def test_created_while_unknown(self):
        asleep = {"condition": {"warningLights": {"brake": 1}, "vehicleStatus": {"powerStatus": 0}}}
        assert bs._binary_supported(_desc("warning_brake"))(asleep) is True

    def test_a_light_must_stay_lit_for_a_minute(self, monkeypatch):
        sensor = object.__new__(bs.DeepalBinarySensor)
        sensor.entity_description = _desc("warning_brake")
        sensor._fault_since = None
        now = [1000.0]
        monkeypatch.setattr(bs.time, "monotonic", lambda: now[0])
        assert sensor._settled(True) is False
        now[0] += 61
        assert sensor._settled(True) is True
        assert sensor._settled(None) is None


class TestStaleBits:
    def test_bits_from_the_wake_self_test_are_dropped_on_ready(self):
        accumulated = {"powerStatusFeedBack": 0, "brakeLightStatus": 1, "absLightStatus": 1, "soc": 80}
        drop_stale_warning_lights(accumulated, {"powerStatusFeedBack": 2, "absLightStatus": 0})
        assert "brakeLightStatus" not in accumulated
        assert accumulated["soc"] == 80

    def test_nothing_is_dropped_while_already_ready(self):
        accumulated = {"powerStatusFeedBack": 2, "brakeLightStatus": 1}
        drop_stale_warning_lights(accumulated, {"powerStatusFeedBack": 2})
        assert accumulated["brakeLightStatus"] == 1


def test_too_many_attempts_is_a_rate_limit():
    from custom_components.deepal.api import RATE_LIMIT_CODES

    assert "CAC_1_1_01_051" in RATE_LIMIT_CODES
