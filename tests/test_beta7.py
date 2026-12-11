"""0.4.7-beta7: live pushes accumulate across sessions, a redacted API capture
in Download diagnostics, settled tyre warnings, the control PIN checked on
change, the location QR hidden while sharing is on, and Australia as the
login form's default country."""

from __future__ import annotations

import asyncio
import types

import pytest

from custom_components.deepal import binary_sensor as binary_sensor_module
from custom_components.deepal import config_flow as config_flow_module
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import API_CAPTURE_MAX, DeepalApiError
from custom_components.deepal.binary_sensor import BINARY_SENSORS, WARNING_SETTLE_SECONDS, DeepalBinarySensor
from custom_components.deepal.const import (
    CONF_CONTROL_PIN,
    CONF_COUNTRY,
    CONF_ENABLE_COMMANDS,
    CONF_ENABLE_LOCATION,
    CONF_QR_AUTH_URL,
    DEFAULT_COUNTRY,
    LOGIN_DEFAULT_COUNTRY,
    location_enabled,
    vehicle_needs_location_qr,
)
from tests.test_beta5 import S05, S07, _options_flow
from tests.test_s05_live_mqtt import make_client
from tests.test_s07_live_mqtt import make_coordinator


class TestLivePushesAccumulate:
    def test_a_delta_keeps_what_the_previous_push_set(self):
        coordinator, captured = make_coordinator()
        coordinator._on_live_condition(
            {"vehicleStatus": {"totalMileage": 18340.2}, "tire": {"leftFront": {"pressure": 250}}, "rawMqtt": {"a": 1, "b": 2}}
        )
        # A new session's first push: only the driver lock changed.
        coordinator._on_live_condition({"door": {"driverLock": 0}, "rawMqtt": {"b": 3}})
        overlay = coordinator._live_overlay
        assert overlay["vehicleStatus"]["totalMileage"] == 18340.2
        assert overlay["tire"]["leftFront"]["pressure"] == 250
        assert overlay["door"]["driverLock"] == 0
        assert overlay["rawMqtt"] == {"a": 1, "b": 3}
        assert captured["condition"]["rawMqtt"] == {"a": 1, "b": 3}

    def test_stopping_the_session_still_clears_it(self):
        coordinator, _ = make_coordinator()
        coordinator._live_mqtt_task = None
        coordinator._on_live_condition({"door": {"driverLock": 0}})
        asyncio.run(coordinator.stop_live_mqtt_session())
        assert coordinator._live_overlay is None


class TestApiCapture:
    def test_nothing_is_kept_while_logging_is_off(self):
        client = make_client()
        client.enable_api_logging = False
        client._capture("rest_response", path="/x", body={"a": 1})
        assert not getattr(client, "api_capture", None)

    def test_records_are_redacted_but_signal_names_survive(self):
        client = make_client()
        client.enable_api_logging = True
        client._capture(
            "rest_response",
            path="/condition",
            body={"vin": "LS6TEST", "data": {"locationGeo": {"lat": "-33.1", "lng": "150.1", "hashCode": 12345, "satNum": 9}}},
        )
        client._capture("mqtt_push", topic="$vdp/[redacted]/properties/report", signals={"smartKeyBattery": 3, "vin": "X"})
        rest, push = client.api_capture
        assert rest["event"] == "rest_response" and rest["at"]
        geo = rest["body"]["data"]["locationGeo"]
        assert rest["body"]["vin"] == geo["lat"] == geo["lng"] == geo["hashCode"] == "[redacted]"
        assert geo["satNum"] == 9
        assert push["signals"] == {"smartKeyBattery": 3, "vin": "[redacted]"}

    def test_the_buffer_is_bounded(self):
        client = make_client()
        client.enable_api_logging = True
        for i in range(API_CAPTURE_MAX + 5):
            client._capture("rest_response", path=f"/{i}")
        assert len(client.api_capture) == API_CAPTURE_MAX
        assert client.api_capture[0]["path"] == "/5"


