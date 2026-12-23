"""The charging schedule's on/off reading, and the S05 plug-in hybrid's plan flow."""

from __future__ import annotations

import asyncio
import types
from datetime import time as dt_time

import pytest

from custom_components.deepal import charge_schedule, switch
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal import time as time_module
from custom_components.deepal.api import DeepalApiError, DeepalClient, DeepalCommandAuthError
from tests.test_efficiencies import s05  # noqa: F401 - fixture
from tests.test_s07_live_mqtt import make_coordinator
from tests.test_upstream_b8_ports import _s05_schedule_switch

UNTIL_FULL = {"planId": "7", "startTime": "2200", "startSwitch": 1}


# --- reading on or off -------------------------------------------------------


@pytest.mark.parametrize(
    ("plan", "mqtt", "expected"),
    [
        # S05: isValid decides.
        ({**UNTIL_FULL, "isValid": 1}, True, True),
        ({**UNTIL_FULL, "isValid": 0}, True, False),
        ({"isValid": 0, "startSwitch": 1, "endSwitch": 1}, True, False),
        ({"isValid": "1", "startSwitch": 0, "endSwitch": 0}, True, True),
        ({"startSwitch": 1, "endSwitch": 1}, True, True),
        # S07: a 1 means on, a 0 leaves it to the switches.
        ({**UNTIL_FULL, "isValid": 1}, False, True),
        ({**UNTIL_FULL, "isValid": 0}, False, False),
        ({"isValid": 0, "startSwitch": 1, "endSwitch": 1}, False, True),
        (None, True, None),
    ],
)
def test_schedule_on_or_off(plan, mqtt, expected):
    _, coordinator, entity = _s05_schedule_switch(plan)
    coordinator.vehicle_uses_mqtt = mqtt
    assert entity.is_on is expected


@pytest.mark.parametrize(("end", "end_enabled"), [(None, False), ("0600", None)])
def test_switching_on_the_electric_s05_keeps_until_full(end, end_enabled):
    plan = {**UNTIL_FULL, "isValid": 0, "endTime": end}
    _, coordinator, entity = _s05_schedule_switch(plan, after={**plan, "isValid": 1})
    asyncio.run(entity.async_turn_on())
    assert coordinator.client.calls[0]["end_enabled"] is end_enabled


def test_the_plan_is_read_at_each_poll_for_a_while_after_a_command(s05):  # noqa: F811
    s05.poll()
    s05.coordinator._forget_charge_plan()
    s05.poll()  # the car hasn't applied the change yet
    s05.client.plans = [{"planId": "2"}]
    s05.clock["t"] += 60
    assert s05.poll() == [{"planId": "2"}]
    s05.clock["t"] += 180
    calls = s05.client.calls
    s05.poll()
    assert s05.client.calls == calls


# --- a hybrid that behaves as Sunek0/ha-deepal-alternative found it -------------


class Car:
    """Applies a change ``delay`` reads after taking it, newest plan first."""

    commands_enabled = True
    last_mqtt_model_code = "SC6460AAAA7HEV"

    def __init__(self, *plans, delay=1, lose_adds=False, ignored_deletes=0):
        self.plans, self.delay, self.lose_adds, self.ignored = list(plans), delay, lose_adds, ignored_deletes
        self.pending, self.sent, self.next_id, self.wakes = [], [], 100, 0
        self.fail_reads = 0
        self.error = None

    async def condition(self, vehicle_id):
        if self.fail_reads:
            self.fail_reads -= 1
            raise DeepalApiError("read failed")
        self.pending = [(left - 1, change) for left, change in self.pending]
        for left, change in self.pending:
            if left < 0:
                change()
        self.pending = [item for item in self.pending if item[0] >= 0]
        return {"charge": {"chargePlanList": [dict(plan) for plan in self.plans]}}

    async def mqtt_wake(self, vehicle_id):
        self.wakes += 1

    async def control_charge_plan_add(self, *, vehicle_id, start_time, end_time, time_zone):
        if self.error:
            raise self.error
        self.sent.append(("add", start_time, end_time, time_zone))
        self.next_id += 1
        plan = {"planId": self.next_id, "startTime": start_time, "isValid": 1, "timeZone": time_zone}
        if end_time is not None:
            plan["endTime"] = end_time
        if not self.lose_adds:
            self.pending.append((self.delay, lambda: self.plans.insert(0, plan)))
        return "cmd"

    async def control_charge_plan_delete(self, *, vehicle_id, plan_id):
        self.sent.append(("delete", plan_id))
        if self.ignored:
            self.ignored -= 1
            return "cmd"

        def remove():
            self.plans = [plan for plan in self.plans if str(plan["planId"]) != plan_id]

        self.pending.append((0, remove))
        return "cmd"


