"""Switch entities for Deepal vehicles."""

from __future__ import annotations

from datetime import time as dt_time
from typing import Any

import voluptuous as vol
from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import DeepalApiError, DeepalCommandAuthError, DeepalCommandNotReady
from .capabilities import capabilities_from, filter_offered
from .const import live_mqtt_enabled, vehicle_uses_tlv
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    # Charge schedule: S07 always; S05 BEV only, with commands enabled, and
    # only once the REST overlay has given it a plan list to read (see
    # coordinator.s05_charge_schedule_supported and _async_overlay_charge_plan).
    if not coordinator.vehicle_uses_mqtt or coordinator.s05_charge_schedule_supported:
        schedule = filter_offered(hass, coordinator, "switch", [(DeepalChargeScheduleSwitch(coordinator), "charge_schedule")])
        entities.extend(schedule)
        if schedule:
            _async_register_set_charge_window()
    # Steering wheel heating: S07 always; S05 (literal MQTT, not the E07's
    # SDA-MQTT) once commands are enabled, via a different (MQTT) command -
    # ported from danperks/ha-deepal, "limited live use" there, not
    # verified here.
    if not coordinator.vehicle_uses_mqtt or (
        coordinator.mqtt_commands_supported and coordinator.client.commands_enabled
    ):
        entities.extend(filter_offered(hass, coordinator, "switch", [(DeepalSteeringWheelHeatSwitch(coordinator), "steering_heat")]))
    # Front defrost: REST only (no known MQTT command), and only when the car's
    # feature list offers it. The S07's list has no defrost entry, its app has
    # no defrost control, and the cloud rejects the command (HW_1_1_01_001).
    if not coordinator.vehicle_uses_mqtt and _offers_defrost(coordinator):
        entities.append(DeepalFrontDefrostSwitch(coordinator))
    vehicle = (coordinator.data or {}).get("vehicle") or {}
    if vehicle_uses_tlv(vehicle) and live_mqtt_enabled(entry.data | entry.options, vehicle):
        entities.append(DeepalLongLiveConnectionSwitch(coordinator))
    async_add_entities(entities)


def _offers_defrost(coordinator: DeepalDataUpdateCoordinator) -> bool:
    """Return whether the car's app feature list includes a defrost control.

    Unlike the other controls, an unknown list means no defrost switch.
    """
    caps = capabilities_from(getattr(coordinator, "feature_codes", None))
    return bool(caps and caps["defrost"])


def _async_register_set_charge_window() -> None:
    """Register ``deepal.set_charge_window`` on the charge schedule switch."""
    try:
        platform = entity_platform.async_get_current_platform()
        platform.async_register_entity_service(
            "set_charge_window",
            {
                vol.Required("start_time"): cv.time,
                vol.Required("end_time"): cv.time,
            },
            "async_set_charge_window",
        )
    except (RuntimeError, AttributeError):
        # Unit tests call async_setup_entry with no entity platform active.
        # Real Home Assistant raises RuntimeError for that; this repo's test
        # stub instead returns a stub object with no matching method, which
        # surfaces as an AttributeError.
        return


#: Shown on the Longer live connection switch, to compare on with off.
_LIVE_SESSION_ATTRIBUTES = (
    "sessions_completed",
    "failures",
    "last_session_seconds",
    "longest_session_seconds",
    "last_push_at",
    "last_error",
    "last_error_at",
)

#: The official S05 app's shortest charge window.
MIN_CHARGE_WINDOW_MINUTES = 30


