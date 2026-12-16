"""S05 car events (the $vdp/<did>/<did>/server/event topic) and the
troubleDiagonotics service code."""

from __future__ import annotations

import asyncio
import types

from custom_components.deepal.api import _MQTT_SERVICE_CODES, DeepalClient
from custom_components.deepal.const import EVENT_CAR
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from tests.test_s05_live_mqtt import (
    CONNACK_OK,
    MQTT_CONFIG,
    SUBACK,
    FakeReader,
    FakeWriter,
    _publish,
    condition_payload,
    make_client,
    patch_connection,
    secret_payload,
)

EVENT_TOPIC = "$vdp/device-did/device-did/server/event"


def test_trouble_diagonotics_is_a_condition_service():
    client = object.__new__(DeepalClient)
    client.enable_api_logging = False
    payload = {
        "r": "r1",
        "rs": [
            {"service_code": "troubleDiagonotics", "params": {"absLightStatus": 0}},
            {"service_code": "SomethingElse", "params": {"ignored": 1}},
        ],
    }
    assert "troubleDiagonotics" in _MQTT_SERVICE_CODES
    assert client._mqtt_condition_params_from_payload(payload, "") == {"absLightStatus": 0}


def _client_with_items():
    client = make_client()
    # Unencrypted service items, read straight from the test payload.
    client._mqtt_service_items = lambda payload, secret_key: [("rs", i) for i in payload.get("_test_items", [])]
    return client


def _run(client, on_event):
    reader = FakeReader(
        [
            CONNACK_OK,
            SUBACK,
            _publish("$vdp/device-did/properties/get/res", secret_payload()),
            _publish(
                EVENT_TOPIC,
                {
                    "r": "e1",
                    "_test_items": [
                        {"service_code": "VehChrg", "event_code": "VehChrgDchaStsinfDisRep", "params": {"x": 1}},
                        {"service_code": "BMS_Service", "params": {"soc": 50}},
                    ],
                },
            ),
            _publish("$vdp/device-did/properties/get/res", condition_payload("r2", {"soc": 77})),
        ]
    )
    writer = FakeWriter()
    return reader, writer


def test_live_stream_subscribes_to_event_topic_and_reports_events(monkeypatch):
    client = _client_with_items()
    events = []
    reader, writer = _run(client, events.append)
    patch_connection(monkeypatch, reader, writer)
    pushed = []
    asyncio.run(
        client._mqtt_read_condition_stream(MQTT_CONFIG, "token", pushed.append, 0.05, on_event=events.append)
    )
    assert any(EVENT_TOPIC.encode() in chunk for chunk in writer.written)
    assert [e["event_code"] for e in events] == ["VehChrgDchaStsinfDisRep"]
    assert pushed and pushed[-1]["vehicleStatus"]["soc"] == 77


def test_s07_session_subscribes_and_reports_plain_events(monkeypatch):
    client = make_client()
    reader = FakeReader(
        [
            CONNACK_OK,
            SUBACK,
            _publish(
                EVENT_TOPIC,
                {"r": "e1", "rs": [{"service_code": "X", "event_code": "SomeEvent", "params": {}}]},
            ),
        ]
    )
    writer = FakeWriter()
    patch_connection(monkeypatch, reader, writer)
    events = []
    asyncio.run(
        client._mqtt_read_condition_stream(
            MQTT_CONFIG, "token", lambda c: None, 0.05, tlv=True, on_event=events.append
        )
    )
    assert any(EVENT_TOPIC.encode() in chunk for chunk in writer.written)
    assert [e["event_code"] for e in events] == ["SomeEvent"]


def test_no_event_subscription_without_a_handler(monkeypatch):
    client = _client_with_items()
    reader, writer = _run(client, None)
    patch_connection(monkeypatch, reader, writer)
    asyncio.run(client._mqtt_read_condition_stream(MQTT_CONFIG, "token", lambda c: None, 0.05))
    assert not any(EVENT_TOPIC.encode() in chunk for chunk in writer.written)


def _coordinator(fired):
    coordinator = object.__new__(DeepalDataUpdateCoordinator)
    coordinator.vehicle_id = "veh1"
    coordinator.hass = types.SimpleNamespace(bus=types.SimpleNamespace(async_fire=lambda e, d: fired.append((e, d))))
    return coordinator


def test_coordinator_fires_event_without_private_keys_and_skips_bursts(monkeypatch):
    import custom_components.deepal.coordinator as coordinator_module

    registry = types.SimpleNamespace(async_get_device=lambda identifiers: types.SimpleNamespace(id="dev1"))
    monkeypatch.setattr(coordinator_module.dr, "async_get", lambda hass: registry)
    fired = []
    coordinator = _coordinator(fired)
    item = {
        "service_code": "Ecu",
        "event_code": "AbnNotSleepEvent",
        "params": {"ecu": "BDC", "lat": 1.0, "vin": "X", "ts": 1, "empty": None},
    }
    coordinator._on_live_event(item)
    coordinator._on_live_event({**item, "params": {**item["params"], "ts": 2}})
    coordinator._on_live_event({**item, "params": {"ecu": "VCU"}})

    assert [e for e, _ in fired] == [EVENT_CAR, EVENT_CAR]
    first = fired[0][1]
    assert first == {
        "vehicle_id": "veh1",
        "device_id": "dev1",
        "event_code": "AbnNotSleepEvent",
        "service_code": "Ecu",
        "params": {"ecu": "BDC", "ts": 1},
    }
    assert coordinator.live_mqtt_status["events"] == 2
