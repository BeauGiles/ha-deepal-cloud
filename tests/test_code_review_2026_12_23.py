"""Ten errors found in the line-by-line review of 2026-12-23."""

from __future__ import annotations

import asyncio
import json
import time
import types
from datetime import time as dt_time

import pytest

from custom_components.deepal import api as api_module
from custom_components.deepal import config_flow as config_flow_module
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal import mqtt_packets
from custom_components.deepal import time as time_module
from custom_components.deepal.api import DeepalApiError, DeepalClient, is_transient_error
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from tests import test_beta5, test_ca_fallback, test_commands_queue
from tests.test_beta5 import S07
from tests.test_s05_live_mqtt import (
    CONNACK_OK,
    MQTT_CONFIG,
    SUBACK,
    _publish,
    condition_payload,
    make_client,
    patch_connection,
    secret_payload,
)

HomeAssistantError = coordinator_module.HomeAssistantError


# --- 1. A refused command is reported ----------------------------------------


def _command(results, stamp, *, before="2000", is_done=None, timeout=5):
    client = test_commands_queue.FakeClient(results=results, conditions=[{"lastUpdatedAt": stamp}])
    coordinator = test_commands_queue.make(client)
    coordinator.data["condition"]["lastUpdatedAt"] = before
    asyncio.run(
        coordinator.async_execute_command(
            test_commands_queue.send_ok, is_done=is_done, timeout=timeout, interval=0.01
        )
    )
    return client


@pytest.mark.parametrize("stamp", ["1000", "2000", "3000"])  # older, same and newer data
def test_a_refused_command_with_no_state_to_check_raises(stamp):
    with pytest.raises(HomeAssistantError, match="result code 3006"):
        _command((3006,), stamp)


def test_new_data_alone_does_not_confirm_a_command():
    # The refusal only arrives on the third check, after new data already did.
    with pytest.raises(HomeAssistantError, match="result code 3006"):
        _command((-100, -100, 3006), "3000")


def test_older_data_does_not_confirm_a_wanted_state():
    with pytest.raises(HomeAssistantError, match="result code 3006"):
        _command((3006,), "1000", is_done=lambda: True)


def test_a_vehicle_refresh_still_ends_as_soon_as_new_data_arrives():
    # The cloud keeps answering "processing" for a refresh long after the data came.
    started = time.monotonic()
    client = _command((-100,), "3000", is_done=lambda: True)
    assert time.monotonic() - started < 1
    assert client.inquiries == 0


# --- 2. DC charging current --------------------------------------------------


def test_dc_charging_current_is_not_zero():
    from tests.test_charge_current_derivation import _entity

    condition = {"charge": {"chargeStatus": 6, "acChargeCurrent": 0.0, "dcChargeCurrent": -150.0}}
    assert _entity(condition).native_value == 150.0


def test_ac_charging_current_is_unchanged():
    from tests.test_charge_current_derivation import _entity

    condition = {"charge": {"chargeStatus": 6, "acChargeCurrent": 43.5, "dcChargeCurrent": -27.4}}
    assert _entity(condition).native_value == 43.5


# --- 3. Changing a schedule time keeps the switches --------------------------


@pytest.mark.parametrize(
    ("switches", "expected"),
    [
        ({"startSwitch": 1}, (True, False)),  # as the AU S07 reports it: no endSwitch at all
        ({"startSwitch": 1, "endSwitch": 0}, (True, False)),
        ({"startSwitch": 0, "endSwitch": 1}, (False, True)),
        ({"startSwitch": 1, "endSwitch": 1}, (True, True)),
        ({"startSwitch": 0, "endSwitch": 0}, (False, False)),
    ],
)
def test_a_schedule_time_change_keeps_each_switch(switches, expected):
    sent = {}

    class Client:
        async def control_charge_schedule(self, **kwargs):
            sent.update(kwargs)
            return "cmd"

    async def execute(send_command, **_):
        await send_command()

    entity = object.__new__(time_module.DeepalChargeScheduleTime)
    entity._plan_field = "startTime"
    plan = {"planId": "7", "startTime": "2200", "endTime": "0600", **switches}
    entity.coordinator = types.SimpleNamespace(
        client=Client(),
        vehicle_id="1",
        vehicle_uses_mqtt=False,
        data={"condition": {"charge": {"chargePlanList": [plan]}}},
    )
    entity.async_execute_command = execute
    asyncio.run(entity.async_set_value(dt_time(23, 0)))
    assert (sent["start_enabled"], sent["end_enabled"]) == expected
    assert (sent["start_time"], sent["end_time"]) == ("2300", "0600")


