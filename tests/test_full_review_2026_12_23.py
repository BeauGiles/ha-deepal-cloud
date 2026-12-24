"""The full review of 2026-12-23: twelve fixes, the S05/E07 values shown, and hidden controls."""

from __future__ import annotations

import asyncio
import gzip
import sys
import types
from datetime import time as dt_time

import pytest

from custom_components.deepal import api, button, capabilities, charge_schedule, climate, lock, number, sensor, switch
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal import time as time_module
from custom_components.deepal.api import DeepalApiError, DeepalClient
from custom_components.deepal.binary_sensor import BINARY_SENSORS, _binary_supported
from custom_components.deepal.const import OTA_REFRESH_INTERVAL
from tests.test_efficiencies import PLAN, s05  # noqa: F401 - fixture
from tests.test_s07_live_mqtt import make_coordinator
from tests.test_upstream_b8_ports import _s05_schedule_switch

BINARY = {description.key: description for description in BINARY_SENSORS}
SENSOR = {description.key: description for description in sensor.SENSORS}
ON = {"powerStatusFeedBack": 2, "soc": 80}
HEALTHY = {"airBagSysStatus": 0, "absAntiLockBrakingSysStatus": 0, "powerSteeringSysStatus": 0}


def is_on(key, condition):
    return BINARY[key].value_fn(condition)


def s05_report(**params):
    return api._mqtt_condition_from_params(params, "RHD")


# --- 1 and 2: firmware details -----------------------------------------------


class VotaClient:
    def __init__(self):
        self.failing, self.reads = set(), 0

    async def _probe_app_apigw(self, path, **_):
        self.reads += 1
        leaf = path.rsplit("/", 1)[1]
        if leaf in self.failing:
            raise DeepalApiError("timeout")
        return {"leaf": leaf}

    async def ota_status(self, vehicle_id):
        return {}

    ota_current_version = ota_status
    ota_vota = DeepalClient.ota_vota


def test_a_partly_failed_firmware_read_is_retried_in_ten_minutes(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: clock["t"]))
    coordinator, _ = make_coordinator()
    coordinator.client, coordinator.vehicle_id = VotaClient(), "1"

    def read():
        return asyncio.run(coordinator._async_ota_info({"protocolType": "TLV", "vin": "V"}))[2]

    coordinator.client.failing = {"current-version"}
    assert set(read()) == {"latest_version", "upgrade_status"}
    clock["t"] += 599
    read()
    assert coordinator.client.reads == 3
    clock["t"] += 1
    coordinator.client.failing = {"latest-version"}
    # The one that fails now keeps its last answer.
    assert set(read()) == {"current_version", "latest_version", "upgrade_status"}
    clock["t"] += 600
    coordinator.client.failing = set()
    read()
    assert coordinator.client.reads == 9
    clock["t"] += OTA_REFRESH_INTERVAL - 1
    read()
    assert coordinator.client.reads == 9


# --- 3: door lock ------------------------------------------------------------


@pytest.mark.parametrize(
    ("driver", "passenger", "locked"),
    [
        (0, 0, True),
        (0, 1, False),
        (None, 1, False),
        (0, None, None),
        (3, 0, None),
        (None, None, None),
    ],
)
def test_a_missing_lock_reading_is_not_unlocked(driver, passenger, locked):
    entity = object.__new__(lock.DeepalDoorLock)
    condition = {"door": {"driverLock": driver, "passengerLock": passenger}}
    entity.coordinator = types.SimpleNamespace(data={"condition": condition})
    assert entity.is_locked is locked
    assert is_on("driver_lock", condition) is {0: True, 1: False}.get(driver)


# --- 4, 5 and 6: S05 values lost between polls ---------------------------------


def test_an_s05_push_keeps_the_front_seat_readings():
    coordinator, captured = make_coordinator("MQTT")
    coordinator.client = types.SimpleNamespace(commands_enabled=False)
    coordinator._on_live_condition(s05_report(driverSeatHeatStatus=2, passengerSeatAirStatus=1))
    assert is_on("driver_seat_heater_on", captured["condition"]) is True
    assert is_on("front_passenger_seat_ventilation_on", captured["condition"]) is True


