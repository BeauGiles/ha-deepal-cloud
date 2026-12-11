"""power_status is a power/ignition state (Off/On), not a gear/drive-mode label.

Verified against Sunek0/ha-deepal-alternative (MIT), which reverse-engineered
vehicleStatus.powerStatus with a real test suite: 0 = off, non-zero = on. It
was previously mislabeled here as "Idle"/"Drive", which implied a gear state
this field doesn't actually carry.
"""

from __future__ import annotations

import types

import pytest

from custom_components.deepal import sensor


def _description():
    return next(d for d in sensor.SENSORS if d.key == "power_status")


def _sensor(power_status):
    entity = sensor.DeepalSensor.__new__(sensor.DeepalSensor)
    entity.entity_description = _description()
    entity.coordinator = types.SimpleNamespace(data={"condition": {"vehicleStatus": {"powerStatus": power_status}}})
    return entity


class TestPowerStatusLabel:
    def test_zero_is_off(self):
        assert _sensor(0).native_value == "Off"

    def test_two_is_on(self):
        assert _sensor(2).native_value == "On"

    def test_three_is_on(self):
        assert _sensor(3).native_value == "On"

    @pytest.mark.parametrize("value", [1, 99])
    def test_anything_else_is_unknown(self, value):
        assert _sensor(value).native_value == f"Unknown ({value})"

    def test_not_drive_or_idle(self):
        """Regression: these previously-used labels implied a gear state."""
        assert _sensor(0).native_value != "Idle"
        assert _sensor(2).native_value != "Drive"
