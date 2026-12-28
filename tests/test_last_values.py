"""Readings kept across a Home Assistant restart."""

import asyncio

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.last_values import fill, readings
from tests.test_s07_live_mqtt import make_coordinator


class FakeStore:
    def __init__(self, stored=None):
        self.stored = stored

    async def async_load(self):
        return self.stored

    async def async_save(self, data):
        self.stored = data

    def async_delay_save(self, data, delay):
        self.stored = data()


def _restarted(monkeypatch, stored):
    store = FakeStore(stored)
    monkeypatch.setattr(coordinator_module, "last_values_store", lambda hass, entry_id: store)
    coordinator, _ = make_coordinator(protocol="MQTT")
    coordinator.hass = None
    coordinator.entry.entry_id = "entry"
    asyncio.run(coordinator.async_load_last_values())
    return coordinator, store


AWAKE = {
    "tire": {"leftFront": {"pressure": 250.0, "warning": 0}},
    "seat": {"leftFront": {"heatStatus": 2, "ventStatus": 0}},
    "fuel": {"levelPercent": 40},
    "door": {"doors": [1, 0, 0, 0]},
    "charge": {"chargeStatus": 6},
}
ASLEEP = {"seat": {"leftFront": {"heatStatus": -1, "ventStatus": None}}, "fuel": {}}


def test_live_states_are_not_saved():
    saved = readings(AWAKE)
    assert saved["tire.leftFront.pressure"] == 250.0
    assert not any(key.startswith(("door", "charge.chargeStatus")) for key in saved)


def test_gaps_after_a_restart_are_filled():
    condition = fill(ASLEEP, readings(AWAKE))
    assert condition["tire"]["leftFront"] == {"pressure": 250.0, "warning": 0}
    assert condition["seat"]["leftFront"] == {"heatStatus": 2, "ventStatus": 0}
    assert condition["fuel"] == {"levelPercent": 40}
    assert ASLEEP["fuel"] == {}  # the caller's condition is untouched


def test_a_reported_value_wins_and_the_saved_one_never_returns():
    restored = {"fuel.levelPercent": 40}
    assert fill({"fuel": {"levelPercent": 0}}, restored)["fuel"]["levelPercent"] == 0
    assert fill({"fuel": {}}, restored)["fuel"] == {}


def test_coordinator_saves_then_restores(monkeypatch):
    first, store = _restarted(monkeypatch, None)
    first._finish_condition(dict(AWAKE), {"protocolType": "MQTT"})
    second, store = _restarted(monkeypatch, store.stored)
    condition = second._finish_condition(dict(ASLEEP), {"protocolType": "MQTT"})
    assert condition["tire"]["leftFront"]["pressure"] == 250.0
    assert condition["fuel"]["levelPercent"] == 40
    assert "door" not in condition


def test_a_sleeping_report_keeps_what_was_saved(monkeypatch):
    coordinator, store = _restarted(monkeypatch, {"values": {"fuel.levelPercent": 40}})
    coordinator._finish_condition({"vehicleStatus": {"soc": 80}}, {"protocolType": "MQTT"})
    assert store.stored["values"]["fuel.levelPercent"] == 40
    assert store.stored["values"]["vehicleStatus.soc"] == 80