def test_a_wake_refresh_keeps_the_plan_and_corrects_the_charge_status(s05):  # noqa: F811
    s05.poll()
    s05.coordinator._forget_charge_plan()
    s05.coordinator._async_set_condition(s05_report(ChrgSts=3, BattACChrgInCurr=0, soc=100))
    charge = s05.captured["condition"]["charge"]
    assert charge["chargePlanList"] == PLAN and charge["chargeStatus"] == 1


def test_a_failed_read_after_a_command_keeps_the_plan(s05):  # noqa: F811
    s05.poll()
    s05.coordinator._forget_charge_plan()
    s05.client.error = DeepalApiError("down")
    assert s05.poll() == PLAN
    # Still due long after the settling time, as nothing has been read since.
    s05.clock["t"] += 600
    calls = s05.client.calls
    s05.poll()
    assert s05.client.calls == calls + 1


# --- 7 and 8: electric S05 charging schedule ----------------------------------

UNTIL_FULL = {"planId": "7", "startTime": "2200", "startSwitch": 1, "endSwitch": 0, "isValid": 1}


def _set_end(entity, coordinator):
    end = time_module.DeepalChargeScheduleTime(coordinator, "charge_schedule_end_time", "End", "endTime")
    end.coordinator, end.async_execute_command = coordinator, entity.async_execute_command
    return end.async_set_value(dt_time(6))


@pytest.mark.parametrize(
    "act", [lambda entity, _: entity.async_set_charge_window(dt_time(22), dt_time(6)), _set_end], ids=["service", "time"]
)
@pytest.mark.parametrize(
    ("plan", "mqtt", "end_enabled"),
    [
        (UNTIL_FULL, True, True),
        ({**UNTIL_FULL, "startSwitch": 0}, True, False),
        # An end that is there but switched off stays off, as does the S07's.
        ({**UNTIL_FULL, "endTime": "0500"}, True, False),
        (UNTIL_FULL, False, False),
    ],
)
def test_a_new_end_time_is_switched_on_for_a_charge_until_full_plan(act, plan, mqtt, end_enabled):
    _, coordinator, entity = _s05_schedule_switch(plan)
    coordinator.vehicle_uses_mqtt = mqtt
    asyncio.run(act(entity, coordinator))
    sent = coordinator.client.calls[0]
    assert (sent["end_time"], sent["end_enabled"]) == ("0600", end_enabled)


@pytest.mark.parametrize(("reads_needed", "applied"), [(1, True), (6, True), (7, False)])
def test_switching_the_schedule_waits_for_the_car(monkeypatch, reads_needed, applied):
    monkeypatch.setattr(charge_schedule, "SETTLE_SECONDS", 0)
    plan = {"planId": "7", "startTime": "0100", "endTime": "0600", "startSwitch": 1, "endSwitch": 1, "isValid": 0}
    _, coordinator, entity = _s05_schedule_switch(plan)
    reads = []

    async def condition(vehicle_id):
        reads.append(1)
        if len(reads) == 1 and reads_needed > 1:
            raise DeepalApiError("one failed read")
        return {"charge": {"chargePlanList": [{**plan, "isValid": int(len(reads) >= reads_needed)}]}}

    def show(plans):
        coordinator.data["condition"]["charge"]["chargePlanList"] = plans

    coordinator.client.condition, coordinator.async_set_charge_plans = condition, show
    if applied:
        asyncio.run(entity.async_turn_on())
        assert len(reads) == reads_needed
    else:
        with pytest.raises(switch.HomeAssistantError, match="isn't switched on"):
            asyncio.run(entity.async_turn_on())


# --- 9: S05 airbag, ABS and power steering lights ------------------------------


@pytest.fixture
def rest(monkeypatch):
    """An S05 coordinator whose REST condition is ``rest.status``, on a settable clock."""
    clock = types.SimpleNamespace(now=1000.0)
    monkeypatch.setattr(
        coordinator_module, "time", types.SimpleNamespace(monotonic=lambda: clock.now, time=lambda: clock.now)
    )
    coordinator, captured = make_coordinator("MQTT")
    state = types.SimpleNamespace(clock=clock, coordinator=coordinator, captured=captured, calls=0)
    state.status = {"powerStatus": 2, **HEALTHY}

    async def condition(vehicle_id):
        state.calls += 1
        if state.status is None:
            raise DeepalApiError("down")
        return {"vehicleStatus": state.status, "charge": {"chargePlanList": PLAN}}

    coordinator.client, coordinator.vehicle_id = types.SimpleNamespace(condition=condition), "1"

    def poll(**params):
        report = s05_report(**{**ON, **params})
        asyncio.run(coordinator._async_overlay_rest_values(report, charge_plan=False))
        return report

    state.poll = poll
    return state


