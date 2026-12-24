"""The diagnostics download is posted publicly in issues: it must not leak secrets."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from custom_components.deepal import diagnostics

SECRETS = {
    "access": "ACCESSTOKEN-abc123",
    "refresh": "REFRESHTOKEN-def456",
    "cac": "CACTOKEN-ghi789",
    "rc": "RCTOKEN-jkl012",
    "pin": "482915",
    "pem": "-----BEGIN PRIVATE KEY-----MIIEvQIBADANBgkq",
    "device": "DEVICEID-mno345",
    "user": "USERID-pqr678",
    "ca_user": "CAUSERID-stu901",
    "cac_user": "CACUSERID-vwx234",
    "vehicle": "VEHICLEID-yza567",
    "car_id": "CARID-bcd890",
    "vin": "LDP0000VINSECRET1",
    "plate": "ABC123PLATE",
    "img": "https://img.example/PRIVATEIMAGE.png",
    "email": "owner@example.com",
}


def _redact_data(data, to_redact):
    """Same behaviour as Home Assistant's async_redact_data."""
    if isinstance(data, list):
        return [_redact_data(item, to_redact) for item in data]
    if not isinstance(data, dict):
        return data
    return {
        key: "**REDACTED**" if key in to_redact else _redact_data(value, to_redact)
        for key, value in data.items()
    }


def _entry():
    coordinator = SimpleNamespace(
        client=SimpleNamespace(
            commands_enabled=True,
            country="AU",
            base_url="https://m.iov.changanauto.sg",
            sda_base_url="https://prod-m.sda.changanauto.sg",
            gateway_prefix="/appgw",
            # As produced by DeepalClient._mqtt_topic_summary (device ids already hidden).
            last_mqtt_model_code="SC6464AAKBEV",
            last_mqtt_topics=[{"msgType": "properties", "pub": ["$vdp/[redacted]/properties/get/req"], "sub": []}],
        ),
        data={
            "vehicle": {
                "protocolType": "SDA-MQTT",
                "carId": SECRETS["car_id"],
                "vin": SECRETS["vin"],
                "plateNumber": SECRETS["plate"],
                "imgUrl": SECRETS["img"],
            },
            "condition": {
                "vehicleStatus": {"soc": 61},
                "rawSda": {
                    "BcuSoc": 61,
                    "vin": SECRETS["vin"],
                    "plateNumber": SECRETS["plate"],
                    "Lat": "-33.86",
                    "Lng": "151.20",
                    "SomeUnknownSignal": 7,
                },
            },
            "ota": None,
        },
        last_update_success=True,
        refresh_failure_count=0,
        last_refresh_failure=None,
        update_interval="0:01:00",
        mqtt_fallback_active=False,
        _mqtt_failures=0,
        _mqtt_last_error=None,
    )
    return SimpleNamespace(
        runtime_data=coordinator,
        data={
            "access_token": SECRETS["access"],
            "refresh_token": SECRETS["refresh"],
            "cac_token": SECRETS["cac"],
            "rc_token": SECRETS["rc"],
            "control_pin": SECRETS["pin"],
            "private_key_pem": SECRETS["pem"],
            "device_id": SECRETS["device"],
            "user_id": SECRETS["user"],
            "ca_user_id": SECRETS["ca_user"],
            "cac_user_id": SECRETS["cac_user"],
            "vehicle_id": SECRETS["vehicle"],
            "email": SECRETS["email"],
            "country": "AU",
        },
        options={"control_pin": SECRETS["pin"], "enable_commands": True},
    )


@pytest.fixture
def report(monkeypatch):
    async def get_integration(hass, domain):
        return SimpleNamespace(version="0.4.0")

    monkeypatch.setattr(diagnostics, "async_redact_data", _redact_data)
    monkeypatch.setattr(diagnostics, "async_get_integration", get_integration)
    return asyncio.run(diagnostics.async_get_config_entry_diagnostics(None, _entry()))


def test_no_secret_value_appears_anywhere(report):
    text = json.dumps(report, default=str)
    leaked = {name: value for name, value in SECRETS.items() if value in text}
    assert not leaked, f"leaked into diagnostics: {sorted(leaked)}"


def test_coordinates_in_raw_signals_are_redacted(report):
    raw = report["raw_sda"]
    assert raw.get("Lat") != "-33.86"
    assert raw.get("Lng") != "151.20"


