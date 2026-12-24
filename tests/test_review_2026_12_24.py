"""Fixes, speed-ups and new entities from the line-by-line review of 2026-12-24."""

import asyncio
import json
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from custom_components.deepal import binary_sensor, climate, diagnostics, sensor
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import DeepalApiError, DeepalTokens
from tests.test_s07_live_mqtt import make_coordinator
from tests.test_token_refresh import REFRESH_OK, make_client, paths


class TestTokens:
    def test_two_callers_refresh_once(self):
        """The poll and the live session finding the token expired together."""
        client = make_client([REFRESH_OK])
        post = client._post

        async def slow_post(*args, **kwargs):
            await asyncio.sleep(0.01)
            return await post(*args, **kwargs)

        client._post = slow_post

        async def both():
            return await asyncio.gather(client.refresh_tokens(), client.refresh_tokens())

        first, second = asyncio.run(both())
        assert first.access_token == second.access_token == "NEW"
        assert len(paths(client)) == 1

    def test_a_later_refresh_still_runs(self):
        client = make_client([REFRESH_OK, REFRESH_OK])
        asyncio.run(client.refresh_tokens())
        asyncio.run(client.refresh_tokens())
        assert len(paths(client)) == 2

    @staticmethod
    def _saved(cac_token):
        coordinator = object.__new__(coordinator_module.DeepalDataUpdateCoordinator)
        saved = {}
        coordinator.entry = types.SimpleNamespace(data={"cac_token": "OLDCAC", "vehicle_id": "1"})
        coordinator.client = types.SimpleNamespace(tokens=DeepalTokens("NEW", "NEWREF"), cac_token=cac_token)
        coordinator.hass = types.SimpleNamespace(
            config_entries=types.SimpleNamespace(async_update_entry=lambda entry, data: saved.update(data))
        )
        coordinator.save_refreshed_tokens()
        return saved

    def test_a_new_cac_token_is_saved(self):
        assert self._saved("NEWCAC")["cac_token"] == "NEWCAC"

    def test_no_cac_token_keeps_the_saved_one(self):
        assert self._saved(None)["cac_token"] == "OLDCAC"


class TestStartup:
    def _run(self, starting):
        coordinator, _ = make_coordinator()
        coordinator.client = types.SimpleNamespace(commands_enabled=True)
        coordinator.entry = types.SimpleNamespace(options={})
        coordinator._last_active_refresh_at = None
        coordinator._live_overlay = None
        coordinator._live_mqtt_task = None
        coordinator.starting = starting
        sent = []

        async def execute(*args, **kwargs):
            sent.append(1)

        coordinator.async_execute_command = execute
        asyncio.run(coordinator._async_maybe_active_condition_refresh())
        return sent, coordinator._last_active_refresh_at

    def test_the_first_poll_does_not_wait_for_the_car(self):
        assert self._run(True) == ([], None)

    def test_the_next_one_asks_it(self):
        sent, at = self._run(False)
        assert sent == [1] and at is not None

    def test_firmware_reads_run_together(self):
        coordinator, _ = make_coordinator()
        running = {"now": 0, "most": 0}

        async def read(value):
            running["now"] += 1
            running["most"] = max(running["most"], running["now"])
            await asyncio.sleep(0)
            running["now"] -= 1
            if isinstance(value, Exception):
                raise value
            return value

        coordinator.vehicle_id = "1"
        coordinator._ota_cache = None
        coordinator.client = types.SimpleNamespace(
            ota_status=lambda _: read({"state": "INSTALLED"}),
            ota_current_version=lambda _: read(DeepalApiError("down")),
            ota_vota=lambda _: read({"current_version": {}, "latest_version": {}, "upgrade_status": {}}),
        )
        ota, version, vota = asyncio.run(coordinator._async_ota_info({"protocolType": "TLV", "vin": "V"}))
        assert running["most"] == 3
        assert ota == {"state": "INSTALLED"} and version is None and vota
        assert coordinator._ota_cache is None  # one failed: all are read again at the next poll


