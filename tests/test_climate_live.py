"""S07 climate follows the live fan, and climate commands wait for the state.

Seen on an AU S07 (2026-12-11): the fan ramped up within 4 s of "on" and read 0
one second after "off", while REST kept the old acStatus."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal import climate
from tests.test_s05_mqtt_climate_seat_steering import _FakeCoordinator
from tests.test_s07_live_mqtt import make_coordinator


def _rest(ac_status):
    return {"lastUpdatedAt": "1", "hvac": {"acStatus": ac_status}}


def _fan(level):
    return {"rawMqtt": {"frontReqWindLevel": level}}


def _started(ac_status):
    coordinator, captured = make_coordinator()
    coordinator.data = {**coordinator.data, "condition": _rest(ac_status)}
    return coordinator, captured


def test_a_push_with_the_fan_running_shows_climate_on_at_once():
    coordinator, captured = _started(0)
    coordinator._on_live_condition(_fan(1))
    assert captured["condition"]["hvac"]["acStatus"] == 1


def test_the_fan_stopping_shows_off_even_while_rest_still_says_on():
    coordinator, captured = _started(1)
    coordinator._on_live_condition(_fan(6))
    coordinator._on_live_condition(_fan(0))
    assert captured["condition"]["hvac"]["acStatus"] == 0
    assert coordinator._merge_live_into_rest(_rest(1))["hvac"]["acStatus"] == 0
    coordinator._live_overlay_at_ms = 0  # pushes stop: the old REST value must not come back
    assert coordinator._merge_live_into_rest(_rest(1))["hvac"]["acStatus"] == 0
    coordinator._on_live_condition(_fan(3))
    assert captured["condition"]["hvac"]["acStatus"] == 1


def test_a_fan_that_was_never_running_does_not_override_rest():
    coordinator, captured = _started(1)
    coordinator._on_live_condition(_fan(0))
    assert captured["condition"]["hvac"]["acStatus"] == 1


def test_turning_on_without_live_data_forgets_that_the_fan_stopped():
    coordinator, _ = _started(1)
    coordinator._on_live_condition(_fan(6))
    coordinator._on_live_condition(_fan(0))
    coordinator.note_climate_on_requested()
    assert coordinator._live_fan_stopped  # fresh pushes will show the fan starting
    coordinator._live_overlay_at_ms = 0
    coordinator.note_climate_on_requested()
    assert not coordinator._live_fan_stopped


@pytest.mark.parametrize(("method", "wanted"), [("async_turn_on", 1), ("async_turn_off", 0)])
def test_climate_commands_wait_for_the_wanted_state(method, wanted):
    coordinator = _FakeCoordinator(condition={"hvac": {"acStatus": 1 - wanted}})
    entity = climate.DeepalClimate(coordinator)
    entity.coordinator = coordinator
    seen = {}

    async def execute(send, *, is_done=None, **kwargs):
        seen["is_done"] = is_done

    entity.async_execute_command = execute
    asyncio.run(getattr(entity, method)())

    assert seen["is_done"]() is False
    coordinator.data = {"condition": {"hvac": {"acStatus": wanted}}}
    assert seen["is_done"]() is True


@pytest.mark.parametrize(("live", "rest"), [(1, 0), (2, 1)])
def test_live_steering_wheel_heating_uses_the_rest_values(live, rest):
    from custom_components.deepal.api import _tlv_condition_overlay

    overlay = _tlv_condition_overlay({"steeringWheelHeating": live})
    assert overlay["vehicleStatus"]["steeringWheelHeater"] == rest


@pytest.mark.parametrize("live", [None, 0, 3, 6])
def test_other_steering_wheel_values_are_left_to_rest(live):
    from custom_components.deepal.api import _tlv_condition_overlay

    params = {} if live is None else {"steeringWheelHeating": live}
    assert "steeringWheelHeater" not in _tlv_condition_overlay(params).get("vehicleStatus", {})
