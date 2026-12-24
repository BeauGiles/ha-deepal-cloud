"""Live readings keep their decimals when REST sends the same reading cut short."""

from __future__ import annotations

import pytest

from tests.test_s07_live_mqtt import REST_CONDITION, make_coordinator

LIVE = {"leftFront": 244.394, "rightFront": 254.005, "leftBack": 249.886, "rightBack": 252.632}


def _poll(rest: dict[str, float], live: dict[str, float] | None = None) -> dict:
    """The condition shown after a REST poll newer than the last live push."""
    coordinator, captured = make_coordinator()
    coordinator._live_overlay = {
        "rawMqtt": {"a": 1},
        "tire": {wheel: {"pressure": value, "warning": 0} for wheel, value in (live or LIVE).items()},
    }
    coordinator._live_overlay_at_ms = 1
    tyres = {wheel: {"pressure": value, "warning": 1} for wheel, value in rest.items()}
    coordinator._async_set_condition({**REST_CONDITION, "tire": tyres})
    return captured["condition"]["tire"]


def test_whole_kpa_from_rest_keeps_the_live_decimals():
    tyres = _poll({wheel: float(int(value)) for wheel, value in LIVE.items()})
    assert {wheel: tyre["pressure"] for wheel, tyre in tyres.items()} == LIVE
    assert tyres["leftFront"]["warning"] == 1  # only the pressure is kept


@pytest.mark.parametrize("pressure", [243.0, 245.0, 180.0])
def test_a_real_change_from_rest_wins_for_that_tyre_only(pressure):
    tyres = _poll({**{wheel: float(int(value)) for wheel, value in LIVE.items()}, "leftFront": pressure})
    assert tyres["leftFront"]["pressure"] == pressure
    assert tyres["rightFront"]["pressure"] == LIVE["rightFront"]


def test_a_flat_tyre_is_not_hidden():
    assert _poll({**LIVE, "leftFront": 0.0})["leftFront"]["pressure"] == 0


def test_no_live_reading_uses_rest():
    tyres = _poll({"leftFront": 244.0}, live={"rightFront": 254.005})
    assert tyres["leftFront"]["pressure"] == 244.0


def test_a_whole_odometer_reading_keeps_one_form():
    """18640 (REST) and 18640.0 (live) are the same reading but different states."""
    coordinator, _ = make_coordinator()
    shown = [
        str(coordinator._hold_odometer({"vehicleStatus": {"totalMileage": km}})["vehicleStatus"]["totalMileage"])
        for km in (18640.0, 18640, 18640.0, 18640)
    ]
    assert shown == ["18640.0"] * 4
