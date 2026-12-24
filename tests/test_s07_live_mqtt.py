"""The S07 (TLV) live MQTT overlay: plain-JSON reports merged onto REST data.

Values in these tests come from a real AU S07 (2026-12), where a REST
condition and the MQTT reports were read side by side.
"""

from __future__ import annotations

import asyncio
import types

import pytest

from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import (
    DeepalClient,
    _mqtt_publish_packet,
    _tlv_condition_overlay,
    merge_condition,
)
from custom_components.deepal.const import vehicle_uses_mqtt, vehicle_uses_tlv
from custom_components.deepal.coordinator import DeepalDataUpdateCoordinator
from tests.test_s05_live_mqtt import CONNACK_OK, SUBACK, FakeReader, FakeWriter, patch_connection

# A periodic S07 report (subset), as the car sent it.
S07_PARAMS = {
    "driverDoor": 0,
    "passengerDoor": 1,
    "leftRearDoor": 0,
    "rightRearDoor": 0,
    "driverDoorLock": 0,
    "passengerDoorLock": 0,
    "leftAnteriorWindowDegree": 0,
    "rightAnteriorWindowDegree": 20,
    "leftRearWindowDegree": 0,
    "rightRearWindowDegree": 0,
    "highBeam": 3,
    "lowBeam": 3,
    "turnLndicatorLeft": 3,
    "turnLndicatorRight": 3,
    "lfTyrePressure": 255.378,
    "rfTyrePressure": 263.616,
    "lrTyrePressure": 266.362,
    "rrTyrePressure": 269.108,
    "remainedPowerMile": 351,
    "totalOdometer": 18333.3,
    "powerStatusFeedBack": 0,
    # 6 is off, where REST says 0.
    "driverSeatHeatStatus": 6,
    "driverSeatAirStatus": 6,
    # Different encodings from REST: must not be mapped.
    "trunk": 3,
    "steeringWheelHeating": 1,
    "leftRearDoorLock": 3,
    "chargeStatus": 3,
    "chargeSoc": 90,
}

REST_CONDITION = {
    "lastUpdatedAt": "1796815798000",
    "vehicleStatus": {"lastUpdatedAt": 1796815798000, "soc": 74, "drvMileage": 360, "totalMileage": 18300, "powerStatus": 0},
    "door": {"doors": [0, 0, 0, 0], "trunk": 0, "driverLock": 1, "passengerLock": 1},
    "window": {"windows": [0, 0, 0, 0], "openDegree": [0, 0, 0, 0]},
    "tire": {"leftFront": {"status": 0, "pressure": 255.0}},
    "seat": {"leftFront": {"heatStatus": 0}},
    "charge": {"chargeStatus": 1, "maxSocPercent": 90},
}


class TestOverlayMapping:
    def test_maps_only_the_verified_fields(self):
        overlay = _tlv_condition_overlay(S07_PARAMS, "LHD")
        assert overlay["vehicleStatus"] == {
            "drvMileage": 351,
            "totalMileage": 18333.3,
            "powerStatus": 0,
            "steeringWheelHeater": 0,  # live 1 is off (beta19)
        }
        assert overlay["door"] == {"doors": [0, 1, 0, 0], "driverLock": 0, "passengerLock": 0}
        assert overlay["window"] == {"openDegree": [0, 20, 0, 0], "windows": [0, 1, 0, 0]}
        assert overlay["lamp"] == {"highBeam": 3, "lowBeam": 3, "leftTurn": 3, "rightTurn": 3}
        assert overlay["tire"]["leftFront"] == {"pressure": 255.378}
        assert overlay["charge"] == {"maxSocPercent": 90}  # chargeSoc, the charge limit (beta10)
        assert overlay["seat"] == {"leftFront": {"heatStatus": 0, "ventStatus": 0}}
        assert set(overlay) == {"vehicleStatus", "door", "seat", "window", "lamp", "tire", "charge", "rawMqtt"}
        assert overlay["rawMqtt"] == S07_PARAMS

    def test_right_hand_drive_puts_the_driver_door_on_the_right(self):
        overlay = _tlv_condition_overlay({"driverDoor": 1, "passengerDoor": 0, "leftRearDoor": 0, "rightRearDoor": 0}, "RHD")
        assert overlay["door"]["doors"] == [0, 1, 0, 0]

    def test_signals_with_other_encodings_are_left_to_rest(self):
        overlay = _tlv_condition_overlay(S07_PARAMS, "LHD")
        assert "trunk" not in overlay["door"]
        assert "chargeStatus" not in overlay.get("charge", {})

    def test_a_partial_delta_never_blanks_anything(self):
        assert _tlv_condition_overlay({"driverDoorLock": 1}) == {"door": {"driverLock": 1}, "rawMqtt": {"driverDoorLock": 1}}
        # Door/window lists are only sent when every position is known.
        assert _tlv_condition_overlay({"driverDoor": 1}) == {"rawMqtt": {"driverDoor": 1}}
        assert _tlv_condition_overlay({}) == {}


