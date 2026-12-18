"""Read-only S07 probes from the overseas 2.0 app: paths, hosts and privacy trims."""

from __future__ import annotations

import asyncio
import json

import pytest

from custom_components.deepal.api import DeepalApiError, DeepalClient

CONFIG = {"mqttConnectionInfos": [{"topicInfos": [{"msgType": "loginout", "pubTopics": ["$vdp/DID1/loginout/req"]}]}]}


def make_client(answer=None, *, sda="https://sda.example"):
    client = object.__new__(DeepalClient)
    client.ca_base_url = "https://ca.example"
    client.sda_base_url = sda
    client.calls = []

    async def fake_post(path, payload=None, **kwargs):
        client.calls.append((path, payload, kwargs))
        result = answer(path) if callable(answer) else answer
        if isinstance(result, Exception):
            raise result
        return result

    async def fake_post_ca(path, payload=None):
        return await fake_post(path, payload, base_url=client.ca_base_url)

    async def fake_config(vehicle_id, *, force=False):
        return CONFIG

    client._post = fake_post
    client._post_ca = fake_post_ca
    client._mqtt_config = fake_config
    client._headers = lambda include_auth=True: {"authorization": "Bearer TOKEN"}
    return client


def run(coro):
    return asyncio.run(coro)


def test_health_check_is_a_get_on_the_sda_host_and_drops_url_queries():
    client = make_client({"diagnoseCarImageUrl": "https://img.example/a.png?sig=SECRET", "leftFrontPress": 2.8})
    answer = run(client.probe_health_check("CAR1"))
    path, _, kwargs = client.calls[0]
    assert path == "/app-apigw/intl-diagnose/api/check/v2/checkResult"
    assert kwargs["base_url"] == "https://sda.example"
    assert kwargs["method"] == "GET"
    assert kwargs["query"] == {"carId": "CAR1"}
    assert kwargs["header_overrides"]["X-Tsp-User-Token"] == "TOKEN"
    assert "SECRET" not in json.dumps(answer)
    assert answer["leftFrontPress"] == 2.8


def test_messages_keep_counts_but_no_message_text():
    def answer(path):
        if "unread" in path:
            return {"charge": 2}
        return {"totalSize": 7, "rows": [{"title": "Parked at 1 Secret St"}]}

    out = run(make_client(answer).probe_messages())
    assert "Secret St" not in json.dumps(out)
    assert out["messages"]["totalSize"] == 7
    assert out["unread_by_category"] == {"charge": 2}


def test_strategy_list_removes_device_ids():
    client = make_client({"items": [{"did": "DID1", "name": "push"}]})
    out = run(client.probe_vot_strategy_list("CAR1"))
    assert "DID1" not in json.dumps(out)
    assert out["list"]["items"][0]["name"] == "push"
    assert "strategies" not in out  # no strategyCode in the answer, so no chain


def test_strategy_list_sends_user_id_and_chains_get_strategy():
    def answer(path):
        if path.endswith("/strategy/list"):
            return {"items": [{"strategyCode": "SC1"}]}
        return {"detail": "ok"}  # getStrategy

    client = make_client(answer)
    client.user_id = "U1"
    out = run(client.probe_vot_strategy_list("CAR1"))
    list_call = next(c for c in client.calls if c[0].endswith("/strategy/list"))
    assert list_call[1]["userId"] == "U1"
    strat_call = next(c for c in client.calls if c[0].endswith("/getStrategy"))
    assert strat_call[0] == "/app-apigw/vot-api-server/api/strategy/getStrategy"
    assert strat_call[1]["strategyCode"] == "SC1"
    assert out["strategies"]["SC1"] == {"detail": "ok"}


def test_cloud_profile_is_shape_only():
    out = run(make_client({"seatPosition": 12, "nickname": "Mjolnir"}).probe_cloud_profile("CAR1"))
    assert out["profile_v4"] == {"seatPosition": "int", "nickname": "str"}
    assert "Mjolnir" not in json.dumps(out)


