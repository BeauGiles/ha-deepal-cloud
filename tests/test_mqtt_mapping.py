"""S05 (MQTT) parameter mapping into the shared condition."""

from __future__ import annotations

import pytest

from custom_components.deepal.api import _iso_to_millis
from custom_components.deepal.api import _mqtt_condition_from_params as mqtt


@pytest.mark.parametrize(
    ("side", "doors", "windows", "driver_seat"),
    [
        ("RHD", [0, 1], [0, 50], "rightFront"),
        ("LHD", [1, 0], [50, 0], "leftFront"),
        # Unknown side keeps the arrangement used before drive-side support.
        (None, [1, 0], [50, 0], "rightFront"),
    ],
)
def test_drive_side_placement(side, doors, windows, driver_seat):
    condition = mqtt(
        {
            "driverDoor": 1,
            "passengerDoor": 0,
            "diverWindow": 50,
            "passengerWindow": 0,
            "driverSeatHeatStatus": 3,
        },
        side,
    )
    assert condition["door"]["doors"][:2] == doors
    assert condition["window"]["windows"][:2] == windows
    assert condition["seat"][driver_seat]["heatStatus"] == 3


class TestAliases:
    def test_misspelled_dc_gun_key_is_read(self):
        # The real payload spells it "dcDharge...".
        assert mqtt({"dcDhargeGunConnectionState": 3})["charge"]["dcChargeGunConnectStatus"] == 3

    def test_correctly_spelled_dc_gun_key_still_read(self):
        assert mqtt({"dcChargeGunConnectionState": 3})["charge"]["dcChargeGunConnectStatus"] == 3

    def test_misspelled_key_wins_when_both_present(self):
        params = {"dcDhargeGunConnectionState": 3, "dcChargeGunConnectionState": 0}
        assert mqtt(params)["charge"]["dcChargeGunConnectStatus"] == 3


class TestTirePressureWarning:
    def test_per_wheel_warning_flags_are_read(self):
        condition = mqtt(
            {
                "lfPressureWarning": 1,
                "rfPressureWarning": 0,
                "lrPressureWarning": 1,
                "rrPressureWarning": 0,
            }
        )
        assert condition["tire"]["leftFront"]["warning"] == 1
        assert condition["tire"]["rightFront"]["warning"] == 0
        assert condition["tire"]["leftBack"]["warning"] == 1
        assert condition["tire"]["rightBack"]["warning"] == 0

    def test_warning_is_none_when_not_reported(self):
        condition = mqtt({})
        assert condition["tire"]["leftFront"]["warning"] is None


class TestFuel:
    def test_phev_fuel_fields_are_read(self):
        # Matches a real capture: 27 L at 53% on a live S05 PHEV.
        condition = mqtt({"remainingFuel": 53, "fuelLeftover": 27, "remainedOilMile": 410})
        assert condition["fuel"]["levelPercent"] == 53
        assert condition["fuel"]["volumeL"] == 27
        assert condition["fuel"]["remainingRangeKm"] == 410

    def test_absent_entirely_on_a_bev(self):
        condition = mqtt({})
        assert condition["fuel"]["levelPercent"] is None
        assert condition["fuel"]["volumeL"] is None
        assert condition["fuel"]["remainingRangeKm"] is None

    def test_255_sentinel_is_unknown_not_255_percent(self):
        condition = mqtt({"remainingFuel": 255})
        assert condition["fuel"]["levelPercent"] is None

    @pytest.mark.parametrize("key", ["hood", "hoodStatus"])
    def test_hood_keys(self, key):
        assert mqtt({key: 1})["door"]["hood"] == 1


class TestReportTimestamp:
    def test_last_updated_time_is_preferred(self):
        params = {"lastUpdatedTime": 1_700_000_000_000, "latestDate": "2020-01-01T00:00:00Z"}
        assert mqtt(params)["lastUpdatedAt"] == 1_700_000_000_000

    def test_falls_back_to_now_without_a_timestamp(self):
        assert mqtt({})["lastUpdatedAt"] > 1_700_000_000_000

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("2026-10-13T04:02:00Z", 1_791_864_120_000),
            (1_791_864_120_000, 1_791_864_120_000),  # epoch ms
            (1_791_864_120, 1_791_864_120_000),  # epoch s
            ("1791864120", 1_791_864_120_000),
            (None, None),
            ("", None),
            ("not a date", None),
            (True, None),
        ],
    )
    def test_iso_to_millis(self, value, expected):
        assert _iso_to_millis(value) == expected


def test_charge_time_sentinel_is_unknown():
    assert mqtt({"chargDeltMins": 8191})["charge"]["remainChargeTime"] is None
    assert mqtt({"chargDeltMins": 95})["charge"]["remainChargeTime"] == 95


def test_mqtt_unmapped_attributes_are_flat_redacted_and_exclude_mapped():
    from custom_components.deepal.api import mqtt_unmapped_attributes

    attrs = mqtt_unmapped_attributes(
        {"ChrgSts": 1, "SomeUnknownMqttSignal": 42, "vin": "LDP0000VINSECRET1", "icon": "x", "friendly_name": "y"}
    )
    assert attrs["SomeUnknownMqttSignal"] == 42
    assert "ChrgSts" not in attrs  # already mapped to an entity
    assert "icon" not in attrs and "friendly_name" not in attrs  # would overwrite HA's own attributes
    assert "LDP0000VINSECRET1" not in str(attrs)
    assert mqtt_unmapped_attributes(None) == {}