def plan(plan_id, start="2200", end="0600", on=1):
    made = {"planId": plan_id, "startTime": start, "isValid": on, "timeZone": "GMT+02:00"}
    return made if end is None else {**made, "endTime": end}


@pytest.fixture
def phev(monkeypatch):
    monkeypatch.setattr(charge_schedule, "SETTLE_SECONDS", 0)

    def build(car, *, read=True):
        coordinator, _ = make_coordinator("MQTT")
        coordinator.client, coordinator.vehicle_id = car, "1"
        coordinator.entry = types.SimpleNamespace(options={}, entry_id="e")
        coordinator.hass = types.SimpleNamespace(config=types.SimpleNamespace(time_zone="Asia/Kolkata"))
        coordinator.charge_plan_lock = asyncio.Lock()
        coordinator._wake_lock = asyncio.Lock()
        coordinator._last_wake_at = None
        coordinator.async_update_listeners = lambda: None

        async def execute(send_command, **_):
            await send_command()
            coordinator._forget_charge_plan()

        coordinator.async_execute_command = execute
        charge = {"chargePlanList": [dict(item) for item in car.plans]} if read else {}
        coordinator.data = {"vehicle": {"protocolType": "MQTT"}, "condition": {"charge": charge}}

        def make(cls, *args):
            entity = cls(coordinator, *args)
            entity.coordinator = coordinator
            return entity

        return types.SimpleNamespace(
            coordinator=coordinator,
            schedule=make(switch.DeepalChargeScheduleSwitch),
            full=make(switch.DeepalChargeUntilFullSwitch),
            start=make(time_module.DeepalChargeScheduleTime, "s", "Start", "startTime"),
            end=make(time_module.DeepalChargeScheduleTime, "e", "End", "endTime"),
        )

    return build


def window(car):
    return car.start.native_value, car.end.native_value


def test_switching_on_adds_a_plan_with_the_shown_times(phev):
    car = Car(plan("1", on=0))
    ha = phev(car)
    assert ha.schedule.is_on is False
    asyncio.run(ha.schedule.async_turn_on())
    assert car.sent == [("add", "2200", "0600", "GMT+02:00")]  # the app's plan "1" is never deleted
    assert car.wakes == 1
    assert ha.schedule.is_on is True
    assert ha.schedule.extra_state_attributes["set_by"] == "home_assistant"


def test_with_no_plans_at_all_it_can_still_be_switched_on(phev):
    car = Car()
    ha = phev(car)
    assert ha.schedule.is_on is False
    asyncio.run(ha.schedule.async_turn_on())
    assert car.sent == [("add", "0000", "0800", "GMT+05:30")]


def test_not_read_yet_is_unknown(phev):
    assert phev(Car(), read=False).schedule.is_on is None


def test_switching_off_deletes_the_plan_and_keeps_the_times(phev):
    car = Car(plan(50, "2100", "0500"), plan("1", on=0))
    ha = phev(car)
    asyncio.run(ha.schedule.async_turn_off())
    assert car.sent == [("delete", "50")]
    assert ha.schedule.is_on is False
    assert window(ha) == (dt_time(21), dt_time(5))
    asyncio.run(ha.schedule.async_turn_on())
    assert car.sent[-1][:3] == ("add", "2100", "0500")


