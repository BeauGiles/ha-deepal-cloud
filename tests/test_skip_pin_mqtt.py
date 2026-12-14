"""The skip_pin option on the MQTT test-command harness.

The published MQTT command is signed with the per-session secret_key, not the
control PIN, so skip_pin fires one without the check_control_code precondition
(security-code/get-status), to probe whether the S07 acts on MQTT when the PIN
gate refuses. The wake-only path never involved the PIN and is unaffected.
"""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal.api import DeepalClient


class _Sentinel(Exception):
    """Raised by the stubbed _mqtt_config to stop the exchange after the PIN gate."""


def make_client(*, control_pin="1234"):
    client = object.__new__(DeepalClient)
    client.enable_commands = True
    client._private_key = object()
    client.rc_token = None
    client.control_pin = control_pin
    client.pin_checks: list[str] = []

    async def check_control_code(pin):
        client.pin_checks.append(pin)
        return "rc"

    async def mqtt_config(vehicle_id):
        raise _Sentinel

    client.check_control_code = check_control_code
    client._mqtt_config = mqtt_config
    return client


def run_exchange(client, **kwargs):
    return asyncio.run(
        client._mqtt_command_exchange(
            "v1", service_code="Door_Lock", method="Cnr_Sys_RKESeekCar", params={}, **kwargs
        )
    )


class TestSkipPin:
    def test_the_pin_is_checked_by_default(self):
        client = make_client()
        with pytest.raises(_Sentinel):  # stops right after the gate
            run_exchange(client)
        assert client.pin_checks == ["1234"]

    def test_skip_pin_skips_the_pin_check(self):
        client = make_client()
        with pytest.raises(_Sentinel):
            run_exchange(client, skip_pin=True)
        assert client.pin_checks == []  # the exchange went on without it

    def test_skip_pin_still_requires_commands_enabled(self):
        client = make_client()
        client.enable_commands = False
        with pytest.raises(Exception, match="Remote commands"):
            run_exchange(client, skip_pin=True)
        assert client.pin_checks == []

    def test_no_pin_configured_means_no_check_either_way(self):
        client = make_client(control_pin=None)
        client.rc_token = "rc"  # keep commands_available true without a PIN
        with pytest.raises(_Sentinel):
            run_exchange(client)
        assert client.pin_checks == []

    def test_wake_only_never_checks_the_pin(self):
        client = make_client()
        with pytest.raises(_Sentinel):
            run_exchange(client, wake_only=True)
        assert client.pin_checks == []