class TestDiagnosticsProbes:
    def test_a_few_run_at_once_and_a_failure_stays_its_own(self):
        running = {"now": 0, "most": 0}

        class Client:
            def __getattr__(self, name):
                async def probe(*args, **kwargs):
                    running["now"] += 1
                    running["most"] = max(running["most"], running["now"])
                    await asyncio.sleep(0)
                    running["now"] -= 1
                    if name == "probe_car_detail":
                        raise DeepalApiError("no")
                    return name

                return probe

        results = asyncio.run(diagnostics._run_probes(Client(), "1", source="rest", vin="V"))
        assert running["most"] == diagnostics._PROBES_AT_ONCE
        assert results["car_detail"] == {"ok": False, "error": "DeepalApiError: no"}
        assert results["charge_plans"] == {"ok": True, "data": "probe_charge_plans"}
        assert list(results)[0] == "function_config"


class TestClimateKeepsTheTarget:
    def _entity(self, fails):
        entity = object.__new__(climate.DeepalClimate)
        entity.coordinator = types.SimpleNamespace(data={"condition": {"hvac": {"acStatus": 0, "remoteTemp": 190}}})
        entity._pending_target_c = 23.0

        async def send(**kwargs):
            if fails:
                raise climate.HomeAssistantError("refused")

        entity._async_send_command = send
        return entity

    def test_a_failed_turn_on_keeps_the_chosen_temperature(self):
        entity = self._entity(True)
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity._async_send(enabled=True, target_temperature=23.0))
        assert entity._target_temperature_c() == 23.0

    def test_a_turn_on_that_worked_goes_back_to_the_cars_own(self):
        entity = self._entity(False)
        asyncio.run(entity._async_send(enabled=True, target_temperature=23.0))
        assert entity._target_temperature_c() == 19.0

    def test_the_new_target_shows_while_the_car_is_starting(self):
        """It went 22, 20, 22 on an AU S07: the car's old target showed until it answered."""
        entity = self._entity(False)
        shown = []

        async def send(**kwargs):
            shown.append(entity._target_temperature_c())

        entity._async_send_command = send
        asyncio.run(entity._async_send(enabled=True, target_temperature=22.0))
        assert shown == [22.0]

    def test_a_refused_change_while_running_shows_the_cars_target(self):
        entity = self._entity(True)
        entity._pending_target_c = None
        entity.coordinator.data["condition"]["hvac"]["acStatus"] = 1
        with pytest.raises(climate.HomeAssistantError):
            asyncio.run(entity._async_send(enabled=True, target_temperature=25.0))
        assert entity._target_temperature_c() == 19.0


@pytest.mark.parametrize(("protocol", "step"), [("TLV", 1), ("MQTT", 0.5)])
def test_only_the_s07_has_whole_degree_steps(protocol, step):
    coordinator, _ = make_coordinator()
    coordinator.data = {**(coordinator.data or {}), "vehicle": {"protocolType": protocol}}
    coordinator.vehicle_id = "1"
    assert climate.DeepalClimate(coordinator)._attr_target_temperature_step == step


T0 = datetime(2026, 12, 17, 0, 24, 52, tzinfo=UTC)


class TestChargeFinishTime:
    def _entity(self):
        entity = object.__new__(sensor.DeepalChargeFinishSensor)
        entity.coordinator = types.SimpleNamespace(data=None)
        entity._minutes = entity._finish = None
        return entity

    def _report(self, entity, minutes, after, status=6):
        entity.coordinator.data = {"condition": {"charge": {"chargeStatus": status, "remainChargeTime": minutes}}}
        entity._update_finish(T0 + timedelta(minutes=after))
        return entity.native_value

    def test_a_real_charge_moves_it_rarely(self):
        # Minutes left on an AU S07, 11 kW AC, 2026-12-17, by minutes since the first report.
        countdown = {0: 139, 3: 136, 6: 133, 9: 130, 12: 127, 15.5: 124, 45: 96, 76: 69, 88.5: 59, 95: 54, 110: 43, 131.5: 28, 146.5: 18}
        entity = self._entity()
        shown = [self._report(entity, minutes, after) for after, minutes in countdown.items()]
        assert shown[0] == datetime(2026, 12, 17, 2, 43, tzinfo=UTC)
        assert len(set(shown[:6])) == 1  # steady while the estimate is
        assert len(set(shown)) <= 6
        assert abs(shown[-1] - (T0 + timedelta(minutes=164.5))) <= timedelta(minutes=3)

    def test_the_same_report_again_does_not_push_it_later(self):
        entity = self._entity()
        first = self._report(entity, 60, 0)
        assert self._report(entity, 60, 20) == first

    @pytest.mark.parametrize(("minutes", "status"), [(8191, 6), (0, 6), (None, 6), (45, 1)])
    def test_unknown_without_a_running_estimate(self, minutes, status):
        entity = self._entity()
        self._report(entity, 60, 0)
        assert self._report(entity, minutes, 1, status) is None


