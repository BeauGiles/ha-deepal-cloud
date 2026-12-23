"""0.5.1-beta8: S07 live charging status, and fixes ported from Sunek0/ha-deepal-alternative v1.9.2-b8."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal import climate
from custom_components.deepal.api import DeepalApiError, DeepalRateLimitError
from custom_components.deepal.api import is_transient_error as _pin_check_unreachable
from custom_components.deepal.const import VEHICLE_LIST_REFRESH_INTERVAL
from tests.test_beta11 import S07, _coordinator

# --- Setting the temperature doesn't turn the AC on -------------------------


class _HVACMode:
    OFF = "off"
    HEAT_COOL = "heat_cool"


@pytest.fixture(autouse=True)
def _real_hvac_modes(monkeypatch):
    # The test stubs make every HVACMode member the same object.
    monkeypatch.setattr(climate, "HVACMode", _HVACMode)


class _Climate(climate.DeepalClimate):
    """DeepalClimate without Home Assistant: records what would be sent."""

    def __init__(self, ac_status: int, remote_temp: int = 220) -> None:
        self._pending_target_c = None
        self._hvac = {"acStatus": ac_status, "remoteTemp": remote_temp}
        self.sent: list[tuple[bool, float]] = []
        self.writes = 0

    @property
    def condition(self):
        return {"hvac": self._hvac}

    def _raise_if_read_only(self) -> None:
        return None

    def async_write_ha_state(self) -> None:
        self.writes += 1

    async def _async_send(self, *, enabled: bool, target_temperature: float) -> None:
        if enabled:
            self._pending_target_c = None
        self.sent.append((enabled, target_temperature))


def test_temperature_while_off_is_kept_not_sent():
    car = _Climate(ac_status=0)
    asyncio.run(car.async_set_temperature(temperature=19.5))
    assert car.sent == []
    assert car._target_temperature_c() == 19.5
    assert car.writes == 1


def test_turning_on_sends_the_kept_temperature():
    car = _Climate(ac_status=0)
    asyncio.run(car.async_set_temperature(temperature=19.5))
    asyncio.run(car.async_turn_on())
    assert car.sent == [(True, 19.5)]
    assert car._pending_target_c is None


def test_temperature_while_on_is_sent():
    car = _Climate(ac_status=1)
    asyncio.run(car.async_set_temperature(temperature=24.0))
    assert car.sent == [(True, 24.0)]


def test_temperature_with_heat_cool_mode_turns_on():
    car = _Climate(ac_status=0)
    asyncio.run(car.async_set_temperature(temperature=23.0, hvac_mode=_HVACMode.HEAT_COOL))
    assert car.sent == [(True, 23.0)]


# --- Startup with an empty car list ------------------------------------------


def test_empty_vehicle_list_at_startup_fails_the_refresh(monkeypatch):
    coordinator = _coordinator(monkeypatch, [1000.0])

    async def no_cars():
        return []

    coordinator.client.vehicles = no_cars
    with pytest.raises(DeepalApiError):
        asyncio.run(coordinator._async_vehicle_list())


def test_empty_vehicle_list_later_keeps_the_last_one(monkeypatch):
    clock = [1000.0]
    coordinator = _coordinator(monkeypatch, clock)
    assert asyncio.run(coordinator._async_vehicle_list()) == [S07]

    async def no_cars():
        return []

    coordinator.client.vehicles = no_cars
    clock[0] += VEHICLE_LIST_REFRESH_INTERVAL + 1
    assert asyncio.run(coordinator._async_vehicle_list()) == [S07]


# --- PIN check reports the real reason ---------------------------------------


@pytest.mark.parametrize(
    ("error", "unreachable"),
    [
        (DeepalApiError("Deepal request failed for /x after 3 attempt(s): timeout"), True),
        (DeepalApiError("Deepal HTTP error 502 for /x"), True),
        (DeepalRateLimitError("Deepal rate limit: HTTP 429 for /x"), True),
        (DeepalApiError("Deepal API error for /x: INTL_1_1_01_003 wrong code"), False),
    ],
)
def test_pin_check_failure_kinds(error, unreachable):
    assert _pin_check_unreachable(error) is unreachable


# --- S07 charging status from the live charging flag -------------------------


def test_live_charging_flag_marks_the_s07_as_charging():
    from custom_components.deepal.api import _live_plug_state

    # AU S07 on 11 kW AC, 2026-12-17: REST said chargeStatus 1 throughout.
    charging = {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0, "batteryChargeStatus": 1}
    assert _live_plug_state(charging)["chargeStatus"] == 6
    plugged_idle = {**charging, "batteryChargeStatus": 0}
    assert _live_plug_state(plugged_idle)["chargeStatus"] == 1


def test_regen_while_driving_is_not_charging():
    from custom_components.deepal.api import _live_plug_state

    # No gun connected: batteryChargeStatus is ignored.
    assert "chargeStatus" not in _live_plug_state({"acChargeGunConnectionState": 2, "batteryChargeStatus": 1})


# --- A network blip after the car accepted a command isn't a failure ---------


class _BlipClient:
    def __init__(self, failures):
        self.failures = list(failures)
        self.calls = 0

    async def control_result(self, vehicle_id, command_id):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return {"resultCode": 0}

    async def condition(self, vehicle_id):
        return {"lastUpdatedAt": "2"}


def _poll(client, timeout=30):
    from tests.test_s07_live_mqtt import make_coordinator

    coordinator, _ = make_coordinator()
    coordinator.vehicle_id = "1"
    coordinator.client = client
    coordinator._async_set_condition = lambda condition: None
    coordinator._condition_last_updated = lambda condition=None: "2"  # the data moved on
    return asyncio.run(
        coordinator.async_poll_command_update("cmd", previous_last_updated="1", timeout=timeout, interval=0)
    )


def test_a_blip_while_checking_a_command_is_retried():
    blip = DeepalApiError("Deepal request failed for /x after 3 attempt(s): timeout")
    client = _BlipClient([blip])
    _poll(client)
    assert client.calls == 2


def test_a_lasting_blip_ends_quietly_at_the_deadline():
    blip = DeepalApiError("Deepal HTTP error 502 for /x")
    _poll(_BlipClient([blip] * 1000), timeout=0)


def test_a_real_gateway_error_still_fails():
    with pytest.raises(DeepalApiError):
        _poll(_BlipClient([DeepalApiError("Deepal API error for /x: COMMON_1_1_01_009 bad")]))


# --- The live charging status holds until REST changes -----------------------


def _charge_end_coordinator():
    import time as _time

    from custom_components.deepal.api import _tlv_condition_overlay
    from tests.test_s07_live_mqtt import make_coordinator

    coordinator, _ = make_coordinator()
    # Charge done at the target, cable still in: the live flag drops to 0.
    coordinator._live_overlay = _tlv_condition_overlay(
        {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0, "batteryChargeStatus": 0}
    )
    coordinator._live_overlay_at_ms = int(_time.time() * 1000) - 30_000
    return coordinator


# REST still says charging for a while after the charge ends.
STALE_CHARGING = {
    "lastUpdatedAt": "9999999999999",
    "charge": {"chargeStatus": 6, "chargeConStatus": 3, "dcChargeGunConnectStatus": 0, "remainChargeTime": 12},
}


def test_charge_end_holds_after_the_car_sleeps():
    coordinator = _charge_end_coordinator()
    assert coordinator._merge_live_into_rest(dict(STALE_CHARGING))["charge"]["chargeStatus"] == 1
    coordinator._live_overlay_at_ms -= 3600 * 1000  # pushes stopped an hour ago
    assert coordinator._merge_live_into_rest(dict(STALE_CHARGING))["charge"]["chargeStatus"] == 1


def test_charge_end_hold_ends_when_rest_changes():
    coordinator = _charge_end_coordinator()
    coordinator._merge_live_into_rest(dict(STALE_CHARGING))
    coordinator._live_overlay_at_ms -= 3600 * 1000
    # Charging started again (say a solar top-up) while the live session was down.
    resumed = {**STALE_CHARGING, "charge": {**STALE_CHARGING["charge"], "remainChargeTime": 40}}
    assert coordinator._merge_live_into_rest(resumed)["charge"]["chargeStatus"] == 6


def test_remaining_charge_time_is_0_once_not_charging():
    from custom_components.deepal.sensor import _remaining_charge_minutes

    # Charge ended: the live estimate (8191) was dropped, the last figure was 3.
    assert _remaining_charge_minutes({"charge": {"chargeStatus": 1, "remainChargeTime": 3}}) == 0
    assert _remaining_charge_minutes({"charge": {"chargeStatus": 6, "remainChargeTime": 125}}) == 125
    assert _remaining_charge_minutes({"charge": {"remainChargeTime": 40}}) == 40


def test_ac_charging_current_is_0_once_not_charging():
    from custom_components.deepal.sensor import SENSORS, DeepalSensor

    description = next(d for d in SENSORS if d.key == "ac_charge_current")

    def value(charge):
        fake = type("FakeSensor", (DeepalSensor,), {"condition": property(lambda self: {"charge": charge})})
        sensor = object.__new__(fake)
        sensor.entity_description = description
        return sensor.native_value

    assert value({"chargeStatus": 1, "acChargeCurrent": 43.6}) == 0
    assert value({"chargeStatus": 6, "acChargeCurrent": 43.6}) == 43.6


# --- S05 charge schedule (Sunek0 b7/b8) ---------------------------------------


def _s05_schedule_switch(plan, *, after=None):
    from custom_components.deepal import switch
    from tests.test_set_charge_window import _entity, _FakeCoordinator

    coordinator = _FakeCoordinator(plan=plan)
    coordinator.vehicle_uses_mqtt = True
    entity = _entity(coordinator)

    async def execute(send_command, **_):
        await send_command()
        if after is not None:  # what the refresh after the command shows
            coordinator.data["condition"]["charge"]["chargePlanList"] = [after]

    entity.async_execute_command = execute
    return switch, coordinator, entity


def test_s05_window_under_30_minutes_is_refused_before_sending():
    from datetime import time as dt_time

    switch, coordinator, entity = _s05_schedule_switch({"planId": "7", "startSwitch": 1, "endSwitch": 1})
    with pytest.raises(switch.HomeAssistantError):
        asyncio.run(entity.async_set_charge_window(dt_time(23, 50), dt_time(0, 10)))
    assert coordinator.client.calls == []
    asyncio.run(entity.async_set_charge_window(dt_time(23, 50), dt_time(0, 20)))
    assert len(coordinator.client.calls) == 1


def test_s05_switch_off_not_shown_by_the_car_is_reported(monkeypatch):
    from custom_components.deepal import charge_schedule

    async def condition(vehicle_id):
        return {"charge": {"chargePlanList": [plan]}}

    monkeypatch.setattr(charge_schedule, "SETTLE_SECONDS", 0)
    plan = {"planId": "7", "startSwitch": 1, "endSwitch": 1, "startTime": "0100", "endTime": "0600"}
    switch, coordinator, entity = _s05_schedule_switch(plan, after=plan)
    coordinator.client.condition, coordinator.async_set_charge_plans = condition, lambda plans: None
    with pytest.raises(switch.HomeAssistantError, match="isn't switched off"):
        asyncio.run(entity.async_turn_off())


def test_s05_switch_off_confirmed_by_the_car_succeeds():
    plan = {"planId": "7", "startSwitch": 1, "endSwitch": 1, "startTime": "0100", "endTime": "0600"}
    _, _, entity = _s05_schedule_switch(plan, after={**plan, "startSwitch": 0, "endSwitch": 0})
    asyncio.run(entity.async_turn_off())


def test_s05_waiting_for_schedule_is_plugged_in_not_charging():
    from custom_components.deepal.api import _charge_state, _mqtt_charge_status, _mqtt_gun_flags
    from custom_components.deepal.coordinator import _s05_rest_waiting_for_schedule

    assert _charge_state(8) == 8
    assert _mqtt_charge_status(8) == 1
    assert _mqtt_gun_flags(8, 0, 0) == (True, False)
    rest = _s05_rest_waiting_for_schedule({"charge": {"chargeStatus": 8, "chargeConStatus": 0}})
    assert rest["charge"]["chargeStatus"] == 1
    assert rest["charge"]["chargeConStatus"] == 3


def test_a_stopped_charge_flag_reads_not_charging():
    # 2026-12-17: at each pause of a throttled AC charge, and at unplugging,
    # batteryChargeStatus went 1 -> 3 -> 0, with the gun still connected.
    from custom_components.deepal.api import _live_plug_state

    stopped = {"acChargeGunConnectionState": 1, "dcDhargeGunConnectionState": 0, "batteryChargeStatus": 3}
    assert _live_plug_state(stopped)["chargeStatus"] == 1