def _tyre_warning_sensor(warning):
    description = next(d for d in BINARY_SENSORS if d.key == "tire_front_left_warning")
    sensor = object.__new__(DeepalBinarySensor)
    sensor.entity_description = description
    sensor._fault_since = None
    sensor.coordinator = types.SimpleNamespace(data={"condition": {"tire": {"leftFront": {"warning": warning}}}})
    return sensor


class TestTyreWarningSettles:
    def test_a_wake_self_test_blip_is_ignored(self, monkeypatch):
        now = [1000.0]
        monkeypatch.setattr(binary_sensor_module.time, "monotonic", lambda: now[0])
        sensor = _tyre_warning_sensor(1)
        assert sensor.is_on is False
        now[0] += WARNING_SETTLE_SECONDS - 1
        assert sensor.is_on is False
        sensor.coordinator.data["condition"]["tire"]["leftFront"]["warning"] = 0
        assert sensor.is_on is False
        assert sensor._fault_since is None

    def test_a_lasting_fault_turns_on_and_clears_at_once(self, monkeypatch):
        now = [1000.0]
        monkeypatch.setattr(binary_sensor_module.time, "monotonic", lambda: now[0])
        sensor = _tyre_warning_sensor(1)
        assert sensor.is_on is False
        now[0] += WARNING_SETTLE_SECONDS
        assert sensor.is_on is True
        sensor.coordinator.data["condition"]["tire"]["leftFront"]["warning"] = 0
        assert sensor.is_on is False

    def test_no_reading_stays_unknown(self):
        sensor = _tyre_warning_sensor(None)
        assert sensor.is_on is None


class _PinClient:
    def __init__(self, accept: bool):
        self.accept = accept
        self.checked: list[str] = []

    async def check_control_code(self, pin):
        self.checked.append(pin)
        if not self.accept:
            raise DeepalApiError("check-code: wrong safe code")
        return "rc"


class TestPinCheckedOnChange:
    def _flow(self, monkeypatch, accept, stored_pin="1234"):
        flow, shown = _options_flow(monkeypatch, S05, options={CONF_CONTROL_PIN: stored_pin, CONF_ENABLE_COMMANDS: True})
        client = _PinClient(accept)
        flow.config_entry.runtime_data.client = client
        return flow, shown, client

    def test_a_rejected_new_pin_is_not_saved(self, monkeypatch):
        flow, shown, client = self._flow(monkeypatch, accept=False)
        result = asyncio.run(flow.async_step_init({CONF_CONTROL_PIN: "9999", CONF_ENABLE_COMMANDS: True}))
        assert result == "form"
        assert shown["errors"] == {CONF_CONTROL_PIN: "pin_invalid"}
        assert client.checked == ["9999"]

    def test_an_accepted_new_pin_is_saved(self, monkeypatch):
        flow, _, client = self._flow(monkeypatch, accept=True)
        result = asyncio.run(flow.async_step_init({CONF_CONTROL_PIN: " 5678 ", CONF_ENABLE_COMMANDS: True}))
        assert result["data"][CONF_CONTROL_PIN] == " 5678 "
        assert client.checked == ["5678"]

    def test_an_unchanged_pin_is_never_resent(self, monkeypatch):
        flow, _, client = self._flow(monkeypatch, accept=False)
        result = asyncio.run(flow.async_step_init({CONF_CONTROL_PIN: "1234", CONF_ENABLE_COMMANDS: True}))
        assert result["data"][CONF_CONTROL_PIN] == "1234"
        assert client.checked == []

    def test_saved_as_before_when_the_entry_is_not_loaded(self, monkeypatch):
        flow, _ = _options_flow(monkeypatch, S05)
        flow.config_entry.runtime_data = None
        result = asyncio.run(flow.async_step_init({CONF_CONTROL_PIN: "9999", CONF_ENABLE_COMMANDS: True}))
        assert result["data"][CONF_CONTROL_PIN] == "9999"