def test_still_useful_for_debugging(report):
    assert report["integration_version"] == "0.4.0"
    assert report["detection"]["protocol_type"] == "SDA-MQTT"
    assert report["detection"]["country"] == "AU"
    assert report["detection"]["mqtt_model_code"] == "SC6464AAKBEV"  # a model code, not an identifier
    assert report["raw_sda"]["BcuSoc"] == 61  # harmless signals are kept
    assert "SomeUnknownSignal" in report["unmapped_signals"]


def _rest_entry(client_extra):
    entry = _entry()
    coordinator = entry.runtime_data
    coordinator.vehicle_id = SECRETS["vehicle"]
    coordinator.data["vehicle"] = {"protocolType": "REST", "carId": SECRETS["car_id"], "vin": SECRETS["vin"]}
    coordinator.data["condition"] = {"vehicleStatus": {"soc": 61}}
    for name, value in client_extra.items():
        setattr(coordinator.client, name, value)
    return entry


def _run(monkeypatch, entry):
    async def get_integration(hass, domain):
        return SimpleNamespace(version="0.4.0")

    monkeypatch.setattr(diagnostics, "async_redact_data", _redact_data)
    monkeypatch.setattr(diagnostics, "async_get_integration", get_integration)
    return asyncio.run(diagnostics.async_get_config_entry_diagnostics(None, entry))


def test_probes_report_data_and_failures_without_leaking(monkeypatch):
    async def function_config(vehicle_id, v2=False):
        if v2:
            raise RuntimeError("Deepal API error: APP_X_1 not found")
        return {"functions": ["seat_heat"], "vin": SECRETS["vin"]}

    async def condition_v2(vehicle_id):
        return {"vehicleStatus": {"soc": 61}, "vehicleId": SECRETS["vehicle"]}

    async def departure_plans(vehicle_id):
        return {"planList": [], "vehicleId": SECRETS["vehicle"]}

    async def ota_check_latest_version(vehicle_id):
        return {"hasNewVersion": False}

    entry = _rest_entry(
        {
            "probe_function_config": function_config,
            "probe_condition_v2": condition_v2,
            "probe_departure_plans": departure_plans,
            "probe_ota_check_latest_version": ota_check_latest_version,
        }
    )
    report = _run(monkeypatch, entry)
    probes = report["endpoint_probes"]
    assert probes["function_config"]["ok"] is True
    assert probes["function_config"]["data"]["functions"] == ["seat_heat"]
    assert probes["function_config_v2"]["ok"] is False
    assert "RuntimeError" in probes["function_config_v2"]["error"]
    assert probes["condition_v2"]["ok"] is True
    assert probes["departure_plans"]["ok"] is True
    assert probes["departure_plans"]["data"]["planList"] == []
    assert probes["ota_check_latest_version"]["ok"] is True
    # These three looked like reads but turned out to be unsigned attempts at
    # real car-control commands (see issue #74) - removed, not just failing.
    assert "fota_plan" not in probes
    assert "charge_validity" not in probes
    assert "departure_plans_validity" not in probes
    assert "ota_current_version" not in probes  # promoted out of the probe dict
    text = json.dumps(report, default=str)
    assert SECRETS["vin"] not in text
    assert SECRETS["vehicle"] not in text


def test_firmware_version_is_reported_directly_not_as_a_probe(monkeypatch):
    entry = _rest_entry({})
    entry.runtime_data.data["firmware_version"] = "Deepal OS 2.5.2.1"
    report = _run(monkeypatch, entry)
    assert report["firmware_version"] == "Deepal OS 2.5.2.1"


def test_new_read_probes_are_wired_up(monkeypatch):
    async def function_config(vehicle_id, v2=False):
        return {"functions": []}

    async def charge_plans(vehicle_id):
        return {"plans": []}

    async def car_detail(vehicle_id):
        return {"trim": "Long Range"}

    entry = _rest_entry(
        {
            "probe_function_config": function_config,
            "probe_charge_plans": charge_plans,
            "probe_car_detail": car_detail,
        }
    )
    probes = _run(monkeypatch, entry)["endpoint_probes"]
    assert probes["charge_plans"]["ok"] is True
    assert probes["charge_plans"]["data"] == {"plans": []}
    assert probes["car_detail"]["ok"] is True
    # Guessed payload, unconfirmed shape - missing client methods just fail cleanly.
    assert probes["car_vehicle_model"]["ok"] is False
    assert probes["car_setting"]["ok"] is False
    assert probes["shares_vehicle_permissions"]["ok"] is False


