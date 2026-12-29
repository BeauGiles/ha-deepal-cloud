"""The Parked address sensor: opt-in, only once parked, and never sent from inside a zone."""

from __future__ import annotations

import asyncio
import json
import logging
import types
from datetime import UTC, datetime, timedelta

import aiohttp
import pytest

from custom_components.deepal import parked_address, sensor
from custom_components.deepal.const import parked_address_enabled
from custom_components.deepal.parked_address import (
    DeepalParkedAddressSensor,
    ParkedTimer,
    is_switched_off,
    pretty_address,
)

S05, S07, E07 = ({"protocolType": kind} for kind in ("MQTT", "TLV", "SDA-MQTT"))
HERE = (-33.8675, 151.2100)
THERE = (-33.9000, 151.2500)
REPLY = {
    "display_name": "Somewhere long",
    "address": {
        "house_number": "25",
        "road": "Martin Place",
        "city": "Sydney",
        "postcode": "2000",
        "country": "Australia",
    },
}


def _condition(fix, *, parked=True, minute=0):
    status = {"status": 2, "powerStatus": 0} if parked else {"status": 1, "powerStatus": 2}
    geo = {"lat": fix[0], "lng": fix[1], "locationSwitch": 1, "gpsTime": f"2026-12-29 {minute // 60:02}:{minute % 60:02}:00"}
    return {"vehicleStatus": status, "locationGeo": geo}


class _Response:
    def __init__(self, status, body):
        self.status, self._body = status, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def json(self):
        return self._body