class TestLocationQrField:
    def _fields(self, monkeypatch, vehicle, switch, options=None):
        flow, shown = _options_flow(monkeypatch, vehicle, options=options)
        if switch is not None:
            flow.config_entry.runtime_data.data["condition"] = {"locationGeo": {"locationSwitch": switch}}
        asyncio.run(flow.async_step_init())
        return set(shown["data_schema"])

    def test_s05_hides_it_while_sharing_is_on(self, monkeypatch):
        assert CONF_QR_AUTH_URL not in self._fields(monkeypatch, S05, 1)

    @pytest.mark.parametrize("switch", [0, "0", None])
    def test_s05_shows_it_when_sharing_is_off_or_unknown(self, monkeypatch, switch):
        assert CONF_QR_AUTH_URL in self._fields(monkeypatch, S05, switch)

    @pytest.mark.parametrize("switch", [0, 1, None])
    def test_the_s07_never_needs_it(self, monkeypatch, switch):
        fields = self._fields(monkeypatch, S07, switch)
        assert CONF_QR_AUTH_URL not in fields
        assert CONF_ENABLE_LOCATION in fields

    def test_hidden_while_vehicle_location_is_off(self, monkeypatch):
        fields = self._fields(monkeypatch, S05, 0, options={CONF_ENABLE_LOCATION: False})
        assert CONF_QR_AUTH_URL not in fields
        assert CONF_ENABLE_LOCATION in fields


class TestVehicleLocationOption:
    def test_entries_from_before_the_option_keep_their_tracker(self):
        assert location_enabled({}) is True
        assert location_enabled({CONF_ENABLE_LOCATION: False}) is False

    def test_qr_only_for_the_s05(self):
        assert vehicle_needs_location_qr(S05)
        assert not vehicle_needs_location_qr(S07)
        assert not vehicle_needs_location_qr({"protocolType": "SDA-MQTT"})

    def _coordinator(self, enabled):
        coordinator, captured = make_coordinator()
        coordinator.entry = types.SimpleNamespace(entry_id="e1", data={}, options={CONF_ENABLE_LOCATION: enabled})
        return coordinator, captured

    def test_off_drops_the_position_from_every_update(self):
        coordinator, captured = self._coordinator(False)
        coordinator._async_set_condition({"locationGeo": {"lat": "1"}, "door": {"driverLock": 1}})
        assert "locationGeo" not in captured["condition"]
        assert captured["condition"]["door"] == {"driverLock": 1}
        coordinator._on_live_condition({"locationGeo": {"lat": "2"}})
        assert "locationGeo" not in captured["condition"]

    def test_on_keeps_it(self):
        coordinator, captured = self._coordinator(True)
        coordinator._async_set_condition({"locationGeo": {"lat": "1"}})
        assert captured["condition"]["locationGeo"] == {"lat": "1"}

    def _issues(self, monkeypatch, vehicle, enabled, switch=0):
        coordinator, _ = self._coordinator(enabled)
        coordinator.hass = None
        calls = []
        fake_ir = types.SimpleNamespace(
            IssueSeverity=types.SimpleNamespace(WARNING="warning"),
            async_create_issue=lambda hass, domain, issue_id, **kw: calls.append(("create", kw)),
            async_delete_issue=lambda hass, domain, issue_id: calls.append(("delete", {})),
        )
        monkeypatch.setattr(coordinator_module, "ir", fake_ir)
        coordinator._async_sync_location_permission_issue({"locationGeo": {"locationSwitch": switch}}, vehicle)
        return calls

    def test_the_s05_repair_offers_the_qr_fix(self, monkeypatch):
        (kind, kw), = self._issues(monkeypatch, S05, True)
        assert kind == "create" and kw["is_fixable"] is True and kw["translation_key"] == "location_permission"

    def test_the_s07_repair_just_explains(self, monkeypatch):
        (kind, kw), = self._issues(monkeypatch, S07, True)
        assert kind == "create" and kw["is_fixable"] is False and kw["translation_key"] == "location_sharing_off"

    def test_no_repair_while_the_option_is_off(self, monkeypatch):
        assert self._issues(monkeypatch, S07, False) == [("delete", {})]