# --- 4. The control PIN can be cleared ---------------------------------------


def test_the_stored_pin_is_only_suggested(monkeypatch):
    seen = {}

    class Vol(test_beta5._Vol):
        @staticmethod
        def Optional(key, **kwargs):  # noqa: N802
            seen[key] = kwargs
            return key

    flow, _ = test_beta5._options_flow(monkeypatch, S07, options={"control_pin": "1234"})
    monkeypatch.setattr(config_flow_module, "vol", Vol)
    asyncio.run(flow.async_step_init())
    # A default would be filled back in when the field is emptied.
    assert seen["control_pin"] == {"description": {"suggested_value": "1234"}}


def test_an_emptied_pin_is_cleared(monkeypatch):
    options = {"control_pin": "1234", "enable_commands": True}
    flow, _ = test_beta5._options_flow(monkeypatch, S07, options=options)
    result = asyncio.run(flow.async_step_init({"enable_commands": False}))
    assert result["data"]["control_pin"] == ""


# --- 5. A packet split by a read timeout -------------------------------------


def test_a_packet_split_by_a_timeout_is_read_whole():
    async def run():
        reader = asyncio.StreamReader()
        packets = api_module._MqttPacketReader(reader)
        first = api_module._mqtt_publish_packet("a/b", {"n": 1})
        second = api_module._mqtt_publish_packet("a/b", {"n": 2})
        reader.feed_data(first[:5])
        with pytest.raises(TimeoutError):
            await packets.read(0.01)
        reader.feed_data(first[5:] + second)
        got = [mqtt_packets._mqtt_try_parse_publish(*await packets.read(1))[1] for _ in range(2)]
        with pytest.raises(TimeoutError):
            await packets.read(0.01)
        waiting = packets._task
        packets.close()
        await asyncio.sleep(0)
        assert waiting.cancelled()
        return got

    assert asyncio.run(run()) == [{"n": 1}, {"n": 2}]


def test_a_dropped_connection_still_ends_the_read():
    async def run():
        reader = asyncio.StreamReader()
        reader.feed_eof()
        await api_module._MqttPacketReader(reader).read(1)

    with pytest.raises(asyncio.IncompleteReadError):
        asyncio.run(run())


# --- 6. Windows follow the live data -----------------------------------------


WINDOW_KEYS = ("leftAnteriorWindowDegree", "rightAnteriorWindowDegree", "leftRearWindowDegree", "rightRearWindowDegree")


@pytest.mark.parametrize(
    ("degrees", "windows"),
    [((0, 0, 0, 0), [0, 0, 0, 0]), ((0, 100, 5, 0), [0, 1, 1, 0]), ((0, 255, 0, 0), None), ((0, None, 0, 0), None)],
)
def test_live_window_positions_reach_the_window_sensors(degrees, windows):
    overlay = api_module._tlv_condition_overlay(dict(zip(WINDOW_KEYS, degrees, strict=True)))
    assert overlay.get("window", {}).get("windows") == windows


# --- 7. A web page instead of JSON -------------------------------------------


def test_a_reply_that_is_not_json_is_an_ordinary_failure():
    class Response:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        async def json(self, content_type=None):
            return json.loads("<html>Maintenance</html>")

    client = DeepalClient(
        types.SimpleNamespace(request=lambda *a, **k: Response()),
        access_token="t",
        refresh_token=None,
        country="AU",
        language="en",
        app_version="1",
        device_id="d",
    )
    with pytest.raises(DeepalApiError, match="not JSON") as raised:
        asyncio.run(client._post("/x", {}))
    assert is_transient_error(raised.value)  # retried at the next poll, never a re-login


# --- 8. An S05 that doesn't answer -------------------------------------------


def _no_answer(cause):
    err = DeepalApiError("MQTT telemetry got no answer")
    err.__cause__ = cause
    return err


@pytest.mark.parametrize("error", [TimeoutError(), ConnectionRefusedError(), asyncio.IncompleteReadError(b"", 1)])
def test_no_mqtt_answer_becomes_an_api_error(error):
    client = make_client()

    async def config(_):
        return MQTT_CONFIG

    async def token():
        return "token"

    async def read(*_):
        raise error

    client._mqtt_config, client._mqtt_token, client._mqtt_read_condition = config, token, read
    with pytest.raises(DeepalApiError, match="no answer") as raised:
        asyncio.run(client.mqtt_condition("1"))
    assert raised.value.__cause__ is error


