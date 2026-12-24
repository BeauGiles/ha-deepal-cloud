"""Bugs found reading the integration line by line on 2026-12-25."""

from __future__ import annotations

import asyncio
import enum
import types

import pytest

from custom_components.deepal import api as api_module
from custom_components.deepal import climate, config_flow, image, repairs
from custom_components.deepal import coordinator as coordinator_module
from custom_components.deepal.api import DeepalApiError, DeepalAuthError, DeepalRateLimitError, _tlv_condition_overlay
from custom_components.deepal.const import CONF_CONTROL_PIN, CONF_RC_TOKEN, CONF_VEHICLE_ID
from tests.test_cloud_calls import make_coordinator as cloud_coordinator
from tests.test_s05_mqtt_climate_seat_steering import _FakeCoordinator
from tests.test_s07_live_mqtt import (
    CONNACK_OK,
    SUBACK,
    TLV_CONFIG,
    FakeReader,
    FakeWriter,
    make_coordinator,
    make_stream_client,
    patch_connection,
)
from tests.test_vehicle_image import _FakeGet, _FakeResponse, _make_entity

# --- Signing in again -------------------------------------------------------


def _renewing(second: Exception):
    """A coordinator whose session expired, was renewed, and whose next read fails."""
    coordinator = cloud_coordinator(object())
    coordinator._resume_normal_polling = lambda refresh=True: None
    coordinator.failures = []
    coordinator._record_refresh_failure = coordinator.failures.append
    errors = [DeepalAuthError("expired"), second]

    async def fetch():
        raise errors.pop(0)

    async def renew():
        return None

    coordinator._async_fetch = fetch
    coordinator._async_refresh_and_persist_tokens = renew
    return coordinator


@pytest.mark.parametrize("message", ["Deepal vehicle list did not include this car; retrying", "Deepal API error for /x: busy"])
def test_a_server_error_after_renewing_does_not_ask_to_sign_in(message):
    coordinator = _renewing(DeepalApiError(message))
    with pytest.raises(coordinator_module.UpdateFailed, match=message[:20]):
        asyncio.run(coordinator._async_update_data())
    assert len(coordinator.failures) == 1


def test_a_rate_limit_after_renewing_still_backs_off():
    coordinator = _renewing(DeepalRateLimitError("429", retry_after=300))
    with pytest.raises(coordinator_module.UpdateFailed):
        asyncio.run(coordinator._async_update_data())
    assert coordinator._rate_limited_until > 0


def test_a_renewed_session_that_is_refused_asks_to_sign_in():
    with pytest.raises(coordinator_module.ConfigEntryAuthFailed):
        asyncio.run(_renewing(DeepalAuthError("still expired"))._async_update_data())


# --- The live connection ----------------------------------------------------


def test_a_push_clears_an_earlier_failure():
    coordinator, _ = make_coordinator()
    coordinator.live_mqtt_status["consecutive_failures"] = 3
    coordinator._on_live_condition({"door": {"driverLock": 0}})
    assert coordinator.live_mqtt_status["consecutive_failures"] == 0


@pytest.mark.parametrize(("steady_after", "calls"), [(0.03, 1), (60, 0)])
def test_a_quiet_connection_counts_as_working_once_it_has_held(monkeypatch, steady_after, calls):
    monkeypatch.setattr(api_module, "MQTT_LIVE_STEADY_SECONDS", steady_after)
    monkeypatch.setattr(api_module, "MQTT_LIVE_YIELD_CHECK_SECONDS", 0.01)
    patch_connection(monkeypatch, FakeReader([CONNACK_OK, SUBACK]), FakeWriter())
    seen = []
    asyncio.run(
        make_stream_client()._mqtt_read_condition_stream(
            TLV_CONFIG, "token", lambda c: None, 0.1, tlv=True, on_steady=lambda: seen.append(1)
        )
    )
    assert len(seen) == calls


