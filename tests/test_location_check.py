"""0.4.7-beta6: the S07 location check in diagnostics compares the live MQTT
position with the REST one without ever including either position."""

from __future__ import annotations

import json
from types import SimpleNamespace

from custom_components.deepal.api import _redact_for_log, _tlv_condition_overlay
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from custom_components.deepal.diagnostics import location_check

# Made-up coordinates, not anyone's real location.
REST = {"lat": "-33.865143", "lng": "151.209900", "gpsTime": "1796818865000", "locationSwitch": 1}


def _condition(mqtt):
    return {"locationGeo": dict(REST), "rawMqtt": mqtt}


def _check(condition):
    return location_check(condition, dict(REST))


def _no_coordinates(report):
    text = json.dumps(report)
    for value in ("33.86", "151.2", "-33865143", "151209900"):
        assert value not in text


class TestLocationCheck:
    def test_same_format_is_within_metres_as_is(self):
        report = _check(_condition({"lat": -33.86515, "lng": 151.20991, "gpsTime": 1796818875000}))
        assert report["closest"] == "as_is"
        assert report["distance_m"]["as_is"] < 5
        assert report["gps_time_difference_s"] == 10
        assert report["mqtt_format"] == {"type": "float", "lat_decimals": 5, "lng_decimals": 5}
        assert report["rest_format"] == {"type": "str", "lat_decimals": 6, "lng_decimals": 6}
        _no_coordinates(report)

    def test_scaled_integers_are_spotted(self):
        report = _check(_condition({"lat": -33865143, "lng": 151209900}))
        assert report["closest"] == "divided_by_1e6"
        assert report["distance_m"]["divided_by_1e6"] < 1
        assert report["distance_m"]["as_is"] is None  # not a valid coordinate as it is
        _no_coordinates(report)

    def test_swapped_axes_are_spotted(self):
        report = _check(_condition({"lat": 151.2099, "lng": -33.865143}))
        assert report["closest"] == "lat_lng_swapped"
        _no_coordinates(report)

    def test_far_distances_are_capped(self):
        # A few hundred km away: reported only as "over", so it can't hint at the position.
        report = _check(_condition({"lat": -37.8136, "lng": 144.9631}))
        assert report["distance_m"]["as_is"] == "over 50 km"
        _no_coordinates(report)

    def test_no_fix_is_reported_without_distances(self):
        report = _check(_condition({"lat": 0, "lng": 0}))
        assert report["result"] == "mqtt position is 0,0 (no fix)"
        assert "distance_m" not in report

    def test_missing_position(self):
        report = _check(_condition({"speed": 0}))
        assert report["result"] == "missing or non-numeric position"

    def test_nothing_without_live_mqtt(self):
        assert location_check({"locationGeo": dict(REST)}, dict(REST)) is None

    def test_survives_the_log_redaction(self):
        report = _redact_for_log({"location_check": _check(_condition({"lat": -33.86515, "lng": 151.20991}))})
        assert report["location_check"]["closest"] == "as_is"
        assert isinstance(report["location_check"]["distance_m"]["as_is"], float)

    def test_gps_time_sent_as_text(self):
        # How an AU S07 sends it over both REST and live MQTT.
        rest = {**REST, "gpsTime": "2026-12-22 11:40:55"}
        push = {"lat": -33.86515, "lng": 151.20991, "gpsTime": "2026-12-22 11:41:25"}
        report = _redact_for_log({"location_check": location_check(_condition(push), rest)})
        assert report["location_check"]["gps_time_difference_s"] == 30

    def test_nothing_before_the_first_rest_position(self):
        assert location_check(_condition({"lat": -33.86515, "lng": 151.20991}), None) is None


class TestRestLocationIsKept:
    """The check needs REST's own position, not the one live pushes were merged into."""

    PUSH = {"lat": -33.86615, "lng": 151.2099, "satNum": 9, "gpsTime": "2026-12-22 11:41:25"}

    def _coordinator(self, enabled=True):
        coordinator = DeepalDataUpdateCoordinator.__new__(DeepalDataUpdateCoordinator)
        coordinator.entry = SimpleNamespace(data={}, options={"enable_location": enabled})
        coordinator._live_overlay = _tlv_condition_overlay(self.PUSH)
        coordinator._live_overlay_at_ms = 2_000
        coordinator._last_live_fan = None
        coordinator._live_fan_stopped = False
        return coordinator

    def test_live_push_newer_than_the_poll(self, monkeypatch):
        coordinator = self._coordinator()
        monkeypatch.setattr(coordinator, "_expire_volatile_live_values", lambda: None)
        merged = coordinator._merge_live_into_rest({"lastUpdatedAt": "1000", "locationGeo": dict(REST)})
        assert merged["locationGeo"]["lat"] == self.PUSH["lat"]
        assert coordinator.rest_location == REST
        report = location_check(merged, coordinator.rest_location)
        assert 100 < report["distance_m"]["as_is"] < 125  # 0.001 degrees apart, not 0 m
        _no_coordinates(report)

    def test_not_kept_while_location_is_off(self, monkeypatch):
        coordinator = self._coordinator(enabled=False)
        monkeypatch.setattr(coordinator, "_expire_volatile_live_values", lambda: None)
        coordinator._merge_live_into_rest({"lastUpdatedAt": "1000", "locationGeo": dict(REST)})
        assert coordinator.rest_location is None
