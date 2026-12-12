"""Beta 23: the location jump filter catches the slip after the parked car sleeps.

The pattern seen on an AU S07 parked at home on 2026-12-12, moved to
made-up coordinates (central Sydney). The car wakes about every
30 minutes; at 00:28 UTC the first fix put it 74 km north (latitude out by
40 arc-minutes, longitude right), twice, three seconds apart, then home again.
Beta 12's filter let it through because 74 km in the 26 minutes since the last
fix looks like 168 km/h.
"""

import types

from custom_components.deepal.device_tracker import DeepalLocationTracker, _is_parked, _JumpFilter

HOME = (-33.8651432, 151.2099105)
SLIP = (-33.1984962, 151.2099995)
HOME_AGAIN = (-33.865138, 151.2098849)
PARKED = {"vehicleStatus": {"status": 2, "powerStatus": 0}}


def _replay(readings, parked=None):
    jumps = _JumpFilter()
    return [jumps.update(fix, at, parked) for fix, at in readings]


def test_the_slip_after_a_long_sleep_is_held_back():
    out = _replay(
        [
            (HOME, "2026-12-12 00:01:57"),
            (SLIP, "2026-12-12 00:28:26"),
            (SLIP, "2026-12-12 00:28:29"),
            (HOME_AGAIN, "2026-12-12 00:28:59"),
        ]
    )
    assert out == [HOME, HOME, HOME, HOME_AGAIN]


def test_the_slip_is_held_back_without_the_parked_flag_too():
    jumps = _JumpFilter()
    jumps.update(HOME, "2026-12-12 00:01:57")
    assert jumps.update(SLIP, "2026-12-12 00:28:26", None) == HOME


def test_a_parked_car_does_not_move_after_a_long_gap():
    jumps = _JumpFilter()
    jumps.update(HOME, "2026-12-12 00:01:57", True)
    elsewhere = (-33.95, 151.40)  # 20 km away, no slip
    assert jumps.update(elsewhere, "2026-12-12 00:28:26", True) == HOME


def test_a_held_place_is_believed_after_a_minute_of_agreeing_readings():
    jumps = _JumpFilter()
    jumps.update(HOME, "2026-12-12 00:01:57", True)
    elsewhere = (-33.95, 151.40)
    assert jumps.update(elsewhere, "2026-12-12 00:28:26", True) == HOME
    assert jumps.update(elsewhere, "2026-12-12 00:28:56", True) == HOME
    assert jumps.update(elsewhere, "2026-12-12 00:29:30", True) == elsewhere


def test_a_drive_the_parked_flag_missed_still_moves_the_tracker():
    jumps = _JumpFilter()
    jumps.update(HOME, "2026-12-12 00:01:57", True)
    first = (-33.95, 151.40)
    second = (-33.95, 151.415)  # 1.4 km on in 30 s
    assert jumps.update(first, "2026-12-12 00:28:26", True) == HOME
    assert jumps.update(second, "2026-12-12 00:28:56", True) == second


def test_a_drive_after_switching_on_is_not_held_back():
    jumps = _JumpFilter()
    jumps.update(HOME, "2026-12-12 00:01:57", True)
    elsewhere = (-33.95, 151.40)
    assert jumps.update(elsewhere, "2026-12-12 00:28:26", False) == elsewhere


def test_is_parked():
    assert _is_parked(PARKED) is True
    assert _is_parked({"vehicleStatus": {"status": 1, "powerStatus": 2}}) is False
    assert _is_parked({"vehicleStatus": {}}) is None
    assert _is_parked({}) is None


def _tracker(condition):
    tracker = DeepalLocationTracker.__new__(DeepalLocationTracker)
    tracker._jumps = _JumpFilter()
    tracker.coordinator = types.SimpleNamespace(data={"condition": condition})
    return tracker


def _geo(lat, lng, gps_time, switch=1):
    return {"locationGeo": {"lat": lat, "lng": lng, "gpsTime": gps_time, "locationSwitch": switch}, **PARKED}


def test_a_wake_with_no_fix_keeps_the_last_position():
    tracker = _tracker(_geo(*HOME, "2026-12-12 00:01:57"))
    assert (tracker.latitude, tracker.longitude) == HOME
    tracker.coordinator.data = {"condition": _geo("", "", "")}
    assert (tracker.latitude, tracker.longitude) == HOME


def test_location_switched_off_still_clears_the_position():
    tracker = _tracker(_geo(*HOME, "2026-12-12 00:01:57"))
    assert tracker.latitude == HOME[0]
    tracker.coordinator.data = {"condition": _geo(*HOME, "2026-12-12 00:02:27", switch=0)}
    assert tracker.latitude is None