def check_charge_window(coordinator: DeepalDataUpdateCoordinator, start: str, end: str) -> None:
    """Refuse an S05 window under 30 minutes before anything is sent.

    The official S05 app refuses one ("The interval between the start time
    and the end time should be at least 30 minutes") but the cloud accepts
    it (Sunek0/ha-deepal-alternative v1.9.2-b7). Times are "HHMM".
    """
    if not coordinator.vehicle_uses_mqtt:
        return
    try:
        minutes = (int(end[:2]) * 60 + int(end[2:4]) - int(start[:2]) * 60 - int(start[2:4])) % 1440
    except (TypeError, ValueError):
        return
    if minutes < MIN_CHARGE_WINDOW_MINUTES:
        raise HomeAssistantError(
            f"The charging schedule must end at least {MIN_CHARGE_WINDOW_MINUTES} minutes after it starts "
            f"(start {start[:2]}:{start[2:4]}, end {end[:2]}:{end[2:4]})."
        )


def _charge_plan(condition: dict[str, Any]) -> dict[str, Any]:
    plans = ((condition.get("charge") or {}).get("chargePlanList") or [])
    return plans[0] if plans and isinstance(plans[0], dict) else {}


class DeepalChargeScheduleSwitch(DeepalEntity, SwitchEntity):
    """Enable or disable the charging schedule."""

    _attr_translation_key = "charge_schedule_control"
    _attr_name = "Charging schedule"
    # Config: a schedule toggle is a setting, not a plain Sensors/Controls one.
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "charge_schedule_control")

    @property
    def is_on(self) -> bool | None:
        plan = _charge_plan(self.condition)
        if not plan:
            return None
        return plan.get("startSwitch") == 1 and plan.get("endSwitch") == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_update_schedule(enabled=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_update_schedule(enabled=False)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # Moved here from the now-removed "Charging schedule enabled" binary
        # sensor, which duplicated this switch's own on/off state.
        plan = _charge_plan(self.condition)
        return {
            "plan_id": plan.get("planId"),
            "start_time": plan.get("startTime"),
            "end_time": plan.get("endTime"),
            "start_switch": plan.get("startSwitch"),
            "end_switch": plan.get("endSwitch"),
            "is_valid": plan.get("isValid"),
            "weeks": plan.get("weeks"),
            "time_zone": plan.get("timeZone"),
            "time_format": plan.get("timeFormat"),
            "plan_type": plan.get("planType"),
            "send_time": plan.get("sendTime"),
        }

    async def _async_update_schedule(self, *, enabled: bool) -> None:
        plan = _charge_plan(self.condition)
        if not plan:
            raise HomeAssistantError("Deepal charge schedule plan is not available")
        if enabled:
            check_charge_window(self.coordinator, str(plan.get("startTime") or ""), str(plan.get("endTime") or ""))
        try:
            await self.async_execute_command(
                lambda: self.coordinator.client.control_charge_schedule(
                    vehicle_id=self.coordinator.vehicle_id,
                    plan_id=str(plan["planId"]),
                    start_time=str(plan.get("startTime") or "0000"),
                    end_time=str(plan.get("endTime") or "0000"),
                    enabled=enabled,
                    plan_type=int(plan.get("planType") or 1),
                    time_format=int(plan.get("timeFormat") or 1),
                    time_zone=str(plan.get("timeZone") or "GMT+08:00"),
                )
            )
        except KeyError as err:
            raise HomeAssistantError("Deepal charge schedule plan id is not available") from err
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal charge schedule command failed: {err}") from err
        self._raise_if_not_confirmed(enabled)

    def _raise_if_not_confirmed(self, enabled: bool) -> None:
        """On the S05, report a schedule change only once the car shows it.

        The S05's reply only says the broker took the command; the refresh
        after it shows whether the car applied it (Sunek0/ha-deepal-alternative
        v1.9.2-b8). The S07's REST data can lag, so it isn't checked there.
        """
        if not self.coordinator.vehicle_uses_mqtt:
            return
        if self.is_on is not None and self.is_on is not enabled:
            action = "switched on" if enabled else "switched off"
            raise HomeAssistantError(
                f"The car took the command, but its charging schedule isn't {action} yet. "
                "Check again in a minute; if it hasn't changed, set it in the Deepal app."
            )

    async def async_set_charge_window(self, start_time: dt_time, end_time: dt_time) -> None:
        """Set the schedule start and end in one command, keeping each switch's state."""
        plan = _charge_plan(self.condition)
        if not plan:
            raise HomeAssistantError("Deepal charge schedule plan is not available")
        check_charge_window(self.coordinator, f"{start_time.hour:02d}{start_time.minute:02d}", f"{end_time.hour:02d}{end_time.minute:02d}")
        try:
            await self.async_execute_command(
                lambda: self.coordinator.client.control_charge_schedule(
                    vehicle_id=self.coordinator.vehicle_id,
                    plan_id=str(plan["planId"]),
                    start_time=f"{start_time.hour:02d}{start_time.minute:02d}",
                    end_time=f"{end_time.hour:02d}{end_time.minute:02d}",
                    start_enabled=plan.get("startSwitch") == 1,
                    end_enabled=plan.get("endSwitch") == 1,
                    plan_type=int(plan.get("planType") or 1),
                    time_format=int(plan.get("timeFormat") or 1),
                    time_zone=str(plan.get("timeZone") or "GMT+08:00"),
                )
            )
        except KeyError as err:
            raise HomeAssistantError("Deepal charge schedule plan id is not available") from err
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal charge schedule command failed: {err}") from err


class DeepalLongLiveConnectionSwitch(DeepalEntity, SwitchEntity):
    """S07 trial: keep each live MQTT connection for 30 minutes instead of 4."""

    _attr_translation_key = "long_live_connection"
    _attr_name = "Longer live connection"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "long_live_connection")

    @property
    def available(self) -> bool:
        # A Home Assistant setting: it can be changed while the car can't be read.
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.long_live_session

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        status = self.coordinator.live_mqtt_status
        return {key: status[key] for key in _LIVE_SESSION_ATTRIBUTES}

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.set_long_live_session(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.set_long_live_session(False)
        self.async_write_ha_state()


class DeepalSteeringWheelHeatSwitch(DeepalEntity, SwitchEntity):
    """Turn the steering wheel heating on or off (request shape from danperks/ha-deepal)."""

    _attr_translation_key = "steering_wheel_heating_control"
    _attr_name = "Steering wheel heating"
    _attr_icon = "mdi:steering"

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "steering_wheel_heating_control")

    @property
    def is_on(self) -> bool | None:
        value = (self.condition.get("vehicleStatus") or {}).get("steeringWheelHeater")
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_control(open_value=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_control(open_value=False)

    async def _async_control(self, *, open_value: bool) -> None:
        client = self.coordinator.client
        control = (
            client.mqtt_control_steering_wheel_heat
            if self.coordinator.vehicle_uses_mqtt
            else client.control_steering_wheel_heat
        )
        try:
            await self.async_execute_command(
                lambda: control(
                    vehicle_id=self.coordinator.vehicle_id,
                    open_value=open_value,
                ),
                is_done=lambda: self.is_on is open_value,
            )
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal steering wheel heating command failed: {err}") from err


class DeepalFrontDefrostSwitch(DeepalEntity, SwitchEntity):
    """Turn the front windshield defrost on or off (experimental, REST/S07 only).

    Request shape ported from Sunek0/ha-deepal-alternative (MIT) - unconfirmed
    end-to-end on a real car, same as that fork's own note, but built on the
    same signed-command pattern already proven for doors/windows/trunk.
    """

    _attr_translation_key = "front_defrost_control"
    _attr_name = "Front defrost"
    _attr_icon = "mdi:car-defrost-front"

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "front_defrost_control")

    @property
    def is_on(self) -> bool | None:
        value = (self.condition.get("hvac") or {}).get("defrostStatus")
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_control(enabled=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_control(enabled=False)

    async def _async_control(self, *, enabled: bool) -> None:
        try:
            await self.async_execute_command(
                lambda: self.coordinator.client.control_defrost(
                    vehicle_id=self.coordinator.vehicle_id,
                    enabled=enabled,
                ),
                is_done=lambda: self.is_on is enabled,
            )
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal front defrost command failed: {err}") from err