def test_an_ignored_delete_is_repeated(phev):
    car = Car(plan(50), ignored_deletes=2)
    ha = phev(car)
    asyncio.run(ha.schedule.async_turn_off())
    assert car.sent == [("delete", "50")] * 3 and ha.schedule.is_on is False


def test_a_schedule_that_stays_on_is_reported(phev):
    ha = phev(Car(plan(50), ignored_deletes=9))
    with pytest.raises(switch.HomeAssistantError, match="still on"):
        asyncio.run(ha.schedule.async_turn_off())
    assert ha.schedule.is_on is True


def test_a_time_change_adds_the_new_plan_before_deleting_the_old(phev):
    car = Car(plan(50), delay=3)
    ha = phev(car)
    asyncio.run(ha.end.async_set_value(dt_time(7)))
    assert car.sent == [("add", "2200", "0700", "GMT+02:00"), ("delete", "50")]
    assert [item["planId"] for item in car.plans] == [101]
    assert window(ha) == (dt_time(22), dt_time(7))


def test_a_lost_command_keeps_the_old_plan(phev):
    car = Car(plan(50), lose_adds=True)
    ha = phev(car)
    with pytest.raises(switch.HomeAssistantError, match="doesn't list"):
        asyncio.run(ha.end.async_set_value(dt_time(7)))
    assert [item["planId"] for item in car.plans] == [50]


def test_two_quick_edits_both_count(phev):
    car = Car(plan(50))
    ha = phev(car)

    async def edit():
        await asyncio.gather(ha.start.async_set_value(dt_time(21)), ha.end.async_set_value(dt_time(5)))

    asyncio.run(edit())
    assert window(ha) == (dt_time(21), dt_time(5))
    assert len(car.plans) == 1


def test_times_changed_while_off_send_nothing_until_switched_on(phev):
    car = Car(plan("1", on=0))
    ha = phev(car)
    asyncio.run(ha.start.async_set_value(dt_time(1)))
    asyncio.run(ha.end.async_set_value(dt_time(5)))
    assert car.sent == [] and car.wakes == 0
    assert window(ha) == (dt_time(1), dt_time(5)) and ha.schedule.is_on is False
    asyncio.run(ha.schedule.async_turn_on())
    assert car.sent[0][:3] == ("add", "0100", "0500")


def test_the_cars_own_change_replaces_times_chosen_while_off(phev):
    car = Car(plan("1", on=0))
    ha = phev(car)
    asyncio.run(ha.start.async_set_value(dt_time(1)))
    ha.coordinator.async_set_charge_plans([plan("1", "2330", "0530", on=0)])
    assert window(ha) == (dt_time(23, 30), dt_time(5, 30))


@pytest.mark.parametrize("action", ["on", "off", "time", "full", "window"])
def test_a_schedule_set_in_the_app_is_left_alone(phev, action):
    car = Car(plan("1"), plan("1", on=1))
    ha = phev(car)
    assert ha.schedule.is_on is True
    assert ha.schedule.extra_state_attributes["set_by"] == "app_or_car"
    call = {
        "on": lambda: ha.schedule.async_turn_on(),
        "off": lambda: ha.schedule.async_turn_off(),
        "time": lambda: ha.start.async_set_value(dt_time(1)),
        "full": lambda: ha.full.async_turn_on(),
        "window": lambda: ha.schedule.async_set_charge_window(dt_time(1), dt_time(5)),
    }[action]
    with pytest.raises(switch.HomeAssistantError, match="Switch it off there first"):
        asyncio.run(call())
    assert car.sent == []


def test_until_full_has_no_end_and_can_get_one_again(phev):
    car = Car(plan(50))
    ha = phev(car)
    assert ha.full.is_on is False
    asyncio.run(ha.full.async_turn_on())
    assert car.sent[0] == ("add", "2200", None, "GMT+02:00")
    assert ha.full.is_on is True and ha.schedule.is_on is True and window(ha) == (dt_time(22), None)
    asyncio.run(ha.full.async_turn_off())
    assert ha.full.is_on is False and window(ha) == (dt_time(22), dt_time(6))
    assert len(car.plans) == 1


