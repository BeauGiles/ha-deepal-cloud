"""0.4.7-beta6: the S07 location check in diagnostics compares the live MQTT
position with the REST one without ever including either position."""

from __future__ import annotations

import json

from custom_components.deepal.api import _redact_for_log
from custom_components.deepal.diagnostics import location_check

# Made-up coordinates, not anyone's real location.
REST = {"lat": "-33.865143", "lng": "151.209900", "gpsTime": "1796818865000", "locationSwitch": 1}


def _condition(mqtt):
    return {"locationGeo": dict(REST), "rawMqtt": mqtt}


def _no_coordinates(report):
    text = json.dumps(report)
    for value in ("33.86", "151.2", "-33865143", "151209900"):
        assert value not in text


class TestLocationCheck:
    def test_same_format_is_within_metres_as_is(self):
        report = location_check(_condition({"lat": -33.86515, "lng": 151.20991, "gpsTime": 1796818875000}))
        assert report["closest"] == "as_is"
        assert report["distance_m"]["as_is"] < 5
        assert report["gps_time_difference"] == 10000
        assert report["mqtt_format"] == {"type": "float", "lat_decimals": 5, "lng_decimals": 5}
        assert report["rest_format"] == {"type": "str", "lat_decimals": 6, "lng_decimals": 6}
        _no_coordinates(report)

    def test_scaled_integers_are_spotted(self):
        report = location_check(_condition({"lat": -33865143, "lng": 151209900}))
        assert report["closest"] == "divided_by_1e6"
        assert report["distance_m"]["divided_by_1e6"] < 1
        assert report["distance_m"]["as_is"] is None  # not a valid coordinate as it is
        _no_coordinates(report)

    def test_swapped_axes_are_spotted(self):
        report = location_check(_condition({"lat": 151.2099, "lng": -33.865143}))
        assert report["closest"] == "lat_lng_swapped"
        _no_coordinates(report)

    def test_far_distances_are_capped(self):
        # A few hundred km away: reported only as "over", so it can't hint at the position.
        report = location_check(_condition({"lat": -37.8136, "lng": 144.9631}))
        assert report["distance_m"]["as_is"] == "over 50 km"
        _no_coordinates(report)

    def test_no_fix_is_reported_without_distances(self):
        report = location_check(_condition({"lat": 0, "lng": 0}))
        assert report["result"] == "mqtt position is 0,0 (no fix)"
        assert "distance_m" not in report

    def test_missing_position(self):
        report = location_check(_condition({"speed": 0}))
        assert report["result"] == "missing or non-numeric position"

    def test_nothing_without_live_mqtt(self):
        assert location_check({"locationGeo": dict(REST)}) is None

    def test_survives_the_log_redaction(self):
        report = _redact_for_log({"location_check": location_check(_condition({"lat": -33.86515, "lng": 151.20991}))})
        assert report["location_check"]["closest"] == "as_is"
        assert isinstance(report["location_check"]["distance_m"]["as_is"], float)