def test_ota_cmd_result_needs_a_vin():
    with pytest.raises(DeepalApiError):
        run(make_client({}).probe_ota_cmd_result(None))


def test_app_apigw_probes_need_an_sda_host():
    client = make_client({}, sda=None)
    for probe in (client.probe_health_check, client.probe_vot_strategy_list):
        with pytest.raises(DeepalApiError):
            run(probe("CAR1"))


def test_app_apigw_probes_use_the_app_apigw_prefix():
    client = make_client({"items": []})
    run(client.probe_vot_strategy_list("CAR1"))
    run(client.probe_cloud_profile("CAR1"))
    assert client.calls, "expected probe calls"
    assert all(path.startswith("/app-apigw/") for path, _, _ in client.calls)


def _mqtt_client(read):
    client = make_client({})
    client.user_id = "U1"
    client._mqtt_config_cache = {}
    client._mqtt_token_cache = None

    async def fake_token(*, force=False):
        return "TOKEN"

    client._mqtt_token = fake_token
    client._mqtt_read_condition = read
    return client


def test_mqtt_request_test_reports_a_reply():
    async def read(config, token, *, trace=None):
        trace.update(connected=True, request_sent_after_s=0.4, get_res_after_s=1.2, get_res_signals=["soc"])
        return {"soc": 83}

    client = _mqtt_client(read)
    trace = run(client.probe_mqtt_condition_request("CAR1"))
    assert trace["result"] == "reply" and trace["get_res_after_s"] == 1.2
    assert client.last_mqtt_request_test is trace


def test_mqtt_request_test_never_raises():
    async def read(config, token, *, trace=None):
        raise DeepalApiError("MQTT broker rejected connection: rc=5")

    trace = run(_mqtt_client(read).probe_mqtt_condition_request("CAR1"))
    assert trace["result"] == "error" and "rc=5" in trace["error"]


def test_mqtt_request_test_without_a_reply_says_so():
    async def read(config, token, *, trace=None):
        return {"soc": 83}

    assert run(_mqtt_client(read).probe_mqtt_condition_request("CAR1"))["result"] == "pushes only"


def test_cma_app_reads_are_reads_only_and_trimmed():
    def answer(path):
        if "get-my-tag" in path:
            raise DeepalApiError("404")
        return {"rows": [{"n": i} for i in range(10)]}

    client = make_client(answer)
    out = run(client.probe_cma_app_reads("CAR1"))
    paths = [path for path, _, _ in client.calls]
    for word in ("add", "update", "remove", "delete", "modify", "validity", "availability", "fota", "shares", "vital"):
        assert not any(word in path for path in paths), word
    assert set(out) == {"vehicle_model", "vehicle_manual", "message_tags"}
    assert out["message_tags"]["error"].startswith("DeepalApiError")
    assert len(out["vehicle_model"]["rows"]) < 10  # lists trimmed



def test_mqtt_request_test_listen_ending_is_not_an_error():
    # The S07 answers get/res with no signals and then nothing comes before the
    # listen window ends: the read times out, which is the end of the test.
    async def read(config, token, *, trace=None):
        trace.update(connected=True, request_sent_after_s=0.65, get_res_after_s=1.01, get_res_signals=[])
        raise TimeoutError

    trace = run(_mqtt_client(read).probe_mqtt_condition_request("CAR1"))
    assert trace["result"] == "empty reply, no report" and "error" not in trace


def test_mqtt_request_test_no_reply_before_the_window_ends():
    async def read(config, token, *, trace=None):
        trace.update(connected=True, request_sent_after_s=0.65)
        raise TimeoutError

    trace = run(_mqtt_client(read).probe_mqtt_condition_request("CAR1"))
    assert trace["result"] == "no reply" and "error" not in trace


def test_mqtt_request_test_timeout_before_the_request_is_an_error():
    async def read(config, token, *, trace=None):
        raise TimeoutError

    trace = run(_mqtt_client(read).probe_mqtt_condition_request("CAR1"))
    assert trace["result"] == "error" and trace["error"].startswith("TimeoutError")
