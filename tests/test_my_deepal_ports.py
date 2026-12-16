"""Ports from RaiAnsar/my-deepal (MIT): feature-list gating, charge-finished, app id, climate off."""

from __future__ import annotations

import asyncio
import json
import types
from pathlib import Path

import pytest

from custom_components.deepal import button, climate, lock, number, switch
from custom_components.deepal import time as deepal_time
from custom_components.deepal.api import DeepalClient, settle_charge_status
from custom_components.deepal.capabilities import capabilities_from, filter_offered, offers

# An AU S07's real confList (diagnostics, 2026-12-16).
S07_CONF_LIST = [
    "#remainingChargingTime", "#battery", "BTFlash", "BTWindowSW", "#ota", "#lockControl", "#bluetooth",
    "BatteryChargingPlan", "#operatingStatus", "WindowSlightlyDown", "TrunkAutoSW", "#innerTemp", "ACSW",
    "#trunkOpenLockBtn", "#trunkControlBT", "#socLeft", "CarSharing", "#heat3", "DriverSeatVentilatorLevel",
    "DriverSeatHeaterLevel", "#airStatus-test", "#windowOpenBT", "WindowSW", "#acClose", "FronSeatHeaterSW",
    "ACTemperature", "#bluetoothStartPopup", "#findCarBT", "BTDoorLock", "#chargingGunConStatus", "#drivingInfo",
    "#vent3", "#windowCloseBT", "TrunkUnlock", "#findCar", "#lampStatus", "#windowClose", "#steeringWheelControl",
    "#chargingInfo", "#acStatus", "#bodyInfo", "#acModel", "SoftwareUpdate", "#carStatusTips", "#driverLockStatus",
    "DriverSeatVentilatorSW", "#windowStatus", "#fullPrivacyMode", "#chargeSet", "Fash", "#carConditionButton",
    "BTUnlock", "#basicControl", "#thermostaticCabinStatus", "#trunkStatus", "#more", "#charingCurrent",
    "BatteryMaxSoc", "#totalMileage", "#windowControl", "#carCondition", "#doorStatus", "FronSeatVentilationLevel",
    "DoorLock", "#chargingScheduleEndTimeOptional", "FronSeatVentilationSW", "#lockControlBT",
    "#chargingScheduleStartTime", "#trunkControl", "#innerCondition", "#chargingScheduleEndTime",
    "DriverSeatHeaterSW", "#Mileage", "#seatControl", "BatteryChargerSW", "#pingboBluetooth", "#acOpen",
    "BTFlashHonk", "SteeringWheelSW", "#charingCurrentType", "#acTempSetting", "#chargingStatus", "#bluetoothType",
    "FronSeatHeaterLevel", "FlashHonk", "BTView",
]


# --- capabilities -------------------------------------------------------------


class TestCapabilities:
    def test_s07_list_offers_every_control_but_defrost(self):
        caps = capabilities_from(S07_CONF_LIST)
        assert {key for key, offered in caps.items() if not offered} == {"defrost"}

    def test_unknown_list_offers_everything(self):
        for codes in (None, [], {"confList": []}):
            assert capabilities_from(codes) is None
        assert offers(types.SimpleNamespace(feature_codes=None), "windows")

    def test_both_spellings_match(self):
        caps = capabilities_from(["#driverSeatHeat", "#passenger-seat-vent", "acopen"])
        assert caps["driver_seat_heat"] and caps["passenger_seat_vent"] and caps["climate"]
        assert not caps["passenger_seat_heat"] and not caps["windows"]

    def test_sparse_list_refuses_missing_controls(self):
        coordinator = types.SimpleNamespace(feature_codes=["ACSW", "DoorLock"])
        assert offers(coordinator, "climate") and offers(coordinator, "lock")
        assert not offers(coordinator, "windows") and not offers(coordinator, "steering_heat")

    def test_registered_entity_is_kept_even_when_not_offered(self, monkeypatch):
        from homeassistant.helpers import entity_registry as er

        registered = {("number", "deepal", "1_seat")}
        registry = types.SimpleNamespace(async_get_entity_id=lambda *key: "number.x" if key in registered else None)
        monkeypatch.setattr(er, "async_get", lambda hass: registry, raising=False)
        coordinator = types.SimpleNamespace(feature_codes=["ACSW"])
        kept_entity = types.SimpleNamespace(_attr_unique_id="1_seat")
        dropped_entity = types.SimpleNamespace(_attr_unique_id="1_other")
        kept = filter_offered(
            object(), coordinator, "number", [(kept_entity, "driver_seat_heat"), (dropped_entity, "driver_seat_heat")]
        )
        assert kept == [kept_entity]