class TestAwake:
    def _awake(self, *, overlay=None, age_s=0, running=True, failures=0, completed=0):
        coordinator, _ = make_coordinator()
        coordinator._live_overlay = overlay
        coordinator._live_overlay_at_ms = (datetime.now(UTC).timestamp() - age_s) * 1000
        coordinator._live_mqtt_task = types.SimpleNamespace(done=lambda: not running)
        coordinator.live_mqtt_status.update(consecutive_failures=failures, sessions_completed=completed)
        entity = object.__new__(binary_sensor.DeepalAwakeBinarySensor)
        entity.coordinator = coordinator
        return entity.is_on

    def test_on_while_the_car_pushes(self):
        assert self._awake(overlay={"door": {}}, age_s=30) is True

    def test_off_once_it_has_gone_quiet(self):
        assert self._awake(overlay={"door": {}}, age_s=180) is False
        assert self._awake(completed=1) is False

    def test_unknown_with_nothing_to_go_by(self):
        assert self._awake() is None  # just started
        assert self._awake(overlay={"door": {}}, age_s=180, failures=1) is None
        assert self._awake(overlay={"door": {}}, age_s=180, running=False) is None


def test_new_entities_have_names_and_icons():
    base = Path(sensor.__file__).parent
    for name in ("strings.json", "translations/en.json", "icons.json"):
        entity = json.loads((base / name).read_text())["entity"]
        assert entity["sensor"]["charge_finish_time"] and entity["binary_sensor"]["awake"]


class TestLiveBoot:
    def _coordinator(self):
        from custom_components.deepal.api import _tlv_condition_overlay

        coordinator, captured = make_coordinator()

        def push(**params):
            coordinator._on_live_condition(_tlv_condition_overlay(params))
            return captured["condition"]["door"]["trunk"]

        return push

    def test_boot_follows_the_live_signal(self):
        push = self._coordinator()
        assert push(energytrunk=1) == 1
        assert push(energytrunk=3) == 1  # sent for a few seconds after closing
        assert push(energytrunk=0) == 0

    def test_the_constant_trunk_signal_is_ignored(self):
        assert self._coordinator()(trunk=3, energytrunk=3) == 0  # REST's value