class TestMergeCondition:
    def test_overlay_wins_and_rest_only_fields_survive(self):
        merged = merge_condition(REST_CONDITION, _tlv_condition_overlay(S07_PARAMS, "LHD"))
        assert merged["vehicleStatus"]["soc"] == 74  # REST only
        assert merged["vehicleStatus"]["drvMileage"] == 351  # live
        assert merged["door"]["trunk"] == 0  # REST, not the MQTT 3
        assert merged["door"]["driverLock"] == 0
        assert merged["tire"]["leftFront"] == {"status": 0, "pressure": 255.378}
        assert merged["charge"] == REST_CONDITION["charge"]
        assert REST_CONDITION["door"]["driverLock"] == 1  # the input is not mutated


class TestPlainPayload:
    def test_unencrypted_sers_list_is_read_without_decryption(self):
        client = object.__new__(DeepalClient)
        client.enable_api_logging = False
        payload = {
            "r": "x_1",
            "e": 0,
            "z": "unzip",
            "sers": [{"service_code": "car_condition", "params": {"driverDoorLock": 0}}, {"service_code": "other", "params": {"x": 1}}],
        }
        assert client._mqtt_condition_params_from_payload(payload, "") == {"driverDoorLock": 0}


TLV_CONFIG = {
    "mqttConnectionInfos": [
        {
            "clusterInfos": [{"brokerUrl": "ssl://broker.example", "brokerPort": 8883}],
            "topicInfos": [
                {"msgType": "loginout", "pubTopics": ["$vdp/login-did/loginout/req"], "subTopics": ["$vdp/login-did/loginout/res"]},
                {"msgType": "properties", "pubTopics": [], "subTopics": ["$vdp/car-did/properties/report"]},
            ],
        }
    ]
}


def make_stream_client():
    client = object.__new__(DeepalClient)
    client.user_id = "u1"
    client.drive_side = "LHD"
    client.enable_api_logging = False
    client.last_mqtt_topics = None
    client.last_mqtt_model_code = None
    client._mqtt_connection_lock = asyncio.Lock()
    client._mqtt_exclusive_requested = asyncio.Event()
    return client