def _rest_coordinator(feature_codes):
    return types.SimpleNamespace(
        vehicle_id="1",
        vehicle_uses_mqtt=False,
        s05_charge_schedule_supported=False,
        mqtt_commands_supported=False,
        _live_session_is_tlv=False,
        data={},
        feature_codes=feature_codes,
        client=types.SimpleNamespace(commands_enabled=True),
    )


def _setup(module, coordinator):
    added = []
    entry = types.SimpleNamespace(runtime_data=coordinator)
    asyncio.run(module.async_setup_entry(None, entry, added.extend))
    return added


@pytest.mark.parametrize("module", [button, climate, lock, number, switch, deepal_time])
def test_s07_list_keeps_every_control_it_had(module):
    assert len(_setup(module, _rest_coordinator(S07_CONF_LIST))) == len(_setup(module, _rest_coordinator(None)))


def test_sparse_list_drops_controls_it_does_not_offer():
    coordinator = _rest_coordinator(["ACSW"])
    assert len(_setup(climate, coordinator)) == 1
    assert _setup(lock, coordinator) == []
    assert _setup(number, coordinator) == []
    assert _setup(deepal_time, coordinator) == []
    assert [type(e) for e in _setup(button, coordinator)] == [button.DeepalRefreshButton]


# --- charge finished ----------------------------------------------------------


def _charging(soc, current, status=6):
    return {
        "vehicleStatus": {"soc": soc},
        "charge": {"chargeStatus": status, "chargeCurrent": current, "remainChargeTime": 0},
    }


class TestSettleChargeStatus:
    def test_full_with_no_current_is_not_charging(self):
        assert settle_charge_status(_charging(100, 0.0), None)["charge"]["chargeStatus"] == 1

    def test_current_flowing_is_charging(self):
        assert settle_charge_status(_charging(100, 6.0), None)["charge"]["chargeStatus"] == 6
        assert settle_charge_status(_charging(80, 6.0), None)["charge"]["chargeStatus"] == 6

    def test_one_blip_below_full_keeps_charging(self):
        assert settle_charge_status(_charging(80, 0.0), _charging(79, 7.0))["charge"]["chargeStatus"] == 6

    def test_second_read_without_current_stops_charging(self):
        assert settle_charge_status(_charging(80, 0.0), _charging(80, 0.0))["charge"]["chargeStatus"] == 1
        assert settle_charge_status(_charging(80, 0.0), None)["charge"]["chargeStatus"] == 1

    def test_no_current_reading_leaves_it_alone(self):
        assert settle_charge_status(_charging(100, None), None)["charge"]["chargeStatus"] == 6

    def test_not_charging_is_untouched(self):
        condition = _charging(100, 0.0, status=1)
        assert settle_charge_status(condition, None) is condition


# --- app id -------------------------------------------------------------------


def _client(**kwargs):
    return DeepalClient(
        None,
        access_token="t",
        refresh_token=None,
        country="SG",
        language="en",
        app_version="V1.12.0",
        device_id="d",
        **kwargs,
    )


def test_app_id_header_defaults_to_deepal_app():
    assert _client()._headers()["appid"] == "ca"
    assert _client(app_id="changan")._headers()["appid"] == "changan"


def test_app_id_is_translated_everywhere():
    translations = Path(__file__).resolve().parents[1] / "custom_components" / "deepal" / "translations"
    for path in translations.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data["selector"]["app_id"]["options"]) == {"ca", "changan"}, path.name
        assert data["config"]["step"]["user"]["data"]["app_id"], path.name


# --- climate off --------------------------------------------------------------


@pytest.mark.parametrize(
    ("target", "run_time", "expected_temp", "expected_run"),
    [(22.5, 30, 220, 30), (float("nan"), 30, 220, 30), (255, 99, 320, 30), (19, 10, 190, 10)],
)
def test_climate_off_sends_valid_values(target, run_time, expected_temp, expected_run):
    client = _client()
    sent = {}

    async def signed(**kwargs):
        sent.update(kwargs["payload"])
        return "id"

    client._signed_command = signed
    asyncio.run(client.control_air_conditioner(vehicle_id="1", enabled=False, target_temp_c=target, run_time=run_time))
    assert (sent["targetTemp"], sent["runTime"]) == (expected_temp, expected_run)
