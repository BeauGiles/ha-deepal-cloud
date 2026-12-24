"""E07 listen-only MQTT probe: config parsing and message summaries."""

from __future__ import annotations

import asyncio
import json

from custom_components.deepal.api import DeepalApiError, DeepalClient
from custom_components.deepal.probes import sda_mqtt_settings, summarise_sda_mqtt_message


class TestSettings:
    def test_broker_url_topics_and_credentials_are_found_by_key(self):
        config = {
            "server": {"serverUri": "ssl://broker.example.com:8884", "clientId": "c1"},
            "auth": {"userName": "u1", "password": "p1"},
            "subTopics": ["car/123456789012/event", "car/123456789012/condition"],
        }
        out = sda_mqtt_settings(config)
        assert (out["scheme"], out["host"], out["port"]) == ("ssl", "broker.example.com", 8884)
        assert out["client_id"] == "c1"
        assert out["username"] == "u1"
        assert out["password"] == "p1"
        assert len(out["topics"]) == 2
        assert out["found"]["broker"] == "server.serverUri"
        assert out["found"]["password"] == "auth.password"

    def test_a_separate_host_and_port_are_found(self):
        out = sda_mqtt_settings({"data": [{"host": "b.example.com", "brokerPort": "8883"}]})
        assert out["host"] == "b.example.com"
        assert out["port"] == 8883

    def test_an_empty_config_finds_nothing(self):
        out = sda_mqtt_settings(None)
        assert out["host"] is None
        assert out["topics"] == []


class TestSummary:
    def test_ids_are_removed_from_the_topic(self):
        summary = summarise_sda_mqtt_message("car/LSJA24U61PG123456/123456789012/event", b"{}")
        assert summary["topic"] == "car/[redacted]/[redacted]/event"

    def test_header_keeps_only_type_values(self):
        payload = {
            "header": {
                "requestID": "abc",
                "productKey": "pk",
                "serviceKey": "CarCondition",
                "methodType": "Et_IT001",
                "encryptFlag": 1,
                "timestamp": 1797239502785,
            },
            "body": {"lat": 1.2, "lng": 3.4},
        }
        summary = summarise_sda_mqtt_message("t/x", json.dumps(payload).encode())
        assert summary["header"] == {
            "requestID": "str",
            "productKey": "str",
            "serviceKey": "CarCondition",
            "methodType": "Et_IT001",
            "encryptFlag": 1,
            "timestamp": "int",
        }
        assert summary["nested_keys"]["body"] == ["lat", "lng"]
        assert "1.2" not in json.dumps(summary)

    def test_a_binary_payload_reports_only_its_size(self):
        summary = summarise_sda_mqtt_message("t/x", b"\x00\x01\xff")
        assert summary == {"topic": "t/x", "bytes": 3, "json": False}


def test_probe_never_raises_and_records_the_error():
    client = object.__new__(DeepalClient)
    client.user_id = "1"

    async def no_config(*args, **kwargs):
        raise DeepalApiError("nope")

    client.probe_sda = no_config
    client._mqtt_config = no_config
    trace = asyncio.run(client.probe_sda_mqtt_listen("v1", seconds=1))
    assert trace["result"] == "error"
    assert "nope" in trace["error"]
    assert client.last_sda_mqtt_probe is trace
