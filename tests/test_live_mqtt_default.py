"""Live MQTT: on by default for every S07 unless unticked; opt-in elsewhere."""

from __future__ import annotations

from custom_components.deepal.const import CONF_ENABLE_LIVE_MQTT, live_mqtt_enabled

S07 = {"protocolType": "TLV"}
S05 = {"protocolType": "MQTT"}
E07 = {"protocolType": "SDA-MQTT"}


def test_default_is_on_for_the_s07_only():
    assert live_mqtt_enabled({}, S07) is True
    assert live_mqtt_enabled({}, S05) is False
    assert live_mqtt_enabled({}, E07) is False
    assert live_mqtt_enabled({}, None) is False


def test_a_saved_choice_wins():
    assert live_mqtt_enabled({CONF_ENABLE_LIVE_MQTT: False}, S07) is False
    assert live_mqtt_enabled({CONF_ENABLE_LIVE_MQTT: True}, S05) is True


def test_an_existing_install_that_never_chose_gets_it_on():
    # No migration: an S07 entry with no saved choice follows the new default.
    assert live_mqtt_enabled({"scan_interval": 60}, S07) is True