def test_the_rest_only_lights_work_over_mqtt(rest):
    condition = rest.poll()
    assert [is_on(key, condition) for key in ("warning_airbag", "warning_abs", "warning_eps")] == [False] * 3
    # A plan is not shown while remote commands are off.
    assert "chargePlanList" not in condition["charge"]
    rest.status = {**rest.status, "absAntiLockBrakingSysStatus": 1}
    rest.clock.now += 299
    assert is_on("warning_abs", rest.poll()) is False and rest.calls == 1
    rest.clock.now += 1
    assert is_on("warning_abs", rest.poll()) is True and rest.calls == 2
    rest.coordinator._on_live_condition(s05_report(**ON))
    assert is_on("warning_abs", rest.captured["condition"]) is True


def test_the_rest_only_lights_are_not_read_while_the_car_is_off(rest):
    assert is_on("warning_airbag", rest.poll(powerStatusFeedBack=0)) is None
    assert rest.calls == 0


@pytest.mark.parametrize("status", [None, {"powerStatus": 0, **HEALTHY, "airBagSysStatus": 1}])
def test_a_failed_or_sleeping_read_shows_no_light(rest, status):
    rest.status = status
    assert is_on("warning_airbag", rest.poll()) is None


def test_the_plan_and_the_lights_share_one_read(rest):
    report = s05_report(**ON)
    asyncio.run(rest.coordinator._async_overlay_rest_values(report))
    assert rest.calls == 1
    assert report["charge"]["chargePlanList"] == PLAN and is_on("warning_airbag", report) is False


# --- 10 and 11: E07 plugs ------------------------------------------------------


@pytest.mark.parametrize(
    ("signals", "cable", "dc", "kind"),
    [
        ({"BcuChrgSts": 1, "DcChrgCnctrSts": 2, "AcChrgCnctrSts": 0, "BcuBattI": -80}, True, True, "dc"),
        ({"BcuChrgSts": 0, "DcChrgCnctrSts": 2, "AcChrgCnctrSts": 0}, True, True, "dc"),
        ({"BcuChrgSts": 1, "AcChrgCnctrSts": 2, "DcChrgCnctrSts": 0, "BcuBattI": -20}, True, False, "ac"),
        ({"BcuChrgSts": 0, "AcChrgCnctrSts": 0, "DcChrgCnctrSts": 0}, False, False, "none"),
        ({"VIUSocDisp": 50}, None, None, None),
    ],
)
def test_e07_plug_signals(signals, cable, dc, kind):
    condition = api._sda_condition_from_params(signals)
    assert is_on("charge_con_status", condition) is cable
    assert is_on("dc_charge_gun_connect_status", condition) is dc
    assert sensor._charging_type(condition) == kind


# --- 12: damaged MQTT messages -------------------------------------------------


def _damaged():
    blob = gzip.compress(b'[{"a": 1}]' * 50)
    return {
        "cut": blob[:-12],
        "checksum": blob[:-8] + b"\0\0\0\0" + blob[-4:],
        # A reserved deflate block type: zlib.error.
        "deflate": blob[:10] + b"\x07" + blob[11:],
    }


@pytest.mark.parametrize("kind", ["cut", "checksum", "deflate"])
def test_a_damaged_message_is_skipped_or_reported(monkeypatch, kind):
    monkeypatch.setattr(api, "_mqtt_aes_decrypt", lambda *_: gzip.decompress(_damaged()[kind]))
    assert object.__new__(DeepalClient)._mqtt_service_items({"r": "1", "rs": "x"}, "key") == []
    with pytest.raises(DeepalApiError, match="Could not decrypt"):
        api._mqtt_command_response_items({"rs": "x"}, "key", "1")


# --- values that were read but not shown ---------------------------------------


