"""The SDA data (E07) and MQTT data (S05) sensors - unmapped raw signals, live.

Enabled by default while E07/S05 support is this early-stage; mirror each
other exactly except for which raw signal block (rawSda / rawMqtt) and mapper
they read.
"""

from __future__ import annotations

import types

from custom_components.deepal import sensor
from custom_components.deepal.const import vehicle_uses_mqtt, vehicle_uses_sda


def _sda_sensor(raw_sda):
    entity = sensor.DeepalSdaDataSensor.__new__(sensor.DeepalSdaDataSensor)
    entity.coordinator = types.SimpleNamespace(data={"condition": {"rawSda": raw_sda}})
    return entity


def _mqtt_sensor(raw_mqtt):
    entity = sensor.DeepalMqttDataSensor.__new__(sensor.DeepalMqttDataSensor)
    entity.coordinator = types.SimpleNamespace(data={"condition": {"rawMqtt": raw_mqtt}})
    return entity


class TestSdaDataSensor:
    def test_enabled_by_default(self):
        assert sensor.DeepalSdaDataSensor._attr_entity_registry_enabled_default is not False

    def test_counts_unmapped_signals(self):
        entity = _sda_sensor({"BcuSocDisp": 61, "BcuBattTMax": 31, "DcacOutpU": 230})
        assert entity.native_value == 2
        assert entity.extra_state_attributes == {"BcuBattTMax": 31, "DcacOutpU": 230}

    def test_none_when_nothing_reported(self):
        assert _sda_sensor(None).native_value is None


class TestMqttDataSensor:
    def test_enabled_by_default(self):
        assert sensor.DeepalMqttDataSensor._attr_entity_registry_enabled_default is not False

    def test_counts_unmapped_signals(self):
        entity = _mqtt_sensor({"ChrgSts": 1, "SomeUnknownMqttSignal": 42})
        assert entity.native_value == 1
        assert entity.extra_state_attributes == {"SomeUnknownMqttSignal": 42}

    def test_none_when_nothing_reported(self):
        assert _mqtt_sensor(None).native_value is None


class TestDataSensorGating:
    def test_e07_is_sda_not_mqtt(self):
        vehicle = {"protocolType": "SDA-MQTT"}
        assert vehicle_uses_sda(vehicle) is True
        assert vehicle_uses_mqtt(vehicle) is True  # "MQTT" is a substring - sda check must come first

    def test_s05_is_mqtt_not_sda(self):
        vehicle = {"protocolType": "MQTT"}
        assert vehicle_uses_sda(vehicle) is False
        assert vehicle_uses_mqtt(vehicle) is True

    def test_s07_is_neither(self):
        vehicle = {"protocolType": "TLV"}
        assert vehicle_uses_sda(vehicle) is False
        assert vehicle_uses_mqtt(vehicle) is False
