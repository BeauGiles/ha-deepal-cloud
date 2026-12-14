"""A parked S07 reports seat heat/vent -1 (no reading); it must not read "on".

The car sends heatStatus / ventStatus -1 for every seat between wakes. A forced
refresh reads the real value (0 when the seats are off). Two layers handle it:

* ``add_seat_roles`` scrubs a negative gear to None, so a lone -1 reads unknown,
  never "on" (-1 is not 0) and never level -1.
* ``DeepalDataUpdateCoordinator._hold_seat_gears`` keeps the last real gear, so a
  -1 poll after a good reading holds the real value instead of dropping to
  unknown, the same as the all-zero tyre-pressure hold.
"""

from __future__ import annotations

from custom_components.deepal.api import add_seat_roles
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator


def _coordinator() -> DeepalDataUpdateCoordinator:
    coordinator = object.__new__(DeepalDataUpdateCoordinator)
    coordinator._last_seat_gears = None
    return coordinator


class TestScrub:
    def test_negative_gear_becomes_none(self):
        condition = {"seat": {"leftFront": {"heatStatus": -1, "ventStatus": -1}}}
        seat = add_seat_roles(condition, "RHD")["seat"]
        assert seat["leftFront"]["heatStatus"] is None
        assert seat["leftFront"]["ventStatus"] is None

    def test_zero_and_positive_gears_pass_through(self):
        condition = {"seat": {"leftFront": {"heatStatus": 0, "ventStatus": 2}}}
        seat = add_seat_roles(condition, "RHD")["seat"]
        assert seat["leftFront"]["heatStatus"] == 0
        assert seat["leftFront"]["ventStatus"] == 2

    def test_driver_alias_is_scrubbed_too(self):
        # RHD: the driver is the right-front seat.
        condition = {"seat": {"rightFront": {"heatStatus": -1, "ventStatus": 1}}}
        seat = add_seat_roles(condition, "RHD")["seat"]
        assert seat["driver"]["heatStatus"] is None
        assert seat["driver"]["ventStatus"] == 1


class TestHold:
    def test_minus_one_holds_the_last_real_gear(self):
        coordinator = _coordinator()
        first = coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": 0, "ventStatus": 0}}})
        assert first["seat"]["leftFront"]["heatStatus"] == 0
        held = coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": -1, "ventStatus": -1}}})
        assert held["seat"]["leftFront"]["heatStatus"] == 0
        assert held["seat"]["leftFront"]["ventStatus"] == 0

    def test_real_gear_updates_what_is_held(self):
        coordinator = _coordinator()
        coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": 0}}})
        coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": 2}}})
        held = coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": -1}}})
        assert held["seat"]["leftFront"]["heatStatus"] == 2

    def test_minus_one_with_no_history_is_left_for_the_scrub(self):
        coordinator = _coordinator()
        held = coordinator._hold_seat_gears({"seat": {"leftFront": {"heatStatus": -1, "ventStatus": -1}}})
        # Nothing real seen yet, so the -1 stays; add_seat_roles then scrubs it.
        assert held["seat"]["leftFront"]["heatStatus"] == -1
        seat = add_seat_roles(held, "RHD")["seat"]
        assert seat["leftFront"]["heatStatus"] is None

    def test_each_seat_held_independently(self):
        coordinator = _coordinator()
        coordinator._hold_seat_gears(
            {"seat": {"leftFront": {"heatStatus": 3}, "rightFront": {"heatStatus": 0}}}
        )
        held = coordinator._hold_seat_gears(
            {"seat": {"leftFront": {"heatStatus": -1}, "rightFront": {"heatStatus": -1}}}
        )
        assert held["seat"]["leftFront"]["heatStatus"] == 3
        assert held["seat"]["rightFront"]["heatStatus"] == 0

    def test_no_seat_block_is_passed_through(self):
        coordinator = _coordinator()
        assert coordinator._hold_seat_gears({"charge": {}}) == {"charge": {}}
