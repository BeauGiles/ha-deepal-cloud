"""0.4.7-beta5: live overlay kept on every condition update, login refresh on
an MQTT token rejection, probes with live MQTT on, per-model options and
the Reconfigure login."""

from __future__ import annotations

import asyncio
import types

import pytest

from custom_components.deepal import config_flow as config_flow_module
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal import diagnostics
from custom_components.deepal.api import DeepalSessionInvalidated
from custom_components.deepal.const import (
    CONF_ACTIVE_REFRESH_INTERVAL,
    CONF_CONTROL_PIN,
    CONF_ENABLE_API_LOGGING,
    CONF_ENABLE_COMMANDS,
    CONF_ENABLE_LIVE_MQTT,
    CONF_ENABLE_LOCATION,
    CONF_LOW_TYRE_PRESSURE_KPA,
    CONF_QR_AUTH_URL,
    vehicle_reports_location,
    vehicle_supports_commands,
    vehicle_supports_live_mqtt,
)
from custom_components.deepal.coordinator import _keep_precise_odometer
from tests.test_s07_live_mqtt import REST_CONDITION, make_coordinator

S05 = {"protocolType": "MQTT"}
S07 = {"protocolType": "TLV"}
E07 = {"protocolType": "SDA-MQTT"}


class TestModelHelpers:
    @pytest.mark.parametrize(
        ("vehicle", "commands", "live", "location"),
        [(S05, True, True, True), (S07, True, True, True), (E07, False, False, False), ({"protocolType": "REST"}, True, False, False)],
    )
    def test_per_model(self, vehicle, commands, live, location):
        assert vehicle_supports_commands(vehicle) is commands
        assert vehicle_supports_live_mqtt(vehicle) is live
        assert vehicle_reports_location(vehicle) is location


class TestOverlayKeptOnEveryUpdate:
    def test_active_refresh_keeps_raw_mqtt_and_live_odometer(self):
        coordinator, captured = make_coordinator()
        coordinator._live_overlay = {"vehicleStatus": {"totalMileage": 18300.4}, "rawMqtt": {"a": 1}}
        coordinator._live_overlay_at_ms = 1  # older than the REST condition, so REST wins
        coordinator._async_set_condition(dict(REST_CONDITION))
        condition = captured["condition"]
        assert condition["rawMqtt"] == {"a": 1}
        assert condition["vehicleStatus"]["totalMileage"] == 18300.4
        assert condition["vehicleStatus"]["soc"] == 74

    def test_s05_condition_is_not_merged(self):
        coordinator, captured = make_coordinator(protocol="MQTT")
        coordinator._live_overlay = {"rawMqtt": {"a": 1}}
        coordinator._async_set_condition({"vehicleStatus": {"soc": 50}})
        assert "rawMqtt" not in captured["condition"]


class TestPreciseOdometer:
    def _condition(self, value):
        return {"vehicleStatus": {"totalMileage": value, "soc": 74}}

    def test_whole_km_rest_keeps_the_decimal(self):
        out = _keep_precise_odometer(self._condition(18333), {"vehicleStatus": {"totalMileage": 18333.3}})
        assert out["vehicleStatus"] == {"totalMileage": 18333.3, "soc": 74}

    def test_a_real_change_from_rest_wins(self):
        out = _keep_precise_odometer(self._condition(18337), {"vehicleStatus": {"totalMileage": 18333.3}})
        assert out["vehicleStatus"]["totalMileage"] == 18337

    @pytest.mark.parametrize("overlay", [{}, {"vehicleStatus": {}}, {"vehicleStatus": {"totalMileage": None}}])
    def test_no_live_value_changes_nothing(self, overlay):
        condition = self._condition(18333)
        assert _keep_precise_odometer(condition, overlay) is condition


class TestLoginRefreshOnTokenRejection:
    def _run(self, monkeypatch, refreshed: bool):
        coordinator, _ = make_coordinator()
        coordinator.vehicle_id = "v1"
        calls = {"stream": 0, "refresh": 0, "delays": []}

        async def fake_stream(vehicle_id, on_condition, duration=None, **kwargs):
            calls["stream"] += 1
            if calls["stream"] == 1:
                raise DeepalSessionInvalidated("getConnConf: APIGW_-1_7_01_004 invalided token")
            raise asyncio.CancelledError

        async def fake_refresh():
            calls["refresh"] += 1
            return refreshed

        async def fake_sleep(delay):
            calls["delays"].append(delay)

        coordinator.client = types.SimpleNamespace(mqtt_live_condition_stream=fake_stream)
        coordinator._async_refresh_session_once = fake_refresh
        monkeypatch.setattr(coordinator_module.asyncio, "sleep", fake_sleep)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(coordinator._async_live_mqtt_loop())
        return calls

    def test_refreshes_the_login_and_reconnects_straight_away(self, monkeypatch):
        calls = self._run(monkeypatch, refreshed=True)
        assert calls["refresh"] == 1
        assert calls["delays"] == [coordinator_module.MQTT_LIVE_RECONNECT_DELAY]

    def test_backs_off_when_no_refresh_happened(self, monkeypatch):
        calls = self._run(monkeypatch, refreshed=False)
        assert calls["delays"] == [coordinator_module.MQTT_LIVE_ERROR_BACKOFF_BASE]


