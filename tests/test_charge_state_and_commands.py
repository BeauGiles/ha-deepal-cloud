"""Live charging flag labels, no resent signed commands, restored climate target."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal import api as api_module
from custom_components.deepal.api import DeepalApiError, _live_plug_state
from custom_components.deepal.climate import restored_target_c
from custom_components.deepal.sensor import _charge_status_state

PLUGGED = {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0}


@pytest.mark.parametrize(("flag", "status"), [(0, 1), (1, 6), (2, 1), (3, 1), (4, 1)])
def test_only_flag_1_is_charging(flag, status):
    assert _live_plug_state({**PLUGGED, "batteryChargeStatus": flag})["chargeStatus"] == status


def _condition(rest_status, flag, plugged=True):
    return {
        "charge": {"chargeStatus": rest_status, "chargeConStatus": 3 if plugged else 0, "dcChargeGunConnectStatus": 0},
        "rawMqtt": {"batteryChargeStatus": flag},
    }


@pytest.mark.parametrize(
    ("flag", "label"),
    [(3, "Paused"), (2, "Charge Complete"), (4, "Waiting"), (0, "Not Charging")],
)
def test_charging_status_names_why_a_plugged_car_isnt_charging(flag, label):
    assert _charge_status_state(_condition(1, flag)) == label


def test_a_solar_pause_is_no_longer_charge_complete():
    # 2026-12-17: REST said 0 (Charge Complete) at each solar pause.
    assert _charge_status_state(_condition(0, 3)) == "Paused"


def test_charging_wins_and_unplugged_ignores_a_stale_flag():
    assert _charge_status_state(_condition(6, 3)) == "Charging"
    assert _charge_status_state(_condition(1, 3, plugged=False)) == "Not Charging"
    assert _charge_status_state({"charge": {"chargeStatus": 0, "chargeConStatus": 3}}) == "Charge Complete"


@pytest.mark.parametrize("reused_token", [False, True])
def test_a_signed_command_is_never_resent_after_a_network_error(monkeypatch, reused_token):
    calls = []

    async def post(self, path, payload=None, **kwargs):
        calls.append(kwargs.get("retry", True))
        raise DeepalApiError("Deepal request failed: timeout")

    async def serial(self, serial_type):
        return "serial"

    monkeypatch.setattr(api_module.DeepalClient, "commands_enabled", property(lambda self: True))
    monkeypatch.setattr(api_module.DeepalClient, "_post", post)
    monkeypatch.setattr(api_module.DeepalClient, "get_serial_data", serial)
    monkeypatch.setattr(api_module.DeepalClient, "decrypt_seriral_no", lambda self, data: "sn")
    monkeypatch.setattr(api_module.DeepalClient, "sign_payload", lambda self, payload, omit_keys=None: "sig")
    client = object.__new__(api_module.DeepalClient)
    client.rc_token = "cached" if reused_token else None
    client.control_pin = "1234"

    async def check(self, pin):
        self.rc_token = "fresh"

    monkeypatch.setattr(api_module.DeepalClient, "check_control_code", check)
    with pytest.raises(DeepalApiError, match="may or may not have run"):
        asyncio.run(
            client._signed_command(path="/x", vehicle_id="v", payload={}, require_rc_token=True)
        )
    # One attempt, with the transport retry off: a cached rcToken isn't swapped and resent either.
    assert calls == [False]


@pytest.mark.parametrize(("saved", "restored"), [(22.5, 22.5), (18, 18.0), (40, None), ("x", None), (None, None)])
def test_restored_target(saved, restored):
    assert restored_target_c(saved) == restored


@pytest.mark.parametrize(("chrg_sts", "label"), [(5, "Paused"), (8, "Waiting"), (1, "Not Charging")])
def test_s05_charging_status_names(chrg_sts, label):
    condition = {"charge": {"chargeStatus": 1, "chargeConStatus": 3}, "rawMqtt": {"ChrgSts": chrg_sts}}
    assert _charge_status_state(condition) == label
