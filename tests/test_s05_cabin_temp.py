"""The S05's 87.5 C cabin temperature means it has no reading."""

from __future__ import annotations

import asyncio

from custom_components.deepal.api import DeepalClient, _mqtt_condition_from_params
from custom_components.deepal.last_values import fill


def test_mqtt_placeholder_is_unknown():
    for raw in (87.5, "87.5"):
        hvac = _mqtt_condition_from_params({"vehicleTemperature": raw, "innerHumidity": 815})["hvac"]
        assert hvac["insideTemp"] is None
        assert hvac["insideHumidity"] is None


def test_mqtt_real_temperature_is_kept():
    assert _mqtt_condition_from_params({"vehicleTemperature": 24.5})["hvac"]["insideTemp"] == 245


def _rest_hvac(absolute: bool, inside: int):
    client = object.__new__(DeepalClient)
    client.absolute_humidity = absolute

    async def _post(path, payload):
        return {"hvac": {"insideTemp": inside, "insideHumidity": 111}}

    client._post = _post
    return asyncio.run(client.condition("1"))["hvac"]


def test_rest_placeholder_is_unknown_on_the_s05_only():
    assert _rest_hvac(True, 875)["insideTemp"] is None
    assert _rest_hvac(True, 245)["insideTemp"] == 245
    assert _rest_hvac(False, 875)["insideTemp"] == 875


def test_a_saved_placeholder_is_not_restored():
    restored = {"hvac.insideTemp": 875}
    assert fill({"hvac": {"insideTemp": None}}, restored) == {"hvac": {"insideTemp": None}}
    assert restored == {}
