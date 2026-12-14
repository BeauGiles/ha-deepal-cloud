"""deepal.send_test_command - experimental generic signed-command sender (REST S07).

Lets an owner fire any raw signed command at any control endpoint from Home
Assistant, for probing undocumented REST commands (e.g. the corrected front
defrost) without a proxy. Unconfirmed and never sent by the integration itself.
"""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal.api import DeepalApiError, DeepalClient, _mqtt_condition_from_params


def make_recording_client():
    client = object.__new__(DeepalClient)
    client.calls = []

    async def fake_signed_command(**kwargs):
        client.calls.append(kwargs)
        return "cmd"

    client._signed_command = fake_signed_command
    return client


def make_recording_mqtt_client():
    client = object.__new__(DeepalClient)
    client.mqtt_calls = []

    async def fake_mqtt_command(vehicle_id, **kwargs):
        client.mqtt_calls.append({"vehicle_id": vehicle_id, **kwargs})
        return "mqttcmd"

    client._mqtt_command = fake_mqtt_command
    return client


class TestSendTestCommand:
    def test_suffix_path_is_prefixed_with_the_car_control_base(self):
        client = make_recording_client()
        asyncio.run(
            client.send_test_command(
                vehicle_id="1",
                path="control/defrost",
                payload={"command": "FRONT_DEFROST", "enabled": True},
            )
        )
        kwargs = client.calls[0]
        assert kwargs["path"] == "/intl-app-gw/intl-app-car-control/api/control/defrost"
        assert kwargs["payload"] == {"command": "FRONT_DEFROST", "enabled": True}
        assert kwargs["sign_omit_keys"] == {"command", "rcToken"}
        assert kwargs["serial_type"] == "1"

    def test_a_full_path_is_passed_through_unchanged(self):
        client = make_recording_client()
        asyncio.run(client.send_test_command(vehicle_id="1", path="/intl-app-gw/intl-app-car-control/api/control/doors"))
        assert client.calls[0]["path"] == "/intl-app-gw/intl-app-car-control/api/control/doors"
        assert client.calls[0]["payload"] == {}

    def test_a_leading_slash_suffix_is_not_double_prefixed(self):
        client = make_recording_client()
        asyncio.run(client.send_test_command(vehicle_id="1", path="charge/percentage", serial_type="2"))
        assert client.calls[0]["path"] == "/intl-app-gw/intl-app-car-control/api/charge/percentage"
        assert client.calls[0]["serial_type"] == "2"

    def test_the_caller_payload_is_not_mutated(self):
        client = make_recording_client()
        original = {"command": "x"}
        asyncio.run(client.send_test_command(vehicle_id="1", path="control/defrost", payload=original))
        client.calls[0]["payload"]["added"] = 1
        assert original == {"command": "x"}

    def test_an_empty_path_is_rejected(self):
        client = make_recording_client()
        with pytest.raises(DeepalApiError):
            asyncio.run(client.send_test_command(vehicle_id="1", path="  "))


class TestSendTestMqttCommand:
    def test_method_service_and_params_are_passed_through(self):
        client = make_recording_mqtt_client()
        asyncio.run(
            client.send_test_mqtt_command(
                vehicle_id="7",
                method="Cnr_SocChrgTarSet",
                service_code="Charge",
                params={"SocChrgTar": 80},
            )
        )
        call = client.mqtt_calls[0]
        assert call == {
            "vehicle_id": "7",
            "method": "Cnr_SocChrgTarSet",
            "service_code": "Charge",
            "params": {"SocChrgTar": 80},
            "encrypted": True,
            "skip_pin": False,
        }

    def test_params_default_to_empty(self):
        client = make_recording_mqtt_client()
        asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="Cnr_RemPwrUpSet", service_code="Pwr"))
        assert client.mqtt_calls[0]["params"] == {}

    def test_the_caller_params_are_not_mutated(self):
        client = make_recording_mqtt_client()
        original = {"SocChrgTar": 80}
        asyncio.run(
            client.send_test_mqtt_command(vehicle_id="7", method="Cnr_X", service_code="Charge", params=original)
        )
        client.mqtt_calls[0]["params"]["added"] = 1
        assert original == {"SocChrgTar": 80}

    def test_method_and_whitespace_are_stripped(self):
        client = make_recording_mqtt_client()
        asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="  Cnr_X  ", service_code="  Charge  "))
        call = client.mqtt_calls[0]
        assert call["method"] == "Cnr_X"
        assert call["service_code"] == "Charge"

    def test_skip_pin_is_passed_through_and_defaults_off(self):
        client = make_recording_mqtt_client()
        asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="Cnr_X", service_code="Charge"))
        assert client.mqtt_calls[0]["skip_pin"] is False
        asyncio.run(
            client.send_test_mqtt_command(vehicle_id="7", method="Cnr_X", service_code="Charge", skip_pin=True)
        )
        assert client.mqtt_calls[1]["skip_pin"] is True

    def test_an_empty_method_is_rejected(self):
        client = make_recording_mqtt_client()
        with pytest.raises(DeepalApiError):
            asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="  ", service_code="Charge"))

    def test_an_empty_service_code_is_rejected(self):
        client = make_recording_mqtt_client()
        with pytest.raises(DeepalApiError):
            asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="Cnr_X", service_code=" "))


class TestS07MqttTestCommand:
    def test_encrypted_is_passed_through(self):
        client = make_recording_mqtt_client()
        asyncio.run(
            client.send_test_mqtt_command(
                vehicle_id="7", method="Cnr_RR_ObjDrv", service_code="Door_Lock", encrypted=False
            )
        )
        assert client.mqtt_calls[0]["encrypted"] is False

    def test_encrypted_defaults_on(self):
        client = make_recording_mqtt_client()
        asyncio.run(client.send_test_mqtt_command(vehicle_id="7", method="Cnr_X", service_code="Charge"))
        assert client.mqtt_calls[0]["encrypted"] is True

    def test_plain_envelope_carries_the_command_as_json(self):
        payload = DeepalClient._mqtt_command_request_payload(
            "dev", "login", "0123456789abcdef", "dev_1",
            service_code="Door_Lock", method="Cnr_RR_ObjDrv", params={"MotCtrl": 1}, encrypted=False,
        )
        assert payload["e"] == 0
        assert payload["z"] == "unzip"
        assert payload["sers"] == [{"service_code": "Door_Lock", "command_code": "Cnr_RR_ObjDrv", "params": {"MotCtrl": 1}}]



def test_insulate_resistance_is_mapped_into_vehicle_status():
    condition = _mqtt_condition_from_params({"soc": 50, "insulateResistance": 3000})
    assert condition["vehicleStatus"]["insulateResistance"] == 3000