@pytest.mark.parametrize(("quiet", "speed"), [(1200, None), (30, 60.0)])
def test_the_speed_from_before_a_long_silence_does_not_return(monkeypatch, quiet, speed):
    """Two pushes in one connection: driving, then only a door lock."""
    clock = {"now": 1000.0}
    monkeypatch.setattr(api_module, "time", types.SimpleNamespace(monotonic=lambda: clock["now"], time=lambda: 1.0))
    pushes = iter([{"vehicleSpeed": 60, "totalVoltage": 370}, {"driverDoorLock": 0}])
    client = make_stream_client()
    client._mqtt_condition_params_from_payload = lambda payload, key: dict(next(pushes))
    overlays = []

    async def receive(writer, first, body):
        return "t", {}

    class Packets:
        def __init__(self, reader):
            self.reads = 0

        async def read(self, timeout):
            self.reads += 1
            if self.reads == 2:
                clock["now"] += quiet
            if self.reads == 3:
                clock["now"] += 99999
                raise TimeoutError
            return 0x30, b""

        def close(self):
            pass

    monkeypatch.setattr(api_module, "_mqtt_receive", receive)
    monkeypatch.setattr(api_module, "_MqttPacketReader", Packets)
    monkeypatch.setattr(api_module, "MQTT_LIVE_SILENCE_LIMIT", 1e9)
    patch_connection(monkeypatch, FakeReader([CONNACK_OK, SUBACK]), FakeWriter())
    asyncio.run(client._mqtt_read_condition_stream(TLV_CONFIG, "token", overlays.append, 5000, tlv=True))
    assert len(overlays) == 2
    assert overlays[1].get("vehicleStatus", {}).get("speed") == speed
    assert overlays[1]["door"]["driverLock"] == 0


def test_a_push_does_not_restamp_values_that_should_have_expired(monkeypatch):
    coordinator, captured = make_coordinator()
    now = [1796815900.0]
    monkeypatch.setattr(coordinator_module.time, "time", lambda: now[0])
    coordinator._on_live_condition(_tlv_condition_overlay({"vehicleSpeed": 60}))
    now[0] += 1200  # no poll in between to expire it
    coordinator._on_live_condition(_tlv_condition_overlay({"driverDoorLock": 0}))
    assert captured["condition"]["vehicleStatus"].get("speed") is None


# --- Climate ----------------------------------------------------------------


@pytest.fixture
def modes(monkeypatch):
    class HVACMode(enum.StrEnum):
        OFF = "off"
        HEAT_COOL = "heat_cool"

    async def added(self):
        return None

    monkeypatch.setattr(climate, "HVACMode", HVACMode)
    monkeypatch.setattr(climate.DeepalEntity, "async_added_to_hass", added, raising=False)
    monkeypatch.setattr(climate, "RestoredExtraData", lambda data: types.SimpleNamespace(as_dict=lambda: data))


def _climate(hvac):
    coordinator = _FakeCoordinator(condition={"hvac": hvac})
    entity = climate.DeepalClimate(coordinator)
    entity.coordinator = coordinator
    entity.async_write_ha_state = lambda: None
    entity.sent = []

    async def execute(*args, **kwargs):
        entity.sent.append(1)

    entity.async_execute_command = execute
    return entity


def _restart(entity, hvac):
    """The entity after a restart, given what the old one saved."""
    saved = entity.extra_restore_state_data
    fresh = _climate(hvac)

    async def last():
        return saved

    fresh.async_get_last_extra_data = last
    asyncio.run(fresh.async_added_to_hass())
    return fresh


def test_changing_the_temperature_in_an_unknown_state_does_not_start_the_ac(modes):
    entity = _climate({"remoteTemp": 210})
    asyncio.run(entity.async_set_temperature(temperature=23))
    assert entity.sent == []
    assert entity._target_temperature_c() == 23


def test_a_restart_does_not_freeze_the_cars_own_target(modes):
    off = {"acStatus": 0, "remoteTemp": 210}
    fresh = _restart(_climate(off), off)
    fresh.coordinator.data = {"condition": {"hvac": {"acStatus": 0, "remoteTemp": 250}}}
    assert fresh._target_temperature_c() == 25


@pytest.mark.parametrize(("ac_status", "target"), [(0, 23), (1, 21)])
def test_a_chosen_target_survives_a_restart_unless_the_climate_runs(modes, ac_status, target):
    off = {"acStatus": 0, "remoteTemp": 210}
    entity = _climate(off)
    asyncio.run(entity.async_set_temperature(temperature=23))
    assert _restart(entity, {**off, "acStatus": ac_status})._target_temperature_c() == target


# --- Car picture ------------------------------------------------------------


def test_a_picture_address_that_changes_during_the_download_is_fetched_too():
    png = b"\x89PNG\r\n\x1a\n"
    entity = _make_entity(source_url="http://car/old.png")
    asked = []

    class Session:
        def get(self, url, timeout=None):
            asked.append(url)
            entity.coordinator.data["vehicle"]["imgUrl"] = "http://car/new.png"
            return _FakeGet(_FakeResponse(png + url.encode()))

    entity._session = Session()
    assert asyncio.run(image.DeepalVehicleImage._async_fetch_api_image(entity)) == png + b"http://car/new.png"
    assert asked == ["http://car/old.png", "http://car/new.png"]
    assert entity._image_bytes_url == "http://car/new.png"


# --- Setup ------------------------------------------------------------------