def test_no_answer_uses_rest_without_growing_the_back_off_or_a_warning(monkeypatch, caplog):
    state = {"t": 5000.0}
    monkeypatch.setattr(coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: state["t"], time=time.time))
    coordinator = test_ca_fallback.make(test_ca_fallback.FakeClient(mqtt=[_no_answer(TimeoutError())]))
    with caplog.at_level("WARNING"):
        for _ in range(4):
            assert test_ca_fallback.fetch(coordinator)["src"] == "rest"
            assert coordinator._mqtt_next_attempt - state["t"] == 60
            state["t"] += 61
    assert coordinator.mqtt_fallback_active
    assert caplog.text == ""


@pytest.mark.parametrize(("cause", "woken"), [(TimeoutError(), 1), (None, 0)])
def test_a_silent_car_can_still_be_woken_by_refresh(monkeypatch, cause, woken):
    monkeypatch.setattr(coordinator_module, "WAKE_POLL_INTERVAL", 0)
    calls = {"wake": 0, "refresh": 0}

    class Client:
        async def mqtt_wake(self, vehicle_id):
            calls["wake"] += 1

        async def mqtt_condition(self, vehicle_id):
            return {"lastUpdatedAt": int(time.time() * 1000)}

    coordinator = object.__new__(DeepalDataUpdateCoordinator)
    coordinator.client, coordinator.vehicle_id = Client(), "1"
    coordinator.data = {"vehicle": {"protocolType": "MQTT"}, "condition": {"lastUpdatedAt": "1000000"}}  # text, as REST sends
    coordinator._wake_lock, coordinator._last_wake_at = asyncio.Lock(), None
    coordinator._mqtt_failures, coordinator._mqtt_next_attempt = 1, 1e12
    coordinator._mqtt_last_error, coordinator.mqtt_fallback_active = _no_answer(cause), True
    coordinator._async_set_condition = lambda condition: None

    async def refresh():
        calls["refresh"] += 1

    coordinator.async_request_refresh = refresh
    asyncio.run(coordinator.async_refresh_vehicle())
    assert calls == {"wake": woken, "refresh": 1 - woken}
    # Once it reports again, polls go back to MQTT straight away.
    assert coordinator.mqtt_fallback_active is (not woken)


class _Reader:
    """Hands out scripted packets, then stays silent."""

    def __init__(self, packets):
        self.buffer = b"".join(packets)

    async def readexactly(self, count):
        if len(self.buffer) < count:
            raise TimeoutError
        out, self.buffer = self.buffer[:count], self.buffer[count:]
        return out


def test_part_of_the_data_is_used_when_the_car_goes_quiet(monkeypatch):
    from tests.test_s05_live_mqtt import FakeWriter

    client = make_client()
    topic = "$vdp/device-did/properties/report"
    packets = [CONNACK_OK, SUBACK, _publish(topic, secret_payload()), _publish(topic, condition_payload("r2", {"soc": 61}))]
    patch_connection(monkeypatch, _Reader(packets), FakeWriter())
    condition = asyncio.run(client._mqtt_read_condition(MQTT_CONFIG, "token"))
    assert condition["vehicleStatus"]["soc"] == 61


# --- 9. A waiting command keeps its request ----------------------------------


def test_a_finished_poll_does_not_cancel_a_waiting_commands_request():
    client = make_client()

    async def run():
        async def use(hold):
            async with client._mqtt_exclusive_connection():
                await asyncio.sleep(hold)

        async def live():
            async with client._mqtt_connection_lock:
                return client._mqtt_exclusive_requested.is_set()

        poll = asyncio.create_task(use(0.02))
        await asyncio.sleep(0)
        session = asyncio.create_task(live())  # next in line for the connection
        await asyncio.sleep(0)
        command = asyncio.create_task(use(0))
        await asyncio.gather(poll, command)
        return await session

    assert asyncio.run(run()) is True  # so the live session gives way
    assert not client._mqtt_exclusive_requested.is_set()


# --- 10. E07 parts that sent no reading --------------------------------------


def test_e07_parts_without_a_reading_are_unknown_not_closed():
    door = api_module._sda_condition_from_params({"BcuSocDisp": 50, "LeReDoorSts": 2, "RiReDoorSts": 1})["door"]
    assert door["doors"] == [None, None, 0, 1]
    assert door["trunk"] is None and door["hood"] is None
