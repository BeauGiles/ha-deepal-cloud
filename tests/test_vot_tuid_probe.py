"""Read-only probes of the tuid-keyed VOT endpoints (condition/latest/get, getStrategy)."""

from __future__ import annotations

import asyncio
import json

import pytest

from custom_components.deepal.api import DeepalApiError, DeepalClient
from custom_components.deepal.probes import _vot_condition_summary

CONDITION = "/user-apigw/vot-vrtm-car-condition/api/car/condition/latest/get"
STRATEGY = "/user-apigw/vot-api-server/api/strategy/getStrategy"

CONFIG = {
    "mqttConnectionInfos": [
        {
            "topicInfos": [
                {"msgType": "loginout", "pubTopics": ["$vdp/LOGINDID/loginout/req"], "subTopics": ["$vdp/LOGINDID/loginout/res"]},
                {"msgType": "properties", "pubTopics": [], "subTopics": ["$vdp/REPORTDID/properties/report"]},
            ]
        }
    ]
}


def make_client(answers):
    client = object.__new__(DeepalClient)
    client.ca_base_url = "https://ca.example"
    client.calls = []

    async def fake_config(vehicle_id, *, force=False):
        return CONFIG

    async def fake_post_ca(path, payload=None):
        client.calls.append((path, payload))
        outcome = answers(path, payload)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    client._mqtt_config = fake_config
    client._post_ca = fake_post_ca
    return client


def run(client):
    return asyncio.run(client.probe_vot_tuid("CAR1"))


def test_each_device_id_is_tried_as_tuid_and_reported_by_position():
    client = make_client(lambda path, payload: {"ok": True})
    report = run(client)
    assert set(report) == {"did_1", "did_2"}
    assert client.calls == [
        (CONDITION, {"tuid": "LOGINDID"}),
        (STRATEGY, {"tuid": "LOGINDID", "carId": "CAR1"}),
        (CONDITION, {"tuid": "REPORTDID"}),
        (STRATEGY, {"tuid": "REPORTDID", "carId": "CAR1"}),
    ]


def test_condition_values_and_tuid_never_reach_the_report():
    condition = {
        "basicCarCondition": {"tuid": "LOGINDID", "vin": "VIN123"},
        "latestTimeIso": "2026-12-14T08:24:11Z",
        "serviceConditionList": [
            {
                "serviceName": "car_condition",
                "serviceDetailList": [
                    {"attrCode": "lat", "attrName": "x", "realTimeCarCondition": "-27.123456"},
                    {"attrCode": "soc", "attrName": "x", "realTimeCarCondition": "83"},
                ],
            }
        ],
    }
    strategy = {"productId": "P1", "tuid": "LOGINDID", "content": {"status": 1, "orderStartTime": "22:00"}}
    client = make_client(lambda path, payload: condition if path == CONDITION else strategy)
    report = run(client)
    text = json.dumps(report)
    for secret in ("LOGINDID", "REPORTDID", "VIN123", "-27.123456"):
        assert secret not in text
    first = report["did_1"]
    assert first["condition_latest"]["services"] == {"car_condition": ["lat", "soc"]}
    assert first["condition_latest"]["latestTimeIso"] == "2026-12-14T08:24:11Z"
    assert first["charge_strategy"]["content"]["orderStartTime"] == "22:00"


def test_errors_are_reported_per_call():
    def answers(path, payload):
        return DeepalApiError("CMON_1_9_01_002 System error") if path == CONDITION else {"ok": True}

    report = run(make_client(answers))
    assert "CMON_1_9_01_002" in report["did_1"]["condition_latest"]["error"]
    assert report["did_1"]["charge_strategy"] == {"ok": True}


def test_unexpected_condition_shape_is_shape_only():
    assert _vot_condition_summary({"lat": -27.1}) == {"shape": {"lat": "float"}}


def test_no_ca_host_raises():
    client = make_client(lambda path, payload: {})
    client.ca_base_url = None
    with pytest.raises(DeepalApiError):
        run(client)
