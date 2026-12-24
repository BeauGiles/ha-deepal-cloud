"""S07 front doors and windows: the right side of the car, and glass that dips as a door opens."""

from __future__ import annotations

import types

import pytest

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import _tlv_condition_overlay, merge_condition, place_front_doors_and_windows

DRIVER, PASSENGER = "driver", "passenger"


def _params(driver_door=0, passenger_door=0, driver_window=0, passenger_window=0):
    return {
        "driverDoor": driver_door,
        "passengerDoor": passenger_door,
        "leftRearDoor": 0,
        "rightRearDoor": 0,
        "leftAnteriorWindowDegree": driver_window,
        "rightAnteriorWindowDegree": passenger_window,
        "leftRearWindowDegree": 0,
        "rightRearWindowDegree": 0,
    }


@pytest.mark.parametrize(
    ("side", "front"), [("RHD", [0, 1]), ("LHD", [1, 0]), (None, [1, 0])]
)
def test_live_and_poll_agree_on_the_driver_side(side, front):
    live = _tlv_condition_overlay(_params(driver_door=1, driver_window=10), side)
    # What REST sent for the same moment on an AU S07 (2026-12-22).
    rest = place_front_doors_and_windows(
        {"door": {"doors": [1, 0, 0, 0], "trunk": 0}, "window": {"windows": [1, 0, 0, 0], "openDegree": [10, 0, 0, 0]}}, side
    )
    assert live["door"]["doors"] == rest["door"]["doors"] == [*front, 0, 0]
    assert live["window"]["windows"] == rest["window"]["windows"] == [*front, 0, 0]
    assert live["window"]["openDegree"] == rest["window"]["openDegree"] == [10 * n for n in front] + [0, 0]
    assert rest["door"]["trunk"] == 0


def test_rear_doors_stay_put_and_the_input_is_not_changed():
    condition = {"door": {"doors": [1, 0, 1, 0]}, "window": {"windows": [0, 0, 0, 1]}}
    placed = place_front_doors_and_windows(condition, "RHD")
    assert placed == {"door": {"doors": [0, 1, 1, 0]}, "window": {"windows": [0, 0, 0, 1]}}
    assert condition["door"]["doors"] == [1, 0, 1, 0]


@pytest.mark.parametrize("condition", [{}, {"door": None, "window": None}, {"door": {}, "window": {"windows": []}}])
def test_missing_readings_are_left_alone(condition):
    assert place_front_doors_and_windows(condition, "RHD") == condition


class TestWindowDipsWithItsDoor:
    @pytest.fixture
    def car(self, monkeypatch):
        clock = types.SimpleNamespace(now=1000.0)
        monkeypatch.setattr(coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: clock.now))
        coordinator = object.__new__(coordinator_module.DeepalDataUpdateCoordinator)
        coordinator._door_shut_at = {}
        coordinator.data = None

        def push(at, **values):
            clock.now = 1000.0 + at
            condition = _tlv_condition_overlay(_params(**values), "RHD")
            condition = coordinator._hold_windows_at_open_doors(condition)
            coordinator.data = {"condition": merge_condition({}, condition)}
            return condition["window"]["openDegree"][:2]  # [front left, front right]

        return push

    def test_the_recorded_door_opening_never_opens_the_window(self, car):
        # AU S07, 2026-12-23 06:29:12 to 06:29:26.
        assert car(0) == [0, 0]
        assert car(10, driver_door=1) == [0, 0]
        assert car(11, driver_door=1, driver_window=10) == [0, 0]
        assert car(24, driver_window=10) == [0, 0]
        assert car(24.3) == [0, 0]
        assert car(24.6, driver_window=100) == [0, 0]
        assert car(24.9) == [0, 0]

    def test_the_other_window_still_updates(self, car):
        car(0)
        assert car(1, driver_door=1, driver_window=10, passenger_window=40) == [40, 0]

    def test_a_window_left_open_shows_once_the_door_has_been_shut(self, car):
        car(0)
        car(1, driver_door=1, driver_window=100)
        assert car(20, driver_window=100) == [0, 0]
        assert car(36, driver_window=100) == [0, 100]

    def test_an_open_window_stays_open_while_its_door_opens(self, car):
        car(0, driver_window=50)
        assert car(1, driver_door=1, driver_window=0) == [0, 50]
        assert car(30, driver_window=0) == [0, 50]
        assert car(46, driver_window=0) == [0, 0]

    def test_opening_a_window_with_the_doors_shut_shows_at_once(self, car):
        car(0)
        assert car(1, driver_window=20) == [0, 20]
