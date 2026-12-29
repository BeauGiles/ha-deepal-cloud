"""Sensors are only created for data the vehicle actually reports."""

from __future__ import annotations

import asyncio
import json
import types
from pathlib import Path

import pytest

from custom_components.deepal import gating
from custom_components.deepal.api import add_seat_roles
from custom_components.deepal.binary_sensor import BINARY_SENSORS, _binary_supported
from custom_components.deepal.gating import partition
from custom_components.deepal.sensor import SENSORS, _sensor_supported

FIXTURES = Path(__file__).parent / "fixtures"

# What an AU S07 (RHD, REST) never reports: these stay hidden.
S07_NEVER_REPORTED = {
    ("sensor", "speed"),
    ("sensor", "outside_temp"),
    # S05 only.
    ("sensor", "fan_level"),
    ("sensor", "sunroof_position"),
    ("binary", "air_recirculation"),
    ("binary", "charge_flap"),
    # HV insulation resistance: a diagnostic, disabled by default, and this
    # fixture's capture does not include the insulateResistance signal.
    ("sensor", "insulation_resistance"),
    # REST has none of these; they come from the S07's live MQTT (beta7).
    ("binary", "front_fog_lamp"),
    ("binary", "rear_fog_lamp"),
    ("binary", "hood"),
    # Lamps the car reports only as 3 ("no reading") while parked: not created
    # until a real on/off arrives. positionLamp reads 0 here, so it IS created.
    ("binary", "high_beam"),
    ("binary", "low_beam"),
    ("binary", "left_turn"),
    ("binary", "right_turn"),
    # S05 dashboard warning lights (beta8); the S07 sends none.
    ("binary", "warning_12v_battery"),
    ("binary", "warning_tpms"),
    ("binary", "warning_brake_fluid"),
    ("binary", "warning_brake"),
    ("binary", "warning_power_limit"),
    ("binary", "warning_power_system"),
    ("binary", "warning_traction_battery_low"),
    ("binary", "warning_coolant_temperature"),
    ("binary", "warning_airbag"),
    ("binary", "warning_abs"),
    ("binary", "warning_eps"),
    # From RaiAnsar/my-deepal (S05); this S07 lists them with empty values.
    ("sensor", "mileage_yesterday"),
    ("sensor", "trip_mileage"),
    ("binary", "key_battery_low"),
    ("sensor", "inside_pm25"),
    ("sensor", "inside_air_quality_level"),
    # charge_current is NOT here: this S07 never sends a plain chargeCurrent
    # field either, but it does send acChargeCurrent/dcChargeCurrent, so the
    # sensor is created and derives its value from those instead.
    ("sensor", "rear_left_seat_heater_level"),
    ("sensor", "rear_right_seat_heater_level"),
    ("sensor", "gear_signal"),
    ("sensor", "epb_sts"),
    ("binary", "engine_sts"),
    # The per-wheel pressure-warning flag only exists on S05 MQTT telemetry
    # (lfPressureWarning etc.); the S07 REST condition has no such field.
    ("binary", "tire_front_left_warning"),
    ("binary", "tire_front_right_warning"),
    ("binary", "tire_rear_left_warning"),
    ("binary", "tire_rear_right_warning"),
    # Fuel (S05 PHEV only); the S07 REST condition has no fuel data at all.
    ("sensor", "fuel_level"),
    ("sensor", "fuel_volume"),
    ("sensor", "fuel_range"),
    ("sensor", "fuel_tank_capacity"),
}


def _hidden(data):
    hidden = {("sensor", d.key) for d in SENSORS if not _sensor_supported(d)(data)}
    hidden |= {("binary", d.key) for d in BINARY_SENSORS if not _binary_supported(d)(data)}
    return hidden


@pytest.fixture
def s07_data():
    fixture = json.loads((FIXTURES / "s07_au.json").read_text())
    condition = add_seat_roles(fixture["condition"], fixture["vehicle"]["driveSeatPosition"])
    return {"condition": condition, "vehicle": fixture["vehicle"], "ota": {"state": "INSTALLED"}}


def test_s07_hides_exactly_the_unreported_entities(s07_data):
    assert _hidden(s07_data) == S07_NEVER_REPORTED


def test_values_that_are_unknown_but_reported_stay_visible(s07_data):
    # Remaining charge time is the "no estimate" value (8191) in the raw data: the
    # key is present, so the entity exists and shows unknown until charging.
    hidden = _hidden(s07_data)
    assert ("sensor", "remain_charge_time") not in hidden
    assert ("sensor", "remain_charge_time_hhmm") not in hidden