def test_until_full_does_not_switch_the_schedule_on(phev):
    car = Car(plan("1", on=0))
    ha = phev(car)
    asyncio.run(ha.full.async_turn_on())
    assert car.sent == [] and ha.full.is_on is True and ha.schedule.is_on is False


def test_a_window_set_by_the_service(phev):
    car = Car(plan(50))
    ha = phev(car)
    with pytest.raises(switch.HomeAssistantError, match="at least 30 minutes"):
        asyncio.run(ha.schedule.async_set_charge_window(dt_time(1), dt_time(1, 10)))
    assert car.sent == []
    asyncio.run(ha.schedule.async_set_charge_window(dt_time(1), dt_time(5)))
    assert window(ha) == (dt_time(1), dt_time(5))
    sent = len(car.sent)
    asyncio.run(ha.schedule.async_set_charge_window(dt_time(1), dt_time(5)))
    assert len(car.sent) == sent  # already set


def test_a_failed_read_sends_nothing_before_and_is_retried_after(phev):
    car = Car(plan(50))
    ha = phev(car)
    car.fail_reads = 1
    with pytest.raises(switch.HomeAssistantError, match="read failed"):
        asyncio.run(ha.schedule.async_turn_off())
    assert car.sent == []

    original = car.control_charge_plan_add

    async def add(**kwargs):
        car.fail_reads = 2
        return await original(**kwargs)

    car.control_charge_plan_add = add
    asyncio.run(ha.end.async_set_value(dt_time(7)))
    assert len(car.plans) == 1 and car.plans[0]["endTime"] == "0700"


def test_a_refused_key_asks_for_a_new_login(phev, monkeypatch):
    car = Car(plan("1", on=0))
    car.error = DeepalCommandAuthError("no")
    ha = phev(car)
    asked = []
    ha.schedule.raise_command_reauth_required = asked.append
    asyncio.run(ha.schedule.async_turn_on())
    assert asked == [car.error]


def test_the_until_full_switch_is_only_for_the_hybrid():
    def names(phev_car):
        coordinator = types.SimpleNamespace(
            vehicle_id="1", vehicle_uses_mqtt=True, s05_charge_schedule_supported=True, mqtt_commands_supported=True,
            s05_phev=phev_car, client=types.SimpleNamespace(commands_enabled=True), data={"condition": {}},
        )
        added = []
        entry = types.SimpleNamespace(runtime_data=coordinator)
        asyncio.run(switch.async_setup_entry(None, entry, added.extend))
        return {entity._attr_name for entity in added}

    assert "Charging schedule until full" in names(True)
    assert "Charging schedule until full" not in names(False)


def test_the_add_and_delete_requests():
    client = object.__new__(DeepalClient)
    calls = []

    async def signed(*, path, payload, serial_type, **_):
        calls.append((path.rsplit("/", 1)[1], payload, serial_type))
        return "cmd"

    client._signed_command = signed
    asyncio.run(client.control_charge_plan_add(vehicle_id="1", start_time="2200", end_time="0600", time_zone="GMT+02:00"))
    asyncio.run(client.control_charge_plan_add(vehicle_id="1", start_time="2200", end_time=None, time_zone="GMT+02:00"))
    asyncio.run(client.control_charge_plan_delete(vehicle_id="1", plan_id="50"))
    base = {"command": "add_charge_plan", "planType": 1, "startTime": "2200", "timeFormat": 1, "timeZone": "GMT+02:00"}
    assert calls == [
        ("add-plan", {**base, "endSwitch": 1, "endTime": "0600"}, "2"),
        ("add-plan", {**base, "endSwitch": 0}, "2"),
        ("delete-plan", {"command": "delete_charge_plan", "planId": "50"}, "2"),
    ]


def test_a_second_command_soon_after_does_not_wake_again(phev):
    car = Car(plan(50))
    ha = phev(car)
    asyncio.run(ha.end.async_set_value(dt_time(7)))
    asyncio.run(ha.end.async_set_value(dt_time(8)))
    assert car.wakes == 1 and coordinator_module.WAKE_COOLDOWN > 0
