"""All four tyres at 0 kPa means no reading, not four flat tyres.

Seen on an AU S07 (2026-12-11): every two hours or so, live pushes and the poll
both sent 0.0 for all four with the warning flags clear, for up to 17 minutes."""

from __future__ import annotations

from tests.test_s07_live_mqtt import make_coordinator

WHEELS = ("leftFront", "rightFront", "leftBack", "rightBack")


def _tyres(*pressures):
    return {"tire": {wheel: {"pressure": value} for wheel, value in zip(WHEELS, pressures, strict=True)}}


def _read(condition):
    return [condition["tire"][wheel]["pressure"] for wheel in WHEELS]


def _started():
    coordinator, captured = make_coordinator()
    coordinator.data = {**coordinator.data, "condition": {"lastUpdatedAt": "1", **_tyres(263.0, 271.0, 266.0, 269.0)}}
    return coordinator, captured


def _push(coordinator, captured, condition):
    coordinator._on_live_condition(condition)
    coordinator.data = {**coordinator.data, "condition": captured["condition"]}
    return captured["condition"]


def test_four_zeros_keep_the_last_real_pressures():
    coordinator, captured = _started()
    _push(coordinator, captured, _tyres(263.6, 271.8, 266.3, 269.1))
    assert _read(_push(coordinator, captured, _tyres(0.0, 0.0, 0.0, 0.0))) == [263.6, 271.8, 266.3, 269.1]


def test_four_zeros_from_the_poll_keep_the_last_real_pressures():
    coordinator, captured = _started()
    _push(coordinator, captured, _tyres(263.6, 271.8, 266.3, 269.1))
    coordinator._live_overlay = None
    coordinator._async_set_condition({"lastUpdatedAt": "9999999999999", **_tyres(0.0, 0.0, 0.0, 0.0)})
    assert _read(captured["condition"]) == [263.6, 271.8, 266.3, 269.1]


def test_four_zeros_with_nothing_earlier_show_unknown():
    coordinator, captured = make_coordinator()
    coordinator.data = {**coordinator.data, "condition": {"lastUpdatedAt": "1"}}
    assert _read(_push(coordinator, captured, _tyres(0.0, 0.0, 0.0, 0.0))) == [None] * 4


def test_one_flat_tyre_is_still_reported():
    coordinator, captured = _started()
    assert _read(_push(coordinator, captured, _tyres(0.0, 271.8, 266.3, 269.1))) == [0.0, 271.8, 266.3, 269.1]
