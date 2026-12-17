"""Live MQTT: on by default for new S07 setups, unchanged for existing installs."""

from __future__ import annotations

import asyncio
import types

from custom_components.deepal import async_migrate_entry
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


class _Entries:
    def __init__(self):
        self.updates = []

    def async_update_entry(self, entry, **kwargs):
        self.updates.append(kwargs)
        for key, value in kwargs.items():
            setattr(entry, key, value)


def _migrate(data, options, minor=1):
    entries = _Entries()
    hass = types.SimpleNamespace(config_entries=entries)
    entry = types.SimpleNamespace(version=1, minor_version=minor, data=data, options=options)
    assert asyncio.run(async_migrate_entry(hass, entry)) is True
    return entry, entries.updates


def test_an_existing_install_that_never_chose_keeps_it_off():
    entry, _ = _migrate({}, {"scan_interval": 60})
    assert entry.options == {"scan_interval": 60, CONF_ENABLE_LIVE_MQTT: False}
    assert entry.minor_version == 2


def test_an_existing_choice_is_kept():
    entry, _ = _migrate({}, {CONF_ENABLE_LIVE_MQTT: True})
    assert entry.options == {CONF_ENABLE_LIVE_MQTT: True}
    entry, _ = _migrate({CONF_ENABLE_LIVE_MQTT: True}, {})
    assert CONF_ENABLE_LIVE_MQTT not in entry.options


def test_an_already_migrated_entry_is_left_alone():
    _, updates = _migrate({}, {}, minor=2)
    assert updates == []