S07 = {"carId": 1, "protocolType": "TLV", "carName": "Olive", "modelName": "S07", "vin": "LTESTVIN000123456"}
S07_B = {"carId": 2, "protocolType": "TLV", "modelName": "S07", "vin": "LTESTVIN000654321"}
E07 = {"carId": 3, "protocolType": "SDA-MQTT", "modelName": "E07"}


def _flow(configured=()):
    flow = object.__new__(config_flow.DeepalConfigFlow)
    flow._reauth_entry = None
    flow._async_current_ids = lambda: set(configured)
    flow.async_show_form = lambda **kwargs: kwargs["step_id"]
    flow.async_abort = lambda *, reason: reason

    async def create(login, vehicle, info, *, enable_commands, control_pin):
        return vehicle["carId"], enable_commands

    flow._async_create_login_entry = create
    return flow


def _log_in(flow, vehicles):
    return asyncio.run(flow._async_logged_in({}, vehicles, {}, code_step="email_code"))


def test_one_new_car_goes_straight_on():
    assert _log_in(_flow(), [S07]) == "commands"
    assert _log_in(_flow(), [E07]) == (3, False)


def test_a_second_car_can_be_added():
    flow = _flow(configured={"1"})
    assert _log_in(flow, [S07, S07_B]) == "commands"
    assert flow._login_result["vehicle"] is S07_B


def test_several_new_cars_are_offered():
    flow = _flow()
    assert _log_in(flow, [S07, S07_B, E07]) == "vehicle"
    assert asyncio.run(flow.async_step_vehicle({CONF_VEHICLE_ID: "2"})) == "commands"
    assert asyncio.run(flow.async_step_commands({})) == (2, False)


def test_no_car_left_to_add():
    assert _log_in(_flow(configured={"1"}), [S07]) == "already_configured"


def test_cars_of_one_model_can_be_told_apart():
    assert config_flow._vehicle_label(S07) == "Olive S07 (VIN …123456)"
    assert config_flow._vehicle_label(S07_B) == "S07 (VIN …654321)"
    assert config_flow._vehicle_label({"carId": 9}) == "Deepal"


@pytest.mark.parametrize(("reconfiguring", "reason"), [(False, "reauth_successful"), (True, "reconfigure_successful")])
def test_signing_in_again_replaces_the_data_and_reloads_once(reconfiguring, reason):
    flow = _flow()
    flow._reconfiguring = reconfiguring
    entry = types.SimpleNamespace(
        entry_id="e", data={CONF_VEHICLE_ID: "1", CONF_RC_TOKEN: "old", CONF_CONTROL_PIN: "1234"}
    )
    flow._reauth_entry = entry
    saved, reloaded = {}, []
    flow.hass = types.SimpleNamespace(
        config_entries=types.SimpleNamespace(
            async_update_entry=lambda e, data: saved.update(data), async_schedule_reload=reloaded.append
        )
    )
    info = {"device_id": "d", "private_key_pem": "k"}
    assert asyncio.run(flow._async_finish_reauth({"token": "new"}, [S07], info)) == reason
    assert saved["access_token"] == "new"
    assert saved[CONF_CONTROL_PIN] == "1234"
    assert CONF_RC_TOKEN not in saved
    assert reloaded == ["e"]


# --- Location QR code -------------------------------------------------------


@pytest.mark.parametrize("where", ["renewing", "retrying"])
def test_a_network_error_authorising_a_qr_code_is_not_a_login_failure(where):
    coordinator = cloud_coordinator(object())
    offline = DeepalApiError("Deepal request failed: offline")
    errors = [DeepalAuthError("expired"), offline]

    async def authorize(code):
        raise errors.pop(0)

    async def renew():
        if where == "renewing":
            raise offline

    coordinator.client = types.SimpleNamespace(authorize_qr_code=authorize)
    coordinator._async_refresh_and_persist_tokens = renew
    with pytest.raises(DeepalApiError, match="offline"):
        asyncio.run(coordinator.async_authorize_qr_code("x"))


@pytest.mark.parametrize(
    ("error", "shown"),
    [(DeepalApiError("Deepal request failed: offline"), "qr_unreachable"), (DeepalApiError("bad code"), "qr_auth_failed")],
)
def test_the_repair_says_which_kind_of_failure_it_was(error, shown):
    async def authorize(url):
        raise error

    flow = object.__new__(repairs.DeepalLocationPermissionRepairFlow)
    flow.issue_id = "e_location_permission"
    entry = types.SimpleNamespace(runtime_data=types.SimpleNamespace(async_authorize_qr_code=authorize))
    flow.hass = types.SimpleNamespace(config_entries=types.SimpleNamespace(async_get_entry=lambda _id: entry))
    flow.async_show_form = lambda **kwargs: kwargs["errors"]
    assert asyncio.run(flow.async_step_authorize({"qr_auth_url": "x"})) == {"base": shown}