def _shown(key, condition):
    description = SENSOR[key]
    return sensor._sensor_supported(description)({"condition": condition}) and sensor._path_value(
        condition, description.path
    )


def test_s05_values_are_shown():
    condition = s05_report(skyWindowDegree=40, airConditioningHairRatings=4, airRecycleStatus=1, chargeCoverStatus=1)
    assert _shown("sunroof_position", condition) == 40
    assert _shown("fan_level", condition) == 4
    assert is_on("air_recirculation", condition) is True
    assert is_on("charge_flap", condition) is True


def test_s05_values_without_a_reading_are_not_shown():
    condition = s05_report(skyWindowDegree=255, airRecycleStatus=3, chargeCoverStatus=3)
    assert not _shown("sunroof_position", condition) and not _shown("fan_level", condition)
    for key in ("air_recirculation", "charge_flap"):
        assert not _binary_supported(BINARY[key])({"condition": condition})


def test_e07_charge_limit_is_shown():
    assert _shown("charge_limit", api._sda_condition_from_params({"TboxSocChrgTarSet": 80})) == 80


# --- controls only with remote commands ----------------------------------------


def _car(kind, commands):
    return types.SimpleNamespace(
        vehicle_id="1",
        vehicle_uses_mqtt=kind != "S07",
        mqtt_commands_supported=kind == "S05",
        client=types.SimpleNamespace(commands_enabled=commands),
        data={"condition": {}},
    )


def _created(coordinator):
    created = []
    entry = types.SimpleNamespace(runtime_data=coordinator)
    for module in (button, lock, number, switch, time_module):
        asyncio.run(module.async_setup_entry(None, entry, created.extend))
    return {entity._attr_unique_id.split("_", 1)[1] for entity in created}


@pytest.mark.parametrize(("kind", "commands"), [("S07", False), ("S05", False), ("E07", False), ("E07", True)])
def test_no_controls_without_remote_commands(kind, commands):
    coordinator = _car(kind, commands)
    assert _created(coordinator) == {"refresh"}
    entity = climate.DeepalClimate(coordinator)
    entity.coordinator = coordinator
    with pytest.raises(climate.HomeAssistantError, match="remote commands"):
        asyncio.run(entity.async_turn_on())


def test_an_s07_with_remote_commands_has_every_control():
    created = _created(_car("S07", True))
    assert len(created) == 17  # with Refresh; not defrost, which needs the feature list to offer it
    assert {"doors_lock", "flash_lights", "charge_limit_control", "charge_schedule_control"} <= created


class Registry:
    def __init__(self, *entries):
        self.items = [
            types.SimpleNamespace(domain=domain, unique_id=f"1_{key}", entity_id=f"{domain}.{key}") for domain, key in entries
        ]

    def async_remove(self, entity_id):
        self.items = [item for item in self.items if item.entity_id != entity_id]


KEPT = [
    ("button", "refresh"),
    ("button", "mqtt_request_test"),
    ("switch", "long_live_connection"),
    ("climate", "cabin_climate"),
    ("binary_sensor", "driver_lock"),
    ("sensor", "soc"),
]


@pytest.mark.parametrize(
    ("commands", "removed", "stays"),
    [
        (
            False,
            [("lock", "doors_lock"), ("number", "charge_limit_control"), ("switch", "charge_schedule_control")],
            ("sensor", "charge_limit"),
        ),
        (True, [("sensor", "charge_limit"), ("binary_sensor", "front_trunk")], ("lock", "doors_lock")),
    ],
)
def test_entities_left_over_by_the_remote_commands_option_are_removed(monkeypatch, commands, removed, stays):
    registry = Registry(*KEPT, stays, *removed)
    module = types.SimpleNamespace(
        async_get=lambda hass: registry, async_entries_for_config_entry=lambda reg, entry_id: list(reg.items)
    )
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.entity_registry", module)
    monkeypatch.setattr(sys.modules["homeassistant.helpers"], "entity_registry", module, raising=False)
    capabilities.async_remove_unused_entities(None, types.SimpleNamespace(entry_id="e"), _car("S07", commands))
    assert {item.entity_id for item in registry.items} == {f"{d}.{k}" for d, k in [*KEPT, stays]}