class TestTlvStream:
    def test_listens_only_and_pushes_overlays(self, monkeypatch):
        client = make_stream_client()
        reader = FakeReader(
            [
                CONNACK_OK,
                SUBACK,
                _mqtt_publish_packet(
                    "$vdp/login-did/loginout/res",
                    {"r": "l1", "e": 0, "rs": [{"params": {"secretKey": "0123456789abcdef"}}]},
                ),
                _mqtt_publish_packet(
                    "$vdp/car-did/properties/report",
                    {"r": "c1", "e": 0, "z": "unzip", "sers": [{"service_code": "car_condition", "params": {"driverDoorLock": 1}}]},
                ),
                _mqtt_publish_packet(
                    "$vdp/car-did/properties/report",
                    {"r": "c2", "e": 0, "z": "unzip", "sers": [{"service_code": "car_condition", "params": {"remainedPowerMile": 351}}]},
                ),
            ]
        )
        writer = FakeWriter()
        patch_connection(monkeypatch, reader, writer)

        pushed = []
        asyncio.run(client._mqtt_read_condition_stream(TLV_CONFIG, "token", pushed.append, 0.05, tlv=True))

        assert pushed == [
            {"door": {"driverLock": 1}, "rawMqtt": {"driverDoorLock": 1}},
            {
                "door": {"driverLock": 1},
                "vehicleStatus": {"drvMileage": 351},
                "rawMqtt": {"driverDoorLock": 1, "remainedPowerMile": 351},
            },
        ]
        publishes = [packet for packet in writer.written if packet[0] >> 4 == 3]
        assert len(publishes) == 1 and b"loginout/req" in publishes[0]  # login only, no condition request
        assert writer.closed

    def test_keepalives_from_a_sleeping_car_are_not_pushes(self, monkeypatch):
        """A parked AU S07 sent only these two signals about every 4 minutes (2026-12-11)."""

        def report(request_id, params):
            return _mqtt_publish_packet(
                "$vdp/car-did/properties/report",
                {"r": request_id, "e": 0, "z": "unzip", "sers": [{"service_code": "car_condition", "params": params}]},
            )

        keepalive = {"latestDate": "2026-12-11T06:11:57Z", "connectStatus": 1}
        client = make_stream_client()
        reader = FakeReader(
            [
                CONNACK_OK,
                SUBACK,
                _mqtt_publish_packet(
                    "$vdp/login-did/loginout/res",
                    {"r": "l1", "e": 0, "rs": [{"params": {"secretKey": "0123456789abcdef"}}]},
                ),
                report("k1", keepalive),  # first report of a new session
                report("c1", {**keepalive, "vehicleSpeed": 0.0}),
                report("k2", keepalive),  # after real data
            ]
        )
        patch_connection(monkeypatch, reader, FakeWriter())

        pushed = []
        asyncio.run(client._mqtt_read_condition_stream(TLV_CONFIG, "token", pushed.append, 0.05, tlv=True))

        assert [condition["vehicleStatus"] for condition in pushed] == [{"speed": 0.0}]

    def test_s05_mode_still_needs_the_condition_topic(self, monkeypatch):
        from custom_components.deepal.api import DeepalApiError

        client = make_stream_client()
        patch_connection(monkeypatch, FakeReader([]), FakeWriter())
        with pytest.raises(DeepalApiError):
            asyncio.run(client._mqtt_read_condition_stream(TLV_CONFIG, "token", lambda c: None, 0.05))


def make_coordinator(protocol="TLV", condition=None):
    coordinator = object.__new__(DeepalDataUpdateCoordinator)
    coordinator.data = {"vehicle": {"protocolType": protocol}, "condition": condition or dict(REST_CONDITION)}
    coordinator.entry = types.SimpleNamespace(data={}, options={})
    coordinator._live_overlay = None
    coordinator._live_overlay_at_ms = 0
    captured = {}
    coordinator._async_set_live_data = lambda data: captured.update(data)
    coordinator.async_set_updated_data = lambda data: captured.update(data)
    return coordinator, captured


class TestCoordinatorOverlay:
    def test_gating(self):
        assert vehicle_uses_tlv({"protocolType": "TLV"})
        assert not vehicle_uses_tlv({"protocolType": "MQTT"})
        assert not vehicle_uses_mqtt({"protocolType": "TLV"})

    def test_a_push_merges_into_the_rest_condition_and_restamps_it(self, monkeypatch):
        monkeypatch.setattr(coordinator_module.time, "time", lambda: 1796815900.0)
        coordinator, captured = make_coordinator()
        coordinator._on_live_condition({"door": {"driverLock": 0}})
        condition = captured["condition"]
        assert condition["door"] == {"doors": [0, 0, 0, 0], "trunk": 0, "driverLock": 0, "passengerLock": 1}
        assert condition["vehicleStatus"]["soc"] == 74
        assert condition["lastUpdatedAt"] == "1796815900000"
        assert condition["vehicleStatus"]["lastUpdatedAt"] == 1796815900000

    def test_s05_pushes_still_replace_the_condition(self):
        coordinator, captured = make_coordinator(protocol="MQTT")
        coordinator._on_live_condition({"vehicleStatus": {"soc": 50}})
        assert captured["condition"] == {"vehicleStatus": {"soc": 50}}

    def test_an_older_rest_poll_gets_the_overlay_reapplied(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"door": {"driverLock": 0}}
        coordinator._live_overlay_at_ms = 1796815900000
        assert coordinator._overlay_is_newer(REST_CONDITION)
        assert coordinator._apply_live_overlay(REST_CONDITION)["door"]["driverLock"] == 0

    def test_a_newer_rest_poll_wins(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"door": {"driverLock": 0}}
        coordinator._live_overlay_at_ms = 1796815700000
        assert not coordinator._overlay_is_newer(REST_CONDITION)

    def test_the_loop_asks_for_a_tlv_session(self, monkeypatch):
        coordinator, _ = make_coordinator()
        coordinator.vehicle_id = "v1"
        calls = []

        async def fake_stream(vehicle_id, on_condition, duration=None, **kwargs):
            calls.append(kwargs)
            raise asyncio.CancelledError

        coordinator.client = types.SimpleNamespace(mqtt_live_condition_stream=fake_stream)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(coordinator._async_live_mqtt_loop())
        assert calls == [
            {"tlv": True, "on_event": coordinator._on_live_event, "on_steady": coordinator._note_live_session_works}
        ]

    def test_stopping_the_session_drops_the_overlay(self):
        coordinator, _ = make_coordinator()
        coordinator._live_mqtt_task = None
        coordinator._live_overlay = {"door": {"driverLock": 0}}
        asyncio.run(coordinator.stop_live_mqtt_session())
        assert coordinator._live_overlay is None


