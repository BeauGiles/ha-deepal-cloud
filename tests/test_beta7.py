"""0.4.7-beta7: live pushes accumulate across sessions, a redacted API capture
in Download diagnostics, settled tyre warnings, the control PIN checked on
change, the location QR hidden while sharing is on, and Australia as the
login form's default country."""

from __future__ import annotations

import asyncio
import time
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
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - 60_000  # a minute ago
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
        assert sensor.native_value == 9952
        assert sensor.extra_state_attributes == {
            "battery_voltage": 363.2,
            "battery_current": -27.4,
            "battery_power": 9952,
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
        assert sensor.extra_state_attributes["battery_power"] == -18000

    def test_no_live_data_is_unknown(self):
        assert _charging_power_sensor({}, self.PLUGGED).native_value is None


class TestS07LiveMappings:
    PARAMS = {
        "lfPressureWarning": 0, "rfPressureWarning": 1, "lrPressureWarning": 0, "rrPressureWarning": 0,
        "hood": 0, "energytrunk": 3, "frontFoglamp": 3, "rearFoglamp": 0,
        "environmentalTemp": 155.0,
        "lat": -33.1234567, "lng": 150.123456, "alti": 40.5, "heading": 90, "satNum": 9, "gpsTime": "t",
    }

    def _overlay(self):
        from custom_components.deepal.api import _tlv_condition_overlay

        return _tlv_condition_overlay(dict(self.PARAMS))

    def test_tyre_warnings(self):
        tire = self._overlay()["tire"]
        assert [tire[w]["warning"] for w in ("leftFront", "rightFront", "leftBack", "rightBack")] == [0, 1, 0, 0]

    def test_body_and_fog_lamps(self):
        overlay = self._overlay()
        assert overlay["door"]["hood"] == 0 and overlay["door"]["frontTrunk"] == 3
        assert overlay["lamp"]["frontFoglamp"] == 3 and overlay["lamp"]["rearFoglamp"] == 0

    def test_environmental_temp_is_not_the_outside_temperature(self):
        # A fixed 155 while the real temperature went from 16 to 35 C.
        assert "outsideTemp" not in self._overlay().get("hvac", {})

    def test_position_is_used_as_is(self):
        geo = self._overlay()["locationGeo"]
        assert geo == {"lat": -33.1234567, "lng": 150.123456, "alti": 40.5, "heading": 90.0, "satNum": 9, "gpsTime": "t"}

    def test_the_raw_temperature_stays_visible_for_checking(self):
        from custom_components.deepal.api import tlv_unmapped_attributes

        attrs = tlv_unmapped_attributes(dict(self.PARAMS))
        assert attrs == {"environmentalTemp": 155.0}

    def test_a_push_moves_the_tracker_but_keeps_the_rest_switch(self):
        from custom_components.deepal.device_tracker import _gps_coordinates

        rest = {"locationGeo": {"lat": "-33.1", "lng": "150.1", "gpsTime": "2026-12-11 12:00:00", "locationSwitch": 1}}
        coordinator, captured = make_coordinator(condition=rest)
        coordinator._on_live_condition(self._overlay())
        geo = captured["condition"]["locationGeo"]
        assert geo["locationSwitch"] == 1
        assert _gps_coordinates(captured["condition"]) == (-33.1234567, 150.123456)

    def test_location_off_also_drops_the_raw_position(self):
        coordinator, captured = make_coordinator()
        coordinator.entry = types.SimpleNamespace(entry_id="e1", data={}, options={CONF_ENABLE_LOCATION: False})
        coordinator._on_live_condition({"door": {"driverLock": 0}, "rawMqtt": {"lat": 1.0, "satNum": 9, "hood": 0}})
        assert "locationGeo" not in captured["condition"]
        assert captured["condition"]["rawMqtt"] == {"hood": 0}


class TestBodySensors:
    def _value(self, key, condition):
        from custom_components.deepal.binary_sensor import BINARY_SENSORS

        description = next(d for d in BINARY_SENSORS if d.key == key)
        return description.value_fn(condition)

    @pytest.mark.parametrize(("value", "expected"), [(0, False), (1, True), (3, None), (None, None)])
    def test_hood_and_front_boot(self, value, expected):
        assert self._value("hood", {"door": {"hood": value}}) is expected
        assert self._value("front_trunk", {"door": {"frontTrunk": value}}) is expected

    def test_fog_lamps_treat_3_as_no_reading(self):
        assert self._value("front_fog_lamp", {"lamp": {"frontFoglamp": 3}}) is None
        assert self._value("rear_fog_lamp", {"lamp": {"rearFoglamp": 1}}) is True

    def test_battery_current_name(self):
        from custom_components.deepal.sensor import SENSOR_NAMES

        assert SENSOR_NAMES["dc_charge_current"] == "Battery current"


class _CodeClient:
    def __init__(self, error=None):
        self.error = error
        self.sent = []

    async def send_email_auth_code(self, *, email):
        self.sent.append(email)
        if self.error:
            raise self.error

    async def send_auth_code(self, *, country_code, mobile):
        self.sent.append((country_code, mobile))
        if self.error:
            raise self.error


class TestCodeSentMenu:
    INFO = {"email": "a@example.com", "mobile": "400000000", "country_code": "61", CONF_COUNTRY: "AU",
            "device_id": "d", "private_key_pem": "k", "pub_key": "p"}

    def _flow(self, monkeypatch, client):
        monkeypatch.setattr(config_flow_module, "vol", _VolStub)
        flow = object.__new__(config_flow_module.DeepalConfigFlow)
        flow._reauth_entry = None
        flow._email_login = dict(self.INFO)
        flow._phone_login = dict(self.INFO)
        flow._code_client = lambda info: client
        flow.async_show_menu = lambda **kw: {"type": "menu", **kw}
        flow.async_show_form = lambda **kw: {"type": "form", **kw}
        return flow

    def test_email_menu_offers_enter_resend_and_change(self, monkeypatch):
        result = asyncio.run(self._flow(monkeypatch, _CodeClient()).async_step_email_sent())
        assert result["menu_options"] == ["email_code", "email_resend", "email"]
        assert result["description_placeholders"] == {"destination": "a@example.com"}

    def test_sms_menu_shows_the_full_number(self, monkeypatch):
        result = asyncio.run(self._flow(monkeypatch, _CodeClient()).async_step_sms_sent())
        assert result["menu_options"] == ["sms", "sms_resend", "phone"]
        assert result["description_placeholders"] == {"destination": "+61 400000000"}

    def test_resend_uses_the_same_address_and_returns_to_the_menu(self, monkeypatch):
        client = _CodeClient()
        result = asyncio.run(self._flow(monkeypatch, client).async_step_email_resend())
        assert client.sent == ["a@example.com"]
        assert result["type"] == "menu"

    def test_a_rate_limited_resend_shows_the_code_form_with_the_error(self, monkeypatch):
        from custom_components.deepal.api import DeepalRateLimitError

        result = asyncio.run(self._flow(monkeypatch, _CodeClient(DeepalRateLimitError("slow"))).async_step_sms_resend())
        assert result["type"] == "form" and result["step_id"] == "sms"
        assert result["errors"] == {"base": "too_many_codes"}

    def test_start_over_goes_back_to_the_menu(self, monkeypatch):
        result = asyncio.run(self._flow(monkeypatch, _CodeClient()).async_step_email_code({"start_over": True}))
        assert result["type"] == "menu"

    def test_change_email_prefills_what_was_typed(self, monkeypatch):
        result = asyncio.run(self._flow(monkeypatch, _CodeClient()).async_step_email())
        assert result["data_schema"][("email", "a@example.com")] is str
        assert result["data_schema"][("country", "AU")]


class _VolStub:
    @staticmethod
    def Optional(key, default=None):  # noqa: N802
        return (key, default)

    Required = Optional

    @staticmethod
    def Schema(fields):  # noqa: N802
        return fields

    @staticmethod
    def In(options):  # noqa: N802
        return options


class TestStaleLiveValues:
    REST = {"lastUpdatedAt": "9999999999999", "vehicleStatus": {"soc": 74}, "door": {"driverLock": 0}}

    def _coordinator(self, age_s):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {
            "vehicleStatus": {"speed": 60.0, "soc": 70},
            "door": {"hood": 0},
            "rawMqtt": {"vehicleSpeed": 60.0, "totalVoltage": 370.0, "totalCurrent": 50.0, "hood": 0},
        }
        coordinator._live_overlay_at_ms = int(time.time() * 1000) - age_s * 1000
        return coordinator

    def test_recent_pushes_keep_speed(self):
        merged = self._coordinator(60)._merge_live_into_rest(dict(self.REST))
        assert merged["vehicleStatus"]["speed"] == 60.0
        assert merged["rawMqtt"]["totalVoltage"] == 370.0

    def test_after_five_quiet_minutes_speed_and_charging_inputs_go(self):
        merged = self._coordinator(301)._merge_live_into_rest(dict(self.REST))
        assert "speed" not in merged["vehicleStatus"]
        assert merged["vehicleStatus"]["soc"] == 74  # REST, as before
        assert merged["rawMqtt"] == {"hood": 0}
        assert merged["door"]["hood"] == 0  # body states are kept

    def test_the_next_push_brings_them_back(self):
        coordinator = self._coordinator(301)
        coordinator.data = {"vehicle": {"protocolType": "TLV"}, "condition": dict(self.REST)}
        coordinator._merge_live_into_rest(dict(self.REST))
        coordinator._on_live_condition({"vehicleStatus": {"speed": 12.0}, "rawMqtt": {"vehicleSpeed": 12.0}})
        assert coordinator._live_overlay["vehicleStatus"]["speed"] == 12.0
