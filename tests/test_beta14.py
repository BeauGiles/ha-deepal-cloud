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
