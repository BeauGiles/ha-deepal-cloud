"""The odometer never steps back after a restart."""

import types

from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from custom_components.deepal.sensor import held_odometer


def test_restored_decimal_is_kept_within_the_kilometre():
    assert held_odometer(18540, 18540.7) == 18540.7
    assert held_odometer(18541, 18540.7) == 18541
    assert held_odometer(18540.9, 18540.7) == 18540.9


def test_a_real_drop_or_no_restore_passes_through():
    assert held_odometer(18539, 18540.7) == 18539  # a different kilometre: not ours to hide
    assert held_odometer(18540, None) == 18540
    assert held_odometer(None, 18540.7) is None


def test_seed_starts_the_coordinator_hold():
    coordinator = types.SimpleNamespace()
    DeepalDataUpdateCoordinator.seed_odometer(coordinator, 18540.7)
    condition = {"vehicleStatus": {"totalMileage": 18540}}
    held = DeepalDataUpdateCoordinator._hold_odometer(coordinator, condition)
    assert held["vehicleStatus"]["totalMileage"] == 18540.7
