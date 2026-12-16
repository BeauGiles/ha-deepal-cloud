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


def test_cma_app_reads_are_list_reads_and_hide_people_and_messages():
    def answer(path):
        if "vital-signs" in path:
            raise DeepalApiError("404")
        if "shares" in path or "latest-msg" in path:
            return {"rows": [{"name": "Jane Secret", "title": "Parked at 1 Secret St"}]}
        return {"rows": [{"n": i} for i in range(10)]}

    client = make_client(answer)
    out = run(client.probe_cma_app_reads("CAR1"))
    paths = [path for path, _, _ in client.calls]
    for word in ("add", "update", "remove", "delete", "modify", "validity", "availability", "fota"):
        assert not any(word in path for path in paths), word
    assert "/intl-app-gw/intl-app-car-control/api/heating-plans/query/list" in paths
    assert out["vital_signs"]["error"].startswith("DeepalApiError")
    assert len(out["heating_plans"]["rows"]) < 10  # lists trimmed
    assert "Secret" not in json.dumps(out)
    assert set(out["shares_list"]) == {"shape"}
    path, payload, kwargs = client.calls[-1]
    assert path.endswith("/getProtocolTypeByCarId")
    assert kwargs["base_url"] == "https://sda.example"
    assert payload == {"vehicleId": "CAR1", "carId": "CAR1"}


def test_energy_stats_probe_tries_both_gateway_prefixes_and_hides_ranking_values():
    def answer(path):
        if path.endswith("one-year-energy-info"):
            return DeepalApiError("COMMON_1_1_01_001")
        if path.endswith("energy-rank"):
            return {"rank": 12, "nickName": "SomeoneElse"}
        return {"totalKwh": 42.5, "list": list(range(9))}

    client = make_client(answer)
    out = run(client.probe_energy_stats("CAR1", "VIN1"))
    paths = [path for path, _, _ in client.calls]
    assert len(paths) == 12  # six leaves, two prefixes each
    # ASEAN path on the SDA host...
    sda_calls = [(p, kw) for p, _, kw in client.calls if p.startswith("/app-apigw/data-api/api/")]
    assert len(sda_calls) == 6
    assert all(kw["base_url"] == "https://sda.example" for _, kw in sda_calls)
    # ...and the region gateway path on the regular host (no base_url override).
    appgw_calls = [(p, kw) for p, _, kw in client.calls if p.startswith("/intl-app-gw/data-api/api/")]
    assert len(appgw_calls) == 6
    assert all("base_url" not in kw for _, kw in appgw_calls)
    _, body, _ = client.calls[0]
    assert body["vehicleId"] == "CAR1" and body["carId"] == "CAR1" and body["vin"] == "VIN1"
    for variant in ("app_apigw", "appgw"):
        assert out["energy_stat"][variant]["totalKwh"] == 42.5
        assert len(out["energy_stat"][variant]["list"]) == 6  # five kept plus a "more" note
        assert "error" in out["one_year"][variant]
    assert "SomeoneElse" not in json.dumps(out["energy_rank"])
