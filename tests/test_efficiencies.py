"""Longer live connection, slower parked polling, parked refresh setting, hourly S05 plan."""

from __future__ import annotations

import asyncio
import math
import time
import types
from datetime import timedelta

import pytest

from custom_components.deepal import api as api_module
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal import switch as switch_module
from custom_components.deepal.api import DeepalApiError
from tests.test_beta16 import PARKED
from tests.test_s05_live_mqtt import (
    CONNACK_OK,
    MQTT_CONFIG,
    SUBACK,
    FakeReader,
    FakeWriter,
    make_client,
    patch_connection,
)
from tests.test_s07_live_mqtt import make_coordinator

LONG = {"long_live_session": True}


# --- the live connection's length --------------------------------------------


def run_loop(monkeypatch, *, options=None, protocol="TLV", lasts=0.0, error=None):
    """Run two live connections and return their lengths, the retry delays and the status."""
    coordinator, _ = make_coordinator(protocol)
    coordinator.entry = types.SimpleNamespace(options=options or {})
    coordinator.vehicle_id = "1"
    clock = {"t": 1000.0}
    durations, delays = [], []

    async def stream(vehicle_id, on_condition, *, duration, **kwargs):
        durations.append(duration)
        if len(durations) == 3:
            raise asyncio.CancelledError
        clock["t"] += lasts
        if error:
            raise error

    async def sleep(delay):
        delays.append(delay)

    coordinator.client = types.SimpleNamespace(mqtt_live_condition_stream=stream)
    monkeypatch.setattr(coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: clock["t"], time=time.time))
    monkeypatch.setattr(coordinator_module.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(coordinator._async_live_mqtt_loop())
    return durations, delays, coordinator.live_mqtt_status


@pytest.mark.parametrize(
    ("options", "protocol", "seconds"),
    [({}, "TLV", 240), (LONG, "TLV", 1800), (LONG, "MQTT", 240)],  # the S05 is never lengthened
)
def test_connection_length(monkeypatch, options, protocol, seconds):
    durations, _, status = run_loop(monkeypatch, options=options, protocol=protocol, lasts=200)
    assert set(durations) == {seconds}
    assert status["last_session_seconds"] == status["longest_session_seconds"] == 200


def test_a_long_connection_that_drops_is_retried_quickly_every_time(monkeypatch):
    _, delays, status = run_loop(monkeypatch, options=LONG, lasts=900, error=ConnectionResetError())
    assert delays == [5, 5]
    assert status["failures"] == 2 and status["longest_session_seconds"] == 900


def test_a_connection_that_never_works_still_backs_off(monkeypatch):
    _, delays, _ = run_loop(monkeypatch, options=LONG, lasts=1, error=ConnectionResetError())
    assert delays == [5, 10]


def _stream(monkeypatch, client, *, duration, after=None):
    writer = FakeWriter()
    monkeypatch.setattr(api_module, "MQTT_LIVE_YIELD_CHECK_SECONDS", 0.02)
    patch_connection(monkeypatch, FakeReader([CONNACK_OK, SUBACK]), writer)

    async def config(_):
        return MQTT_CONFIG

    async def token():
        return "token"

    client._mqtt_config, client._mqtt_token = config, token

    async def run():
        task = asyncio.ensure_future(client.mqtt_live_condition_stream("1", lambda c: None, duration=duration, tlv=True))
        await asyncio.sleep(0.05)
        if after:
            assert not task.done()
            after()
        await asyncio.wait_for(task, timeout=2)

    try:
        asyncio.run(run())
    finally:
        assert writer.closed


def test_changing_the_switch_ends_the_current_connection(monkeypatch):
    client = make_client()
    client._mqtt_live_stop = True  # left over from before this connection: ignored
    _stream(monkeypatch, client, duration=1800, after=client.end_live_session)


def test_a_long_connection_that_goes_silent_is_dropped(monkeypatch):
    monkeypatch.setattr(api_module, "MQTT_LIVE_SILENCE_LIMIT", 0.1)
    with pytest.raises(DeepalApiError, match="stopped answering"):
        _stream(monkeypatch, make_client(), duration=1800)


def test_ordinary_connections_have_no_silence_limit(monkeypatch):
    monkeypatch.setattr(api_module, "MQTT_LIVE_SILENCE_LIMIT", 0.01)
    _stream(monkeypatch, make_client(), duration=0.2)


# --- the switch --------------------------------------------------------------


def _switches(protocol, options):
    coordinator, _ = make_coordinator(protocol)
    coordinator.vehicle_id = "1"
    entry = types.SimpleNamespace(runtime_data=coordinator, data={}, options=options)
    coordinator.entry = entry
    coordinator.client = types.SimpleNamespace(commands_enabled=False)
    added = []
    asyncio.run(switch_module.async_setup_entry(None, entry, added.extend))
    return coordinator, [item for item in added if isinstance(item, switch_module.DeepalLongLiveConnectionSwitch)]


@pytest.mark.parametrize(
    ("protocol", "options", "count"),
    [("TLV", {}, 1), ("TLV", {"enable_live_mqtt": False}, 0), ("MQTT", {"enable_live_mqtt": True}, 0), ("SDA-MQTT", {}, 0)],
)
def test_only_an_s07_with_live_mqtt_gets_the_switch(protocol, options, count):
    assert len(_switches(protocol, options)[1]) == count


def test_the_switch_saves_and_applies_at_once():
    coordinator, [entity] = _switches("TLV", {"scan_interval": 60})
    ended = []
    coordinator.client.end_live_session = lambda: ended.append(True)
    coordinator.hass = types.SimpleNamespace(
        config_entries=types.SimpleNamespace(
            async_update_entry=lambda entry, options: setattr(entry, "options", options)
        )
    )
    entity.coordinator = coordinator  # the stub base class doesn't set it
    entity.async_write_ha_state = lambda: None
    assert entity.is_on is False
    asyncio.run(entity.async_turn_on())
    assert entity.is_on is True and coordinator.entry.options == {"scan_interval": 60, **LONG}
    asyncio.run(entity.async_turn_off())
    assert entity.is_on is False and ended == [True, True]


# --- slower polling while parked ---------------------------------------------


def _sleeping(*, condition=PARKED, pushed_s_ago=600, overlay=None, failures=0, live=True, interval=60):
    coordinator, _ = make_coordinator(condition=condition)
    coordinator._live_overlay = {"door": {}} if overlay is None else overlay
    coordinator._live_overlay_at_ms = int((time.time() - pushed_s_ago) * 1000)
    coordinator._live_mqtt_task = types.SimpleNamespace(done=lambda: False) if live else None
    coordinator.live_mqtt_status["consecutive_failures"] = failures
    coordinator.update_interval = timedelta(seconds=interval)
    tasks = []
    coordinator.hass = types.SimpleNamespace(async_create_task=tasks.append)
    coordinator.async_request_refresh = lambda: "refresh"
    coordinator._slow_polling_while_parked(condition)
    return coordinator, tasks


def _seconds(coordinator):
    return coordinator.update_interval.total_seconds()


def test_a_sleeping_parked_car_is_polled_every_fifteen_minutes():
    assert _seconds(_sleeping()[0]) == 900


@pytest.mark.parametrize(
    "change",
    [
        {"pushed_s_ago": 10},  # awake
        {"overlay": {}},  # live has never delivered anything
        {"failures": 1},
        {"live": False},
        {"condition": {**PARKED, "charge": {**PARKED["charge"], "chargeConStatus": 3}}},  # plugged in
        {"condition": {**PARKED, "vehicleStatus": {"status": 1, "powerStatus": 2}}},  # in use
        {"condition": {}},  # unknown
    ],
)
def test_polling_stays_normal_otherwise(change):
    assert _seconds(_sleeping(**change)[0]) == 60


def test_a_longer_poll_interval_is_kept():
    assert _seconds(_sleeping(interval=1800)[0]) == 1800


def test_the_first_push_brings_normal_polling_back_and_polls_once():
    coordinator, tasks = _sleeping()
    for _ in range(2):
        coordinator._on_live_condition({"door": {"driverLock": 0}})
    assert _seconds(coordinator) == 60
    assert tasks == ["refresh"]


def test_a_failed_live_connection_brings_normal_polling_back(monkeypatch):
    coordinator, tasks = _sleeping()
    coordinator.entry = types.SimpleNamespace(options={})
    coordinator.vehicle_id = "1"

    async def stream(*args, **kwargs):
        raise ConnectionResetError

    async def sleep(delay):
        raise asyncio.CancelledError

    coordinator.client = types.SimpleNamespace(mqtt_live_condition_stream=stream)
    monkeypatch.setattr(coordinator_module.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(coordinator._async_live_mqtt_loop())
    assert _seconds(coordinator) == 60 and tasks == ["refresh"]


def test_a_failed_poll_is_retried_at_the_normal_pace():
    coordinator, tasks = _sleeping()
    coordinator._rate_limited_until = time.monotonic() + 60
    with pytest.raises(coordinator_module.UpdateFailed):
        asyncio.run(coordinator._async_update_data())
    assert _seconds(coordinator) == 60 and tasks == []


# --- parked refresh setting --------------------------------------------------


@pytest.mark.parametrize(("minutes", "seconds"), [(30, 1800), (240, 14400), (1, 300), (0, math.inf)])
def test_parked_refresh_setting(minutes, seconds):
    coordinator, _ = _sleeping()
    coordinator.entry = types.SimpleNamespace(options={"parked_refresh_minutes": minutes})
    assert coordinator._active_refresh_interval() == seconds


def test_parked_refresh_off_only_applies_while_parked():
    coordinator, _ = _sleeping()
    coordinator.entry = types.SimpleNamespace(options={"parked_refresh_minutes": 0})
    coordinator.data["condition"] = {**PARKED, "vehicleStatus": {"status": 1, "powerStatus": 2}}
    assert coordinator._active_refresh_interval() == 300


# --- S05 charging plan -------------------------------------------------------


PLAN = [{"planId": "1", "startTime": "2200"}]


class PlanClient:
    def __init__(self):
        self.calls, self.error, self.plans = 0, None, PLAN

    async def condition(self, vehicle_id):
        self.calls += 1
        if self.error:
            raise self.error
        return {"charge": {"chargePlanList": self.plans}}


@pytest.fixture
def s05(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: clock["t"], time=time.time))
    coordinator, captured = make_coordinator("MQTT")
    coordinator.client, coordinator.vehicle_id = PlanClient(), "1"

    def poll():
        condition = {"charge": {"chargeStatus": 1}}
        asyncio.run(coordinator._async_overlay_rest_values(condition))
        return condition["charge"].get("chargePlanList")

    return types.SimpleNamespace(coordinator=coordinator, client=coordinator.client, clock=clock, poll=poll, captured=captured)


def test_the_plan_is_read_once_an_hour(s05):
    for _ in range(60):
        assert s05.poll() == PLAN
        s05.clock["t"] += 60
    assert s05.client.calls == 1
    s05.poll()
    assert s05.client.calls == 2


def test_a_failed_read_keeps_the_last_plan_and_is_retried(s05):
    s05.poll()
    s05.clock["t"] += 3600
    s05.client.error = DeepalApiError("down")
    assert s05.poll() == PLAN and s05.poll() == PLAN
    assert s05.client.calls == 3


def test_a_command_or_manual_refresh_reads_the_plan_again(s05):
    s05.poll()

    async def refresh():
        s05.coordinator.refreshed = True

    async def send():
        return "cmd"

    s05.coordinator.async_request_refresh = refresh
    s05.coordinator.mqtt_fallback_active = False
    s05.coordinator._last_wake_at = time.monotonic()
    asyncio.run(s05.coordinator._async_run_command(send, is_done=None, timeout=1, interval=0))
    s05.client.plans = [{"planId": "2"}]
    assert s05.poll() == [{"planId": "2"}]
    s05.coordinator._should_wake = lambda ts: False
    asyncio.run(s05.coordinator.async_refresh_vehicle())
    s05.poll()
    assert s05.client.calls == 3


def test_the_rest_fallbacks_own_plan_is_used_without_another_read(s05):
    condition = {"charge": {"chargePlanList": PLAN}}
    asyncio.run(s05.coordinator._async_overlay_rest_values(condition))
    assert s05.client.calls == 0 and s05.poll() == PLAN and s05.client.calls == 0


def test_a_live_push_keeps_the_plan(s05):
    s05.poll()
    s05.coordinator._on_live_condition({"charge": {"chargeStatus": 1}})
    assert s05.captured["condition"]["charge"]["chargePlanList"] == PLAN