class TestProbesWithLiveMqtt:
    def test_rest_plus_live_mqtt_runs_the_probes(self):
        class Client:
            def __getattr__(self, name):
                async def probe(*args, **kwargs):
                    return {"probe": name}

                return probe

        result = asyncio.run(diagnostics._run_probes(Client(), "v1", source="rest + live mqtt"))
        assert "skipped" not in result
        assert result["car_detail"]["ok"] is True

    @staticmethod
    def _client():
        class Client:
            def __getattr__(self, name):
                async def probe(*args, **kwargs):
                    return {"probe": name}

                return probe

        return Client()

    @pytest.mark.parametrize("source", ["mqtt", "rest (mqtt fallback)"])
    def test_s05_also_probes_its_ota_status_and_version(self, source):
        result = asyncio.run(diagnostics._run_probes(self._client(), "v1", source=source))
        assert result["ota_upgrade_status"] == {"ok": True, "data": {"probe": "ota_status"}}
        assert result["ota_current_version"] == {"ok": True, "data": {"probe": "ota_current_version"}}

    def test_s07_does_not_repeat_the_ota_reads(self):
        result = asyncio.run(diagnostics._run_probes(self._client(), "v1", source="rest + live mqtt"))
        assert "ota_upgrade_status" not in result
        assert "ota_current_version" not in result


class _Vol:
    """Stand-in for voluptuous that keeps field names readable."""

    @staticmethod
    def Optional(key, default=None, description=None):  # noqa: N802
        return key

    Required = Optional

    @staticmethod
    def Schema(fields):  # noqa: N802
        return fields


def _options_flow(monkeypatch, vehicle, options=None):
    monkeypatch.setattr(config_flow_module, "vol", _Vol)
    flow = object.__new__(config_flow_module.DeepalOptionsFlow)
    coordinator = types.SimpleNamespace(data={"vehicle": vehicle} if vehicle is not None else None)
    flow.config_entry = types.SimpleNamespace(data={}, options=options or {}, runtime_data=coordinator)
    shown = {}
    flow.async_show_form = lambda **kwargs: shown.update(kwargs) or "form"
    flow.async_create_entry = lambda **kwargs: kwargs
    return flow, shown


SCAN = config_flow_module.CONF_SCAN_INTERVAL  # a stub under test, a string in HA

ALL_FIELDS = {
    SCAN,
    CONF_ACTIVE_REFRESH_INTERVAL,
    "parked_refresh_minutes",
    CONF_CONTROL_PIN,
    CONF_ENABLE_COMMANDS,
    CONF_ENABLE_API_LOGGING,
    CONF_ENABLE_LIVE_MQTT,
    CONF_LOW_TYRE_PRESSURE_KPA,
    CONF_ENABLE_LOCATION,
    "look_up_parked_address",
    CONF_QR_AUTH_URL,
}


class TestPerModelOptions:
    def _fields(self, monkeypatch, vehicle):
        flow, shown = _options_flow(monkeypatch, vehicle)
        asyncio.run(flow.async_step_init())
        return set(shown["data_schema"])

    def test_unknown_shows_everything(self, monkeypatch):
        assert self._fields(monkeypatch, None) == ALL_FIELDS

    def test_s05_has_no_vehicle_refresh_interval(self, monkeypatch):
        # beta11: the S05 gets fresh data over MQTT, so the interval did nothing.
        from custom_components.deepal.const import CONF_ACTIVE_REFRESH_INTERVAL

        assert self._fields(monkeypatch, S05) == ALL_FIELDS - {CONF_ACTIVE_REFRESH_INTERVAL, "parked_refresh_minutes"}

    def test_s07_has_no_location_qr(self, monkeypatch):
        # beta7: the S07 shares its position without a QR step.
        assert self._fields(monkeypatch, S07) == ALL_FIELDS - {CONF_QR_AUTH_URL}

    def test_e07_hides_what_does_nothing(self, monkeypatch):
        assert self._fields(monkeypatch, E07) == {SCAN, CONF_ENABLE_API_LOGGING, CONF_LOW_TYRE_PRESSURE_KPA}

    def test_no_reauthenticate_tickbox(self, monkeypatch):
        assert "reauthenticate" not in self._fields(monkeypatch, S07)

    def test_hidden_values_are_kept_on_save(self, monkeypatch):
        stored = {CONF_ENABLE_LIVE_MQTT: True, CONF_CONTROL_PIN: "1234", CONF_ENABLE_COMMANDS: False}
        flow, _ = _options_flow(monkeypatch, E07, options=stored)
        result = asyncio.run(flow.async_step_init({"scan_interval": 120, CONF_ENABLE_API_LOGGING: False}))
        assert result["data"] == {**stored, "scan_interval": 120, CONF_ENABLE_API_LOGGING: False}

    def test_pin_is_a_plain_text_field(self, monkeypatch):
        flow, shown = _options_flow(monkeypatch, S07)
        asyncio.run(flow.async_step_init())
        assert shown["data_schema"][CONF_CONTROL_PIN] is str


class TestReconfigure:
    def test_starts_the_login_for_the_same_entry(self):
        flow = object.__new__(config_flow_module.DeepalConfigFlow)
        entry = types.SimpleNamespace(data={"vehicle_id": "v1"})
        flow._get_reconfigure_entry = lambda: entry
        flow.context = {}

        async def fake_user(user_input=None):
            return "login"

        flow.async_step_user = fake_user
        assert asyncio.run(flow.async_step_reconfigure()) == "login"
        assert flow._reconfiguring is True
        assert flow._reauth_entry is entry