class TestKeepAlive:
    def test_long_sessions_ping_the_broker(self, monkeypatch):
        import custom_components.deepal.api as api_module

        monkeypatch.setattr(api_module, "_MQTT_PING_INTERVAL_SECONDS", 0.01)
        monkeypatch.setattr(api_module, "MQTT_LIVE_YIELD_CHECK_SECONDS", 0.01)
        client = make_stream_client()
        writer = FakeWriter()
        patch_connection(monkeypatch, FakeReader([CONNACK_OK, SUBACK]), writer)
        asyncio.run(client._mqtt_read_condition_stream(TLV_CONFIG, "token", lambda c: None, 0.1, tlv=True))
        assert writer.written.count(api_module._MQTT_PINGREQ) >= 2


class TestUnmappedSignals:
    def test_every_overlay_key_is_listed_as_mapped(self):
        from custom_components.deepal.api import _TLV_MAPPED_KEYS

        mapped = {k for k in S07_PARAMS if k in _TLV_MAPPED_KEYS}
        # Each mapped signal really is read by the overlay.
        for key in mapped:
            assert _tlv_condition_overlay({key: 1}) != {"rawMqtt": {key: 1}} or key in {
                "driverDoor", "passengerDoor", "leftRearDoor", "rightRearDoor",
                "leftAnteriorWindowDegree", "rightAnteriorWindowDegree", "leftRearWindowDegree", "rightRearWindowDegree",
            }

    def test_signals_an_entity_reads_are_not_listed_as_unmapped(self):
        from custom_components.deepal.api import unmapped_signal_keys

        read = {
            "totalVoltage": 372.6,
            "frontReqWindLevel": 5,
            "carStatus": 2,
            "acChargeGunConnectionState": 0,
            "dcDhargeGunConnectionState": 0,
            "dcChargeGunConnectionState": 0,
        }
        assert unmapped_signal_keys({**read, "dcStatus": 1}, sda=False, tlv=True) == ["dcStatus"]

    def test_new_signals_show_up_unmapped_and_location_is_redacted(self):
        from custom_components.deepal.api import tlv_unmapped_attributes, unmapped_signal_keys

        raw = {**S07_PARAMS, "sentryModeSwitchSts": 1, "lat": -33.8}
        attrs = tlv_unmapped_attributes(raw)
        assert attrs["sentryModeSwitchSts"] == 1
        assert attrs["trunk"] == 3  # left to REST, so still listed
        assert "driverDoorLock" not in attrs
        assert "lat" not in attrs  # mapped to the tracker since beta7
        assert "sentryModeSwitchSts" in unmapped_signal_keys(raw, sda=False, tlv=True)


class TestS07DataSensor:
    def test_uses_the_s07_mapped_list(self):
        from custom_components.deepal.sensor import DeepalMqttDataSensor

        sensor = object.__new__(DeepalMqttDataSensor)
        sensor._tlv = True
        sensor.coordinator = types.SimpleNamespace(data={"condition": {"rawMqtt": {"driverDoorLock": 0, "constantTempCabinStatus": 2}}})
        assert sensor.extra_state_attributes == {"constantTempCabinStatus": 2}
        assert sensor.native_value == 1