def _mqtt_entry(client_extra):
    """A plain S05 (MQTT, not SDA-MQTT) config entry."""
    entry = _entry()
    coordinator = entry.runtime_data
    coordinator.vehicle_id = SECRETS["vehicle"]
    coordinator.data["vehicle"] = {"protocolType": "MQTT", "carId": SECRETS["car_id"], "vin": SECRETS["vin"]}
    coordinator.data["condition"] = {"vehicleStatus": {"soc": 61}}
    for name, value in client_extra.items():
        setattr(coordinator.client, name, value)
    return entry


def test_probes_now_run_for_s05_too(monkeypatch):
    """S05 used to be skipped entirely; these REST endpoints look account/vehicle-level,
    not tied to the live MQTT transport, but nobody has confirmed that on a real S05."""

    async def function_config(vehicle_id, v2=False):
        return {"functions": []}

    entry = _mqtt_entry({"probe_function_config": function_config})
    probes = _run(monkeypatch, entry)["endpoint_probes"]
    assert probes["function_config"]["ok"] is True


def _sda_entry(client_extra):
    entry = _entry()
    entry.runtime_data.vehicle_id = SECRETS["vehicle"]
    for name, value in client_extra.items():
        setattr(entry.runtime_data.client, name, value)
    return entry


def test_s07_probes_not_run_for_e07(monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("S07 probes must not run for an E07")

    async def probe_sda(vehicle_id, path):
        return {}

    report = _run(monkeypatch, _sda_entry({"probe_function_config": boom, "probe_condition_v2": boom, "probe_sda": probe_sda}))
    assert set(report["endpoint_probes"]) == {
        "function_list",
        "last_event",
        "mqtt_server_config",
        "ota_task",
        "ota_progress",
        "ota_history",
        "ota_resource_list",
        "vin_charge_list",
        "vin_charge_status",
        "my_car_list",
        "my_device_list",
        "car_auth_list",
        "pin_status",
        "condition_latest",
        "car_online_status",
        "condition_v2",
        "ota_task_new",
        "parking_photo",
        "car_profile",
        "cma_app_reads",
    }


def test_e07_probes_report_function_list_but_only_shape_of_sensitive_ones(monkeypatch):
    async def probe_sda(vehicle_id, path):
        if path.endswith("get-function"):
            return {"functions": ["window", "trunk"], "vin": SECRETS["vin"]}
        if path.endswith("get-mqtt-server-config"):
            return {"host": "broker.example.com", "password": "BROKERPASSWORD123", "port": 8883}
        raise RuntimeError("404 not found")

    report = _run(monkeypatch, _sda_entry({"probe_sda": probe_sda}))
    probes = report["endpoint_probes"]
    assert probes["function_list"]["data"]["functions"] == ["window", "trunk"]
    assert probes["mqtt_server_config"]["shape_only"] is True
    shape = probes["mqtt_server_config"]["data"]
    assert shape["host"] == "str" and shape["port"] == "int"  # types only, never values
    assert "password" in shape
    assert probes["last_event"]["ok"] is False
    text = json.dumps(report, default=str)
    for secret in ("BROKERPASSWORD123", "broker.example.com", SECRETS["vin"]):
        assert secret not in text


def test_e07_probes_send_the_car_id_under_both_names():
    from custom_components.deepal.api import DeepalClient
    from custom_components.deepal.probes import SDA_SHAPE_ONLY_PROBES

    client = object.__new__(DeepalClient)
    client.sda_base_url = "https://sda.example"
    client._headers = dict
    sent = {}

    async def fake_post(path, **kwargs):
        sent.update(kwargs)
        return {}

    client._post = fake_post
    asyncio.run(client.probe_sda("v1", "/app-apigw/x"))

    assert sent["query"] == {"car_id": "v1", "carId": "v1"}  # the app's own screens use car_id
    assert sent["method"] == "GET"
    assert "condition_latest" in SDA_SHAPE_ONLY_PROBES  # it may hold the position


@pytest.mark.parametrize(
    "probe", ["probe_condition_v2", "probe_charge_plans", "probe_car_detail", "probe_car_vehicle_model", "probe_car_setting"]
)
def test_failing_rest_probes_also_send_car_id(probe):
    from custom_components.deepal.api import DeepalClient

    client = object.__new__(DeepalClient)
    sent = []

    async def fake_post(path, payload=None, **kwargs):
        sent.append(payload)
        return {}

    client._post = fake_post
    asyncio.run(getattr(client, probe)("v1"))

    assert sent[0]["vehicleId"] == "v1" and sent[0]["carId"] == "v1"


def test_shape_of_hides_values():
    from custom_components.deepal.probes import shape_of

    assert shape_of({"a": [{"b": 1}, {"b": 2}], "c": None, "d": []}) == {"a": [{"b": "int"}], "c": "NoneType", "d": []}


def test_e07_ota_probes_report_values_trim_history_and_strip_url_queries(monkeypatch):
    calls = []

    async def probe_sda(vehicle_id, path):
        calls.append(path)
        if path.endswith("ota/get-task"):
            return {"upgradeStatus": 2, "version": "1.2.3", "vin": SECRETS["vin"], "pkg": "https://cdn.example.com/p.zip?sign=SIGNEDSECRET#frag"}
        if path.endswith("ota/get-progress"):
            return {"progress": 40}
        if path.endswith("ota/get-upgrade-history"):
            return {"records": [{"version": f"v{n}"} for n in range(12)]}
        return {}

    report = _run(monkeypatch, _sda_entry({"probe_sda": probe_sda}))
    probes = report["endpoint_probes"]
    assert probes["ota_task"]["data"]["upgradeStatus"] == 2  # real values, so enums can be learned
    assert probes["ota_task"]["data"]["pkg"] == "https://cdn.example.com/p.zip"
    assert probes["ota_progress"]["data"] == {"progress": 40}
    records = probes["ota_history"]["data"]["records"]
    assert len(records) == 6 and records[-1] == "... 7 more not shown"
    assert any(path.endswith("ota/get-task") for path in calls)
    text = json.dumps(report, default=str)
    assert "SIGNEDSECRET" not in text and SECRETS["vin"] not in text


def test_trim_lists_and_strip_url_queries():
    from custom_components.deepal.probes import strip_url_queries, trim_lists

    assert trim_lists([1, 2, 3], limit=5) == [1, 2, 3]
    assert trim_lists({"a": [1, 2, 3, 4]}, limit=2) == {"a": [1, 2, "... 2 more not shown"]}
    assert strip_url_queries({"u": ["http://x/y?a=1", "not a url?x=1", 5]}) == {"u": ["http://x/y", "not a url?x=1", 5]}


def test_condition_v2_style_lists_are_redacted_by_signal_name():
    """condition v2 names each value in attrCode, so key-based rules miss it (beta19 leak)."""
    from custom_components.deepal.api import _redact_for_log, _redact_signals

    private = {
        "lat": "-12.3456789",
        "lng": "123.4567891",
        "alti": "12.5",
        "heading": "271",
        "gpsTime": "2026-01-02 03:04:05",
        "carLocationLatitude": "-23.4567891",
        "carLocationLongitude": "134.5678912",
        "iccid": "8961012345678901234",
        "parkingNumberData": "B2-117",
        "BCUBattTraceCodeN": "TRACE0001",
    }
    answer = {
        "basicCarCondition": {"tuid": "TUID-000111222", "vin": SECRETS["vin"], "carId": "1"},
        "serviceConditionList": [
            {
                "serviceCode": "car_condition",
                "serviceDetailList": [
                    {"attrCode": code, "attrName": "x", "realTimeCarCondition": value}
                    for code, value in {**private, "soc": "67", "keyLowPower": "0"}.items()
                ],
            }
        ],
    }
    for redact in (_redact_for_log, _redact_signals):
        text = json.dumps(redact(answer))
        for value in [*private.values(), "TUID-000111222", SECRETS["vin"]]:
            assert value not in text, value
        kept = {i["attrCode"]: i["realTimeCarCondition"] for i in redact(answer)["serviceConditionList"][0]["serviceDetailList"]}
        assert kept["soc"] == "67" and kept["keyLowPower"] == "0"  # ordinary signals stay readable
