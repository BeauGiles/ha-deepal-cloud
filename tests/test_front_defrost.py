"""Front defrost switch - experimental, REST (S07) only.

Request shape ported from Sunek0/ha-deepal-alternative (MIT): unconfirmed
end-to-end on a real car, but built on the same signed-command pattern
already proven for doors/windows/trunk.
"""

from __future__ import annotations

import asyncio
import types

import pytest

from custom_components.deepal import switch
from custom_components.deepal.api import DeepalApiError, DeepalClient, DeepalCommandAuthError

# --- api.py: control_defrost's payload shape ---------------------------------


def make_recording_client():
    client = object.__new__(DeepalClient)
    client.calls = []

    async def fake_signed_command(**kwargs):
        client.calls.append(kwargs)
        return "cmd"

    client._signed_command = fake_signed_command
    return client


class TestControlDefrost:
    def test_sends_the_defrost_command(self):
        client = make_recording_client()
        asyncio.run(client.control_defrost(vehicle_id="1", enabled=True))
        kwargs = client.calls[0]
        assert kwargs["path"] == "/intl-app-gw/intl-app-car-control/api/control/defrost"
        assert kwargs["payload"] == {"command": "defrost", "enabled": True}
        assert kwargs["sign_omit_keys"] == {"command", "rcToken"}

    def test_enabled_false_is_passed_through(self):
        client = make_recording_client()
        asyncio.run(client.control_defrost(vehicle_id="1", enabled=False))
        assert client.calls[0]["payload"]["enabled"] is False


# --- switch.py: DeepalFrontDefrostSwitch -------------------------------------


class _FakeClient:
    def __init__(self):
        self.calls = []

    async def control_defrost(self, **kwargs):
        self.calls.append(kwargs)
        return "cmd"


class _FakeCoordinator:
    vehicle_id = "123"

    def __init__(self, *, defrost_status=None):
        self.vehicle_uses_mqtt = False
        self.client = _FakeClient()
        self.data = {"condition": {"hvac": {"defrostStatus": defrost_status}}}


def _entity(coordinator):
    entity = switch.DeepalFrontDefrostSwitch(coordinator)
    entity.coordinator = coordinator
    entity.async_execute_command = lambda send_command, **_: send_command()
    return entity


class TestFrontDefrostSwitch:
    def test_is_on_reads_defrost_status(self):
        assert _entity(_FakeCoordinator(defrost_status=1)).is_on is True
        assert _entity(_FakeCoordinator(defrost_status=0)).is_on is False
        assert _entity(_FakeCoordinator(defrost_status=None)).is_on is None

    def test_turn_on_sends_enabled_true(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)
        asyncio.run(entity.async_turn_on())
        assert coordinator.client.calls[0] == {"vehicle_id": "123", "enabled": True}

    def test_turn_off_sends_enabled_false(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)
        asyncio.run(entity.async_turn_off())
        assert coordinator.client.calls[0] == {"vehicle_id": "123", "enabled": False}

    def test_auth_error_requests_reauth(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)
        calls = []
        entity.raise_command_reauth_required = lambda err: calls.append(err) or (_ for _ in ()).throw(
            switch.HomeAssistantError("reauth required")
        )

        async def failing(**kwargs):
            raise DeepalCommandAuthError("expired")

        coordinator.client.control_defrost = failing
        with pytest.raises(switch.HomeAssistantError):
            asyncio.run(entity.async_turn_on())
        assert len(calls) == 1

    def test_api_error_raises_a_clear_message(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)

        async def failing(**kwargs):
            raise DeepalApiError("boom")

        coordinator.client.control_defrost = failing
        with pytest.raises(switch.HomeAssistantError):
            asyncio.run(entity.async_turn_on())


class TestFrontDefrostSetupGating:
    def test_created_for_rest_not_mqtt(self):
        rest_coordinator = types.SimpleNamespace(
            vehicle_id="123",
            vehicle_uses_mqtt=False,
            s05_charge_schedule_supported=False,
            mqtt_commands_supported=False,
            client=types.SimpleNamespace(commands_enabled=False),
        )
        mqtt_coordinator = types.SimpleNamespace(
            vehicle_id="123",
            vehicle_uses_mqtt=True,
            s05_charge_schedule_supported=False,
            mqtt_commands_supported=False,
            client=types.SimpleNamespace(commands_enabled=False),
        )
        added = {}

        def add_entities(entities):
            added["entities"] = entities

        entry = types.SimpleNamespace(runtime_data=rest_coordinator)
        asyncio.run(switch.async_setup_entry(None, entry, add_entities))
        assert any(isinstance(e, switch.DeepalFrontDefrostSwitch) for e in added["entities"])

        entry = types.SimpleNamespace(runtime_data=mqtt_coordinator)
        asyncio.run(switch.async_setup_entry(None, entry, add_entities))
        assert not any(isinstance(e, switch.DeepalFrontDefrostSwitch) for e in added["entities"])
