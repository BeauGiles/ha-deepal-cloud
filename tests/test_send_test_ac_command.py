"""The deepal.send_test_ac_command service - experimental.

Lets a user try a raw, guessed "command" value against the air-conditioner
control endpoint, to test undocumented vendor command strings found in the
official app's code (rapid cooling/warming, pre-defrost, air purification).
Nothing in the integration sends anything but "command": "air" on its own.
"""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal import climate
from custom_components.deepal.api import DeepalApiError, DeepalClient, DeepalCommandAuthError

# --- api.py: control_air_conditioner's command override --------------------


def make_recording_client():
    client = object.__new__(DeepalClient)
    client.calls = []

    async def fake_signed_command(**kwargs):
        client.calls.append(kwargs)
        return "cmd"

    client._signed_command = fake_signed_command
    return client


class TestControlAirConditionerCommandOverride:
    def test_defaults_to_air(self):
        client = make_recording_client()
        asyncio.run(client.control_air_conditioner(vehicle_id="1", enabled=True, target_temp_c=21.0))
        assert client.calls[0]["payload"]["command"] == "air"

    def test_raw_command_overrides_the_default(self):
        client = make_recording_client()
        asyncio.run(
            client.control_air_conditioner(vehicle_id="1", enabled=True, target_temp_c=21.0, command="defrost")
        )
        assert client.calls[0]["payload"]["command"] == "defrost"
        # Everything else is untouched - this is a drop-in override, not a
        # different code path.
        assert client.calls[0]["payload"]["enabled"] is True


# --- climate.py: DeepalClimate.async_send_test_ac_command -------------------


class _FakeClient:
    def __init__(self):
        self.calls = []
        self.commands_enabled = True

    async def control_air_conditioner(self, **kwargs):
        self.calls.append(kwargs)
        return "cmd"


class _FakeCoordinator:
    vehicle_id = "123"

    def __init__(self, *, mqtt=False, mqtt_commands_supported=False, condition=None):
        self.vehicle_uses_mqtt = mqtt
        self.mqtt_commands_supported = mqtt_commands_supported
        self.client = _FakeClient()
        self.data = {"condition": condition or {}}


def _entity(coordinator):
    entity = climate.DeepalClimate(coordinator)
    entity.coordinator = coordinator
    entity.async_execute_command = lambda send_command, **_: send_command()
    return entity


class TestSendTestAcCommand:
    def test_sends_the_raw_command_with_ac_on(self):
        coordinator = _FakeCoordinator(condition={"hvac": {"remoteTemp": 220}})
        entity = _entity(coordinator)
        asyncio.run(entity.async_send_test_ac_command("rapid_cool"))
        kwargs = coordinator.client.calls[0]
        assert kwargs["command"] == "rapid_cool"
        assert kwargs["enabled"] is True
        assert kwargs["target_temp_c"] == 22.0

    def test_falls_back_to_21c_with_no_known_target(self):
        coordinator = _FakeCoordinator(condition={})
        entity = _entity(coordinator)
        asyncio.run(entity.async_send_test_ac_command("defrost"))
        assert coordinator.client.calls[0]["target_temp_c"] == 21

    def test_rejected_for_an_mqtt_vehicle(self):
        coordinator = _FakeCoordinator(mqtt=True, mqtt_commands_supported=True)
        entity = _entity(coordinator)
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity.async_send_test_ac_command("defrost"))
        assert coordinator.client.calls == []

    def test_rejected_when_commands_are_not_supported(self):
        coordinator = _FakeCoordinator(mqtt=True, mqtt_commands_supported=False)
        entity = _entity(coordinator)
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity.async_send_test_ac_command("defrost"))
        assert coordinator.client.calls == []

    def test_api_error_raises_a_clear_message(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)

        async def failing(**kwargs):
            raise DeepalApiError("boom")

        coordinator.client.control_air_conditioner = failing
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity.async_send_test_ac_command("defrost"))

    def test_auth_error_requests_reauth(self):
        coordinator = _FakeCoordinator()
        entity = _entity(coordinator)
        calls = []
        entity.raise_command_reauth_required = lambda err: calls.append(err) or (_ for _ in ()).throw(
            climate.HomeAssistantError("reauth required")
        )

        async def failing(**kwargs):
            raise DeepalCommandAuthError("expired")

        coordinator.client.control_air_conditioner = failing
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity.async_send_test_ac_command("defrost"))
        assert len(calls) == 1


class TestRegisterSendTestAcCommand:
    def test_no_active_platform_does_not_raise(self):
        # Mirrors switch.py's _async_register_set_charge_window: nothing to
        # register against outside an active entity platform, so this is a
        # no-op either way.
        climate._async_register_send_test_ac_command()