def test_front_seat_entities_follow_the_drive_side_aliases(s07_data):
    hidden = _hidden(s07_data)
    assert ("sensor", "driver_seat_heater_level") not in hidden
    assert ("binary", "driver_seat_heater_on") not in hidden


def test_empty_first_report_creates_only_always_on_entities():
    # A sleeping car can return empty blocks; nothing should be created yet.
    empty = {"condition": {"vehicleStatus": {}, "hvac": {}, "charge": {}}, "ota": None, "vehicle": {}}
    visible = {d.key for d in SENSORS if _sensor_supported(d)(empty)}
    visible |= {d.key for d in BINARY_SENSORS if _binary_supported(d)(empty)}
    assert visible == {"refresh_failure_count", "img_url"}


def test_any_door_open_needs_door_data():
    # Its value is False even without door data, so the data itself is checked.
    description = next(d for d in BINARY_SENSORS if d.key == "any_door_open")
    assert not _binary_supported(description)({"condition": {}})
    assert _binary_supported(description)({"condition": {"door": {"doors": [0, 0, 0, 0]}}})


def test_fuel_sensors_appear_only_for_a_phev():
    descriptions = [d for d in SENSORS if d.key in ("fuel_level", "fuel_volume", "fuel_range")]
    assert len(descriptions) == 3
    for description in descriptions:
        assert not _sensor_supported(description)({"condition": {}})
        assert _sensor_supported(description)(
            {"condition": {"fuel": {"levelPercent": 53, "volumeL": 27, "remainingRangeKm": 410}}}
        )


def test_ota_sensor_needs_ota_data(s07_data):
    description = next(d for d in SENSORS if d.key == "ota_status")
    assert _sensor_supported(description)(s07_data)
    assert not _sensor_supported(description)({**s07_data, "ota": None})


class _Entity:
    def __init__(self, unique_id):
        self.unique_id = unique_id


class TestPartition:
    def candidates(self):
        return [(_Entity("a"), lambda d: d.get("a")), (_Entity("b"), lambda d: d.get("b")), (_Entity("c"), lambda d: d.get("c"))]

    def ids(self, entities):
        return [getattr(item, "unique_id", None) or item[0].unique_id for item in entities]

    def test_supported_and_registered_entities_are_added(self):
        add, pending = partition(self.candidates(), existing={"c"}, data={"a": 1})
        assert self.ids(add) == ["a", "c"]
        assert self.ids(pending) == ["b"]

    def test_pending_entity_is_added_when_data_appears_later(self):
        _, pending = partition(self.candidates(), existing=set(), data={})
        add, still_pending = partition(pending, existing=set(), data={"b": 1})
        assert self.ids(add) == ["b"]
        assert self.ids(still_pending) == ["a", "c"]

    def test_nothing_new_adds_nothing(self):
        add, _ = partition([], existing=set(), data={})
        assert add == []


def test_a_deleted_entity_comes_back_only_when_reported(monkeypatch):
    # Up to 0.5.1-beta22 a saved list brought deleted lamps back as "unknown" at every start.
    removed = []

    class _Store:
        def __init__(self, hass, version, key):
            self.key = key

        async def async_remove(self):
            removed.append(self.key)

    kept = types.SimpleNamespace(unique_id="kept", domain="binary_sensor")
    monkeypatch.setattr(gating, "Store", _Store)
    monkeypatch.setattr(gating, "er", types.SimpleNamespace(async_get=lambda hass: None, async_entries_for_config_entry=lambda r, e: [kept]))
    listeners, added = [], []
    coordinator = types.SimpleNamespace(data={}, async_add_listener=lambda fn: listeners.append(fn))
    entry = types.SimpleNamespace(entry_id="abc", async_on_unload=lambda fn: None)
    candidates = [(_Entity("kept"), lambda d: False), (_Entity("deleted_lamp"), lambda d: d.get("lamp"))]
    asyncio.run(gating.async_add_supported(None, entry, coordinator, lambda new: added.extend(e.unique_id for e in new), candidates, "binary_sensor"))
    assert added == ["kept"]
    assert removed == ["deepal_abc_binary_sensor_seen"]
    listeners[0]()
    assert added == ["kept"]
    coordinator.data = {"lamp": 1}
    listeners[0]()
    listeners[0]()
    assert added == ["kept", "deleted_lamp"]