class TestLiveSeats:
    """1 to 3 is the level and 6 is off, on the S07's own signals (2026-12-24)."""

    def _coordinator(self, monkeypatch, rest_heat=0):
        clock = types.SimpleNamespace(now=1_000.0)
        monkeypatch.setattr(coordinator_module.time, "time", lambda: clock.now)
        coordinator, captured = make_coordinator()
        poll = self._poll(coordinator, clock)
        poll(rest_heat)
        return coordinator, captured, clock, poll

    @staticmethod
    def _poll(coordinator, clock):
        def poll(heat, vent=0):
            seat = {"heatStatus": heat, "ventStatus": vent}
            rest = {"lastUpdatedAt": str(int(clock.now * 1000)), "seat": {"leftFront": seat, "rightFront": dict(seat)}}
            return coordinator._merge_live_into_rest(rest)["seat"]["leftFront"]["heatStatus"]

        return poll

    @staticmethod
    def _push(coordinator, **params):
        from custom_components.deepal.api import _tlv_condition_overlay

        coordinator._on_live_condition(_tlv_condition_overlay(params, "RHD"))

    def test_each_signal_follows_its_own_control(self, monkeypatch):
        coordinator, captured, _clock, _poll = self._coordinator(monkeypatch)
        self._push(
            coordinator,
            driverSeatHeatStatus=3,
            driverSeatAirStatus=6,
            passengerSeatHeatStatus=6,
            passengerSeatAirStatus=1,
        )
        seat = captured["condition"]["seat"]
        assert (seat["driver"]["heatStatus"], seat["driver"]["ventStatus"]) == (3, 0)
        assert (seat["passenger"]["heatStatus"], seat["passenger"]["ventStatus"]) == (0, 1)

    def test_a_poll_repeating_its_old_reading_keeps_the_live_level(self, monkeypatch):
        coordinator, _captured, clock, poll = self._coordinator(monkeypatch)
        self._push(coordinator, driverSeatHeatStatus=2)
        clock.now += 10
        assert poll(0) == 2
        assert poll(-1) == 2  # no reading

    def test_a_poll_with_a_changed_reading_wins(self, monkeypatch):
        coordinator, _captured, clock, poll = self._coordinator(monkeypatch)
        self._push(coordinator, driverSeatHeatStatus=6)
        clock.now += 10
        assert poll(3) == 3
        assert poll(3) == 3  # and the old live level stays away

    def test_a_sleeping_car_keeps_the_last_live_level(self, monkeypatch):
        # Set from Home Assistant, then turned off in the car before it slept.
        coordinator, _captured, clock, poll = self._coordinator(monkeypatch)
        coordinator._live_mqtt_task = types.SimpleNamespace(done=lambda: False)
        assert poll(2) == 2
        self._push(coordinator, driverSeatHeatStatus=6)
        clock.now += 3600
        assert poll(2) == 0

    def test_the_poll_decides_once_the_live_connection_is_gone(self, monkeypatch):
        coordinator, _captured, clock, poll = self._coordinator(monkeypatch)
        coordinator._live_mqtt_task = None
        self._push(coordinator, driverSeatHeatStatus=2)
        clock.now += 3600
        assert poll(0) == 0


class TestPositionLampAtPowerOn:
    def _sensor(self, monkeypatch):
        clock = types.SimpleNamespace(now=100.0)
        monkeypatch.setattr(binary_sensor.time, "monotonic", lambda: clock.now)
        description = next(d for d in binary_sensor.BINARY_SENSORS if d.key == "position_lamp")
        coordinator = types.SimpleNamespace(data={"condition": {}}, vehicle_id="1")
        sensor = binary_sensor.DeepalBinarySensor(coordinator, description)
        sensor.coordinator = coordinator

        def read(lamp, power, at):
            clock.now = 100.0 + at
            coordinator.data["condition"] = {"lamp": {"positionLamp": lamp}, "vehicleStatus": {"powerStatus": power}}
            return sensor.is_on

        return read

    def test_the_start_up_blinks_are_ignored(self, monkeypatch):
        # A real start (AU S07, 2026-12-15 08:26): on and off three times in 7 s.
        read = self._sensor(monkeypatch)
        assert read(0, 0, -30) is False
        blinks = [(0, 0), (1, 1.7), (0, 2.4), (1, 3.5), (0, 4.8), (1, 5.5), (0, 7.2)]
        assert [read(lamp, 2, at) for lamp, at in blinks] == [False] * len(blinks)

    def test_a_lamp_left_on_shows_after_the_start(self, monkeypatch):
        read = self._sensor(monkeypatch)
        read(0, 0, -30)
        assert read(1, 2, 0) is False
        assert read(1, 2, 10.1) is True

    def test_other_changes_show_at_once(self, monkeypatch):
        read = self._sensor(monkeypatch)
        assert read(1, 2, 0) is True  # already on when Home Assistant started
        assert read(0, 2, 1) is False
        assert read(1, 2, 60) is True
        assert read(0, 0, 61) is False


def test_a_scene_setting_every_comfort_control_fits_the_queue():
    # Climate, two seats' heating and ventilation, steering wheel, limit, lock.
    assert coordinator_module.MAX_QUEUED_COMMANDS >= 8
