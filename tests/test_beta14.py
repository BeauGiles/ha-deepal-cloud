"""Beta 14: IDs that slipped through log and API capture redaction."""

from custom_components.deepal.api import _redact_for_log, _without_serial

CAR = "11112222333344445555666677778888"


def test_mqtt_topics_hide_the_id():
    body = {"data": {"topicInfos": [{"pubTopics": [f"$vdp/{CAR}/properties/get/req"], "subTopics": [f"$vdp/{CAR}/properties/report"]}]}}
    text = str(_redact_for_log(body))
    assert CAR not in text
    assert "$vdp/[redacted]/properties/report" in text


def test_command_id_hides_the_vehicle_id_but_keeps_the_rest():
    redacted = _redact_for_log({"data": {"commandId": f"{CAR}_1796963330828202_1", "resultCode": -100}})
    assert redacted["data"]["commandId"] == "[redacted]_1796963330828202_1"
    assert redacted["data"]["resultCode"] == -100


def test_command_id_without_a_vehicle_prefix_is_hidden_whole():
    assert _redact_for_log({"commandId": "abc"})["commandId"] == "[redacted]"


def test_serial_number_response_is_hidden():
    body = {"success": True, "code": "00000", "data": "c2VjcmV0LXNlcmlhbA=="}
    assert _without_serial("/appgw/intl-app-car-control/api/serial-no/get", body)["data"] == "[redacted]"
    assert _without_serial("/appgw/intl-app-car-condition/api/vehicle/condition", body)["data"] == body["data"]


def test_ordinary_strings_are_untouched():
    assert _redact_for_log({"msg": "success", "path": "/appgw/x"}) == {"msg": "success", "path": "/appgw/x"}


# --- Tidier charging entities ---------------------------------------------------

import types  # noqa: E402

import pytest  # noqa: E402

from custom_components.deepal.sensor import DeepalChargingPowerSensor, _charging_type  # noqa: E402


def _power(raw, charge):
    sensor = object.__new__(DeepalChargingPowerSensor)
    sensor.coordinator = types.SimpleNamespace(data={"condition": {"rawMqtt": raw, "charge": charge}})
    return sensor


class TestChargingPowerIsZeroWhenNotCharging:
    def test_asleep_unplugged_reads_zero_not_unknown(self):
        # The live current expires once the car sleeps; unplugged still means 0 W.
        assert _power({}, {"chargeStatus": 1, "chargeConStatus": 0, "dcChargeGunConnectStatus": 0}).native_value == 0.0

    def test_plugged_in_but_not_charging_reads_zero(self):
        assert _power({}, {"chargeStatus": 1, "chargeConStatus": 3}).native_value == 0.0

    def test_charging_without_live_readings_is_unknown(self):
        assert _power({}, {"chargeStatus": 6, "chargeConStatus": 3}).native_value is None

    def test_charging_reads_watts(self):
        sensor = _power({"totalVoltage": 363.2, "totalCurrent": -27.4}, {"chargeStatus": 6, "chargeConStatus": 3})
        assert sensor.native_value == 9952


@pytest.mark.parametrize(
    ("charge", "expected"),
    [
        ({"chargeConStatus": 3, "dcChargeGunConnectStatus": 1}, "ac"),
        ({"chargeConStatus": 1, "dcChargeGunConnectStatus": 3}, "dc"),
        ({"chargeConStatus": 0, "dcChargeGunConnectStatus": 0}, "none"),
        ({}, None),
    ],
)
def test_charging_type(charge, expected):
    assert _charging_type({"charge": charge}) == expected


def test_charging_type_is_translated():
    import json
    from pathlib import Path

    root = Path(__file__).parent.parent / "custom_components" / "deepal"
    for name in ("strings.json", "translations/en.json"):
        states = json.loads((root / name).read_text())["entity"]["sensor"]["charging_type"]["state"]
        assert states == {"none": "None", "ac": "AC", "dc": "DC"}


@pytest.mark.parametrize("name", ["DeepalMqttDataSensor", "DeepalSdaDataSensor"])
def test_raw_signal_sensors_stay_out_of_the_activity_log(name):
    from custom_components.deepal import sensor

    cls = getattr(sensor, name)
    assert cls._attr_native_unit_of_measurement == "signals"
    assert cls._attr_state_class == sensor.SensorStateClass.MEASUREMENT


@pytest.mark.parametrize(("status", "expected"), [(1, 0), (0, 0), (6, None), (None, None)])
def test_no_estimate_reads_zero_unless_charging(status, expected):
    from custom_components.deepal.sensor import SENSORS, DeepalSensor

    description = next(d for d in SENSORS if d.key == "remain_charge_time")
    sensor = object.__new__(DeepalSensor)
    sensor.entity_description = description
    charge = {"remainChargeTime": 8191.0} | ({} if status is None else {"chargeStatus": status})
    sensor.coordinator = types.SimpleNamespace(data={"condition": {"charge": charge}})
    assert sensor.native_value == expected
