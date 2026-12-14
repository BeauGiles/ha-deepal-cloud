"""Beta11: fewer calls (OTA every 6 h, vehicle list hourly, no refresh while pushing)."""

from __future__ import annotations

import asyncio
import time

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import DeepalApiError
from custom_components.deepal.const import LIVE_PUSH_FRESH_SECONDS, OTA_REFRESH_INTERVAL, VEHICLE_LIST_REFRESH_INTERVAL
from tests.test_s07_live_mqtt import make_coordinator

S07 = {"protocolType": "TLV", "carId": "1", "vin": "VIN1"}
VOTA = {"current_version": {"version": "Deepal OS 1.2.3"}}


class _Client:
    def __init__(self):
        self.calls = []
        self.fail_ota = False

    async def ota_status(self, vehicle_id):
        self.calls.append("ota_status")
        if self.fail_ota:
            raise DeepalApiError("down")
        return {"status": "none"}

    async def ota_current_version(self, vehicle_id):
        self.calls.append("ota_version")
        return "1.2.3"

    async def ota_vota(self, vin):
        self.calls.append("ota_vota")
        return VOTA

    async def vehicles(self):
        self.calls.append("vehicles")
        return [S07]


def _coordinator(monkeypatch, clock):
    monkeypatch.setattr(coordinator_module.time, "monotonic", lambda: clock[0])
    coordinator, _ = make_coordinator()
    coordinator.vehicle_id = "1"
    coordinator.client = _Client()
    return coordinator


def test_ota_is_read_once_per_six_hours(monkeypatch):
    clock = [1000.0]
    coordinator = _coordinator(monkeypatch, clock)
    assert asyncio.run(coordinator._async_ota_info(S07)) == ({"status": "none"}, "1.2.3", VOTA)
    clock[0] += 60
    assert asyncio.run(coordinator._async_ota_info(S07)) == ({"status": "none"}, "1.2.3", VOTA)
    assert coordinator.client.calls == ["ota_status", "ota_version", "ota_vota"]
    clock[0] += OTA_REFRESH_INTERVAL
    asyncio.run(coordinator._async_ota_info(S07))
    assert coordinator.client.calls.count("ota_status") == 2


def test_a_failed_ota_read_keeps_the_last_values_and_retries_next_poll(monkeypatch):
    clock = [1000.0]
    coordinator = _coordinator(monkeypatch, clock)
    asyncio.run(coordinator._async_ota_info(S07))
    clock[0] += OTA_REFRESH_INTERVAL + 1
    coordinator.client.fail_ota = True
    assert asyncio.run(coordinator._async_ota_info(S07)) == ({"status": "none"}, "1.2.3", VOTA)
    clock[0] += 60
    asyncio.run(coordinator._async_ota_info(S07))
    assert coordinator.client.calls.count("ota_status") == 3


def test_mqtt_cars_make_no_ota_calls(monkeypatch):
    coordinator = _coordinator(monkeypatch, [1000.0])
    assert asyncio.run(coordinator._async_ota_info({"protocolType": "MQTT"})) == (None, None, None)
    assert coordinator.client.calls == []


def test_vehicle_list_is_read_hourly(monkeypatch):
    clock = [1000.0]
    coordinator = _coordinator(monkeypatch, clock)
    for _ in range(3):
        assert asyncio.run(coordinator._async_vehicle_list()) == [S07]
        clock[0] += 60
    assert coordinator.client.calls == ["vehicles"]
    clock[0] += VEHICLE_LIST_REFRESH_INTERVAL
    asyncio.run(coordinator._async_vehicle_list())
    assert coordinator.client.calls == ["vehicles", "vehicles"]


def test_vehicle_refresh_is_skipped_while_pushes_arrive():
    coordinator, _ = make_coordinator()
    coordinator._live_overlay = {"door": {"driverLock": 0}}
    coordinator._live_overlay_at_ms = int(time.time() * 1000) - 30_000
    assert coordinator._live_pushes_are_fresh()
    coordinator._live_overlay_at_ms = int(time.time() * 1000) - (LIVE_PUSH_FRESH_SECONDS + 1) * 1000
    assert not coordinator._live_pushes_are_fresh()
    coordinator._live_overlay = None
    assert not coordinator._live_pushes_are_fresh()