class TestLoginCountryDefault:
    def _flow(self, entry_country=None):
        flow = object.__new__(config_flow_module.DeepalConfigFlow)
        flow._reauth_entry = (
            types.SimpleNamespace(data={CONF_COUNTRY: entry_country}) if entry_country is not None else None
        )
        return flow

    def test_new_logins_default_to_australia(self):
        assert LOGIN_DEFAULT_COUNTRY == "AU"
        assert self._flow()._default_country() == "AU"

    def test_logging_in_again_keeps_the_entry_country(self):
        assert self._flow("ES")._default_country() == "ES"

    def test_an_unknown_stored_country_falls_back_to_australia(self):
        assert self._flow("ZZ")._default_country() == "AU"

    def test_stored_entry_fallback_is_unchanged(self):
        # Older entries without a stored country must stay on their cluster.
        assert DEFAULT_COUNTRY == "GB"


class TestTrackerFollowsTheOption:
    def test_off_removes_the_tracker_instead_of_adding_it(self, monkeypatch):
        from custom_components.deepal import device_tracker
        from tests.test_qr_location_auth import _FakeCoordinator

        removed = []
        registry = types.SimpleNamespace(
            async_get_entity_id=lambda platform, domain, unique_id: f"{platform}.{unique_id}",
            async_remove=removed.append,
        )
        monkeypatch.setattr(device_tracker.er, "async_get", lambda hass: registry)
        coordinator = _FakeCoordinator({})
        coordinator.location_enabled = False
        entities = []
        asyncio.run(device_tracker.async_setup_entry(None, types.SimpleNamespace(runtime_data=coordinator), entities.extend))
        assert entities == []
        assert removed == ["device_tracker.veh-1_location"]


class TestS07Speed:
    def test_vehicle_speed_maps_to_the_speed_sensor_path(self):
        from custom_components.deepal.api import _tlv_condition_overlay

        assert _tlv_condition_overlay({"vehicleSpeed": "42.5"})["vehicleStatus"]["speed"] == 42.5

    def test_a_newer_rest_poll_keeps_live_only_fields(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"vehicleStatus": {"speed": 42.5, "soc": 10}, "door": {"driverLock": 1}}
        coordinator._live_overlay_at_ms = 1
        rest = {"lastUpdatedAt": "9999999999999", "vehicleStatus": {"soc": 74}, "door": {"driverLock": 0}}
        kept = coordinator._merge_live_into_rest(rest)
        assert kept["vehicleStatus"] == {"speed": 42.5, "soc": 74}
        assert kept["door"] == {"driverLock": 0}
        assert kept["lastUpdatedAt"] == "9999999999999"


def _charging_power_sensor(raw, charge):
    from custom_components.deepal.sensor import DeepalChargingPowerSensor

    sensor = object.__new__(DeepalChargingPowerSensor)
    sensor.coordinator = types.SimpleNamespace(data={"condition": {"rawMqtt": raw, "charge": charge}})
    return sensor


class TestChargingPower:
    PLUGGED = {"chargeConStatus": 3, "dcChargeGunConnectStatus": 1, "acChargeCurrent": 43.6}

    def test_real_s07_reading_while_ac_charging(self):
        sensor = _charging_power_sensor(
            {"totalVoltage": 363.2, "totalCurrent": -27.4, "obcChrgInpAcI": 43.7}, self.PLUGGED
        )
        assert sensor.native_value == 9.95
        assert sensor.extra_state_attributes == {
            "battery_voltage": 363.2,
            "battery_current": -27.4,
            "battery_power": 9.95,
            "ac_charge_current": 43.6,
            "ac_input_current": 43.7,
            "plugged_in": True,
        }

    def test_unplugged_shows_zero_even_with_a_stale_push(self):
        sensor = _charging_power_sensor({"totalVoltage": 363.2, "totalCurrent": -27.4}, {"chargeConStatus": 1})
        assert sensor.native_value == 0.0

    def test_driving_shows_zero_but_keeps_the_signed_power(self):
        sensor = _charging_power_sensor({"totalVoltage": 360.0, "totalCurrent": 50.0}, {"chargeConStatus": 3})
        assert sensor.native_value == 0.0
        assert sensor.extra_state_attributes["battery_power"] == -18.0

    def test_no_live_data_is_unknown(self):
        assert _charging_power_sensor({}, self.PLUGGED).native_value is None