class _Rig:
    """The sensor with a fake network, clock and zones."""

    def __init__(self, monkeypatch):
        self.requests, self.tasks, self.zones, self.writes = [], [], [], 0
        self.answer, self.now = (200, REPLY), 1000.0
        entry = types.SimpleNamespace(async_create_background_task=lambda hass, coro, name: self.tasks.append(coro))
        self.coordinator = types.SimpleNamespace(vehicle_id="veh-1", data={"condition": {}}, entry=entry)
        monkeypatch.setattr(parked_address, "async_get_clientsession", lambda hass: self)
        monkeypatch.setattr(parked_address.time, "monotonic", lambda: self.now)
        monkeypatch.setattr(
            parked_address.zone, "async_active_zone", lambda hass, lat, lng: next((z for at, z in self.zones if at == (lat, lng)), None)
        )
        self.sensor = self.new_sensor()

    def new_sensor(self):
        new = DeepalParkedAddressSensor(self.coordinator)
        new.coordinator, new.hass = self.coordinator, None
        new.async_write_ha_state = lambda: setattr(self, "writes", self.writes + 1)
        return new

    def get(self, url, **kwargs):
        self.requests.append((url, kwargs))
        if isinstance(self.answer, Exception):
            raise self.answer
        return _Response(*self.answer)

    def see(self, fix, *, after=3600, finish=True, **kwargs):
        self.now += after
        self.coordinator.data = {"condition": _condition(fix, minute=int(self.now // 60) % 1440, **kwargs)}
        self.sensor._check_position()
        if finish:
            self.finish()

    def finish(self):
        while self.tasks:
            asyncio.run(self.tasks.pop())


@pytest.fixture
def rig(monkeypatch):
    return _Rig(monkeypatch)


def test_parking_looks_up_the_address_once(rig):
    for _ in range(5):
        rig.see(HERE)
    assert rig.sensor.native_value == "25 Martin Place, Sydney, 2000"
    assert rig.sensor.extra_state_attributes["country"] == "Australia"
    assert len(rig.requests) == 1
    assert rig.writes == 1


def test_only_the_position_and_app_name_are_sent(rig):
    rig.see(HERE)
    url, sent = rig.requests[0]
    assert url == "https://nominatim.openstreetmap.org/reverse"
    assert sent["params"] == {
        "format": "jsonv2",
        "lat": "-33.867500",
        "lon": "151.210000",
        "zoom": "18",
        "addressdetails": "1",
    }
    assert sent["headers"] == {"User-Agent": "deepal-ha-integration/1.0"}


def test_driving_sends_nothing_and_keeps_the_last_address(rig):
    rig.see(HERE)
    rig.see(THERE, parked=False)
    assert rig.sensor.native_value == "25 Martin Place, Sydney, 2000"
    assert len(rig.requests) == 1
    rig.see(THERE)
    assert len(rig.requests) == 2


def test_a_zone_wins_and_nothing_is_sent(rig):
    rig.zones = [(HERE, types.SimpleNamespace(name="Home"))]
    rig.see(HERE)
    assert (rig.sensor.native_value, rig.sensor.extra_state_attributes) == ("Home", {"zone": "Home", "parked_since": None})
    assert rig.requests == []
    rig.zones = []  # the zone was deleted
    rig.see(HERE)
    assert rig.sensor.native_value == "25 Martin Place, Sydney, 2000"


def test_gps_wander_is_not_a_new_place(rig):
    rig.see(HERE)
    rig.see((HERE[0] + 0.0002, HERE[1]))  # about 22 m
    assert len(rig.requests) == 1
    rig.see((HERE[0] + 0.0010, HERE[1]))  # about 110 m
    assert len(rig.requests) == 2


def test_lookups_are_a_minute_apart_and_never_overlap(rig):
    rig.see(HERE, finish=False)
    rig.see(HERE, finish=False)
    assert len(rig.tasks) == 1
    rig.finish()
    rig.see((HERE[0] + 0.0010, HERE[1]), after=30)
    assert len(rig.requests) == 1
    rig.see((HERE[0] + 0.0010, HERE[1]), after=31)
    assert len(rig.requests) == 2


@pytest.mark.parametrize("answer", [(429, {}), aiohttp.ClientError(f"GET lat={HERE[0]}"), TimeoutError(), (200, ["odd"])])
def test_a_failed_lookup_is_unknown_and_tried_again_later(rig, caplog, answer):
    caplog.set_level(logging.DEBUG)
    rig.see(HERE)
    rig.answer = answer
    rig.see(THERE, parked=False)
    rig.see(THERE)
    assert rig.sensor.native_value is None  # not the previous place
    rig.see(THERE, after=299)
    assert len(rig.requests) == 2
    rig.answer = (200, REPLY)
    rig.see(THERE, after=2)
    assert rig.sensor.native_value == "25 Martin Place, Sydney, 2000"
    assert "33." not in caplog.text


def test_a_place_with_no_address_is_not_asked_again(rig):
    rig.answer = (200, {"error": "Unable to geocode"})
    rig.see(HERE)
    rig.see(HERE)
    assert rig.sensor.native_value is None
    assert len(rig.requests) == 1


def test_the_address_survives_a_restart(rig):
    rig.see(HERE)
    saved = {}

    def keep(data):
        saved.update(data)

    original = parked_address.RestoredExtraData
    parked_address.RestoredExtraData = keep
    try:
        _ = rig.sensor.extra_restore_state_data
    finally:
        parked_address.RestoredExtraData = original
    rig.coordinator.location_jumps = None
    rig.sensor = rig.new_sensor()
    rig.sensor._restore(saved)
    assert rig.sensor.native_value == "25 Martin Place, Sydney, 2000"
    # The S07's bad fix, 40 arc-minutes out, can be the first reading after it.
    rig.see((HERE[0] + 40 / 60, HERE[1]))
    rig.coordinator.location_jumps = None
    rig.see(HERE)
    assert len(rig.requests) == 1


def test_an_empty_save_restores_nothing(rig):
    rig.sensor._restore({"address": None, "details": {}, "lat": None, "lng": None})
    assert rig.sensor.native_value is None


def test_location_sharing_off_sends_nothing(rig):
    condition = _condition(HERE)
    condition["locationGeo"]["locationSwitch"] = 0
    rig.coordinator.data = {"condition": condition}
    rig.sensor._check_position()
    assert rig.tasks == []


@pytest.mark.parametrize(
    ("status", "off"),
    [
        ({"status": 2, "powerStatus": 0}, True),
        ({"powerStatus": 0}, True),  # the S05 has no Vehicle status
        ({"status": 1, "powerStatus": 0}, False),
        ({"status": 2, "powerStatus": 2}, False),
        ({"status": 2}, False),
        (None, False),
    ],
)
def test_parked_and_off(status, off):
    assert is_switched_off({"vehicleStatus": status}) is off


def test_pretty_address_shapes():
    assert pretty_address({"address": {"amenity": "Car park", "suburb": "Perth", "city": "Perth"}})[0] == "Car park, Perth"
    assert pretty_address({"display_name": "x" * 400})[0] == "x" * 255
    assert pretty_address({"address": "odd"}) == (None, {})
    assert pretty_address(None) == (None, {})


@pytest.mark.parametrize(
    ("settings", "vehicle", "on"),
    [
        ({}, S07, False),
        ({"look_up_parked_address": True, "enable_location": True}, S07, True),
        ({"look_up_parked_address": True}, S05, True),  # older entry: location is on
        ({"look_up_parked_address": True, "enable_location": False}, S07, False),
        ({"look_up_parked_address": True, "enable_location": True}, E07, False),
    ],
)
def test_it_is_opt_in_and_needs_vehicle_location(settings, vehicle, on):
    assert parked_address_enabled(settings, vehicle) is on


def test_turning_it_off_removes_the_sensor(monkeypatch):
    removed = []
    registry = types.SimpleNamespace(
        async_get_entity_id=lambda domain, platform, unique_id: f"{domain}.{unique_id}", async_remove=removed.append
    )
    monkeypatch.setattr(sensor.er, "async_get", lambda hass: registry)
    sensor._remove_parked_address(None, "veh-1")
    assert removed == ["sensor.veh-1_parked_address"]


T0 = datetime(2026, 12, 29, 3, 0, tzinfo=UTC)


class _Day:
    """Feed a ParkedTimer readings a minute apart."""

    def __init__(self):
        self.timer, self.now = ParkedTimer(), T0

    def see(self, *, status=2, power=0, odometer=100, speed=None):
        self.now += timedelta(minutes=1)
        values = {"status": status, "powerStatus": power, "totalMileage": odometer, "speed": speed}
        self.timer.update({"vehicleStatus": values}, self.now)
        return self.timer.since

    def restart(self):
        saved = json.loads(json.dumps(self.timer.as_dict()))
        self.timer = ParkedTimer()
        self.timer.restore(saved)


def test_parked_since_is_the_switch_off_after_a_drive():
    day = _Day()
    assert day.see() is None  # already parked: no idea since when
    assert day.see(status=1, power=2, odometer=105) is None
    assert day.see(status=2, power=2, odometer=105) is None  # stopped, still on
    since = day.see(odometer=105)
    assert since == day.now
    assert day.see(odometer=105.7) == since  # a late reading
    day.see(status=1, power=2, odometer=106)
    assert day.see(odometer=106) == day.now != since


def test_switching_on_without_driving_keeps_parked_since():
    day = _Day()
    day.see(status=1, power=2)
    since = day.see()
    assert day.see(power=2, speed=0) == since
    assert day.see() == since
    day.timer.update({}, day.now)
    assert day.timer.since == since


@pytest.mark.parametrize("moved", [{"speed": 12.0}, {"odometer": 101.2}])
def test_an_s05_drive_is_seen_without_vehicle_status(moved):
    day = _Day()
    day.see(status=None)
    assert day.see(status=None, power=2, **moved) is None
    assert day.see(status=None, odometer=102) == day.now


def test_parked_since_survives_a_restart():
    day = _Day()
    day.see(status=1, power=2)
    since = day.see()
    day.restart()
    assert day.timer.since == since
    assert day.see() == since


def test_parking_or_driving_while_home_assistant_was_off_is_unknown():
    day = _Day()
    day.see(status=1, power=2)
    day.restart()
    assert day.see() is None  # parked some time during the restart
    day.see(status=1, power=2)
    assert day.see() is not None
    day.restart()
    assert day.see(odometer=140) is None  # a whole drive was missed


def test_a_restart_during_a_drive_still_catches_the_parking():
    day = _Day()
    day.see(status=1, power=2)
    day.restart()
    day.see(status=2, power=2)
    assert day.see() == day.now


@pytest.mark.parametrize("saved", [None, "odd", {}, {"since": "odd", "driving": None, "odometer": "x"}])
def test_an_odd_save_leaves_parked_since_unknown(saved):
    timer = ParkedTimer()
    timer.restore(saved)
    assert timer.since is None


def test_the_sensor_shows_parked_since(rig):
    rig.see(HERE, parked=False)
    assert rig.sensor.extra_state_attributes["parked_since"] is None
    rig.see(HERE)
    since = rig.sensor.extra_state_attributes["parked_since"]
    assert since.tzinfo is UTC and since.microsecond == 0