class TestLiveStatus:
    """The diagnostics download's live_mqtt block, which replaces a separate probe."""

    def test_counts_pushes_completed_sessions_and_failures(self, monkeypatch):
        coordinator, _ = make_coordinator()
        coordinator.vehicle_id = "v1"
        calls = {"n": 0}

        async def fake_stream(vehicle_id, on_condition, duration=None, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise coordinator_module.DeepalApiError("APIGW_-1_7_01_004 invalided token")
            if calls["n"] == 2:
                on_condition({"door": {"driverLock": 0}})
                return
            raise asyncio.CancelledError

        async def no_sleep(_delay):
            return None

        monkeypatch.setattr(coordinator_module.asyncio, "sleep", no_sleep)
        coordinator.client = types.SimpleNamespace(mqtt_live_condition_stream=fake_stream)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(coordinator._async_live_mqtt_loop())
        status = coordinator.live_mqtt_status
        assert status["pushes"] == 1
        assert status["last_push_at"]
        assert status["sessions_completed"] == 1
        assert status["consecutive_failures"] == 0
        assert "APIGW_-1_7_01_004" in status["last_error"]
        assert status["last_error_at"]


class TestBeta4Fixes:
    def test_a_newer_rest_poll_keeps_the_raw_mqtt_signals(self):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = {"door": {"driverLock": 1}, "rawMqtt": {"vehicleSpeed": 0}}
        coordinator._live_overlay_at_ms = int(__import__("time").time() * 1000) - 60_000
        rest = {"lastUpdatedAt": "9999999999999", "door": {"driverLock": 0}}
        assert not coordinator._overlay_is_newer(rest)
        kept = coordinator._merge_live_into_rest(rest)
        assert kept["door"] == {"driverLock": 0}
        assert kept["rawMqtt"] == {"vehicleSpeed": 0}
        # No push yet: the REST condition is returned untouched.
        coordinator._live_overlay = None
        assert coordinator._merge_live_into_rest(rest) is rest

    def test_altitude_heading_and_gps_time_are_redacted(self):
        from custom_components.deepal.api import _redact_signals

        # Mapped to the tracker since beta7, but raw dumps still redact them.
        attrs = _redact_signals({"alti": 68.9, "heading": 0, "gpsTime": "2026-12-09 12:13:19", "satNum": 10})
        assert attrs["alti"] == "[redacted]"
        assert attrs["heading"] == "[redacted]"
        assert attrs["gpsTime"] == "[redacted]"
        assert attrs["satNum"] == 10

    def test_lamp_entity_created_only_once_a_real_reading_arrives(self):
        from custom_components.deepal import binary_sensor as bs

        high = next(d for d in bs.BINARY_SENSORS if d.key == "high_beam")
        assert high.value_fn({"lamp": {"highBeam": 3}}) is None
        assert high.value_fn({"lamp": {"highBeam": 0}}) is False
        assert high.value_fn({"lamp": {"highBeam": 1}}) is True
        # The 3 ("no reading") placeholder, sent for every lamp while parked, is
        # not enough to create the entity; a real 0/1 reading is.
        assert not bs._binary_supported(high)({"condition": {"lamp": {"highBeam": 3}}})
        assert not bs._binary_supported(high)({"condition": {"lamp": {}}})
        assert bs._binary_supported(high)({"condition": {"lamp": {"highBeam": 0}}})
        assert bs._binary_supported(high)({"condition": {"lamp": {"highBeam": 1}}})

    def test_noisy_diagnostic_sensors_stay_out_of_history(self):
        from homeassistant.const import MATCH_ALL

        from custom_components.deepal import sensor as s

        assert s.DeepalLastUpdatedSensor._attr_entity_registry_enabled_default is True
        assert s.DeepalLastUpdatedSensor._record_history is False
        assert s.DeepalLastUpdatedSensorRecorded._record_history is True
        assert s.DeepalRawConditionSensor._unrecorded_attributes == frozenset({MATCH_ALL})


def test_a_live_push_does_not_move_the_next_poll():
    # async_set_updated_data restarts the poll timer; a push every 30 s
    # would then stop the 60 s REST poll for as long as the car is awake.
    coordinator, _ = make_coordinator()
    calls = []
    coordinator._async_set_live_data = coordinator.__class__._async_set_live_data.__get__(coordinator)
    coordinator.async_set_updated_data = lambda data: calls.append("reset")
    coordinator.async_update_listeners = lambda: calls.append("listeners")
    coordinator._async_set_live_data({"condition": {}})
    assert calls == ["listeners"]
    assert coordinator.data == {"condition": {}}
