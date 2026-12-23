"""Reading the charging plan, and changing it on the S05 plug-in hybrid.

The hybrid's plan rules were worked out by Sunek0/ha-deepal-alternative (MIT)
on a real car and are not checked here on one:

- The car and the app follow the first entry of ``chargePlanList``.
- ``isValid`` says whether a plan is on. A plan with no end time charges until
  the battery is full.
- The car refuses ``modify-plan``. A plan is changed by adding a new one, which
  is on straight away, and deleting the old one.
- Plan "1" belongs to the app and the car. While it is on, nothing sent from
  outside can switch it off or replace it.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from homeassistant.exceptions import HomeAssistantError

from .api import DeepalApiError, DeepalCommandAuthError, DeepalCommandNotReady

if TYPE_CHECKING:
    from .coordinator import DeepalDataUpdateCoordinator
    from .entity import DeepalEntity

_LOGGER = logging.getLogger(__name__)

#: The official S05 app's shortest charge window.
MIN_CHARGE_WINDOW_MINUTES = 30
#: The window used when the car has no plan to start from.
DEFAULT_WINDOW = ("0000", "0800")
#: The plan the app and the car write to.
APP_PLAN_ID = "1"
#: The car applies a change a few seconds after it accepts the command.
SETTLE_SECONDS = 4
ADD_CHECKS = 6
DELETE_ATTEMPTS = 3

#: Start and end as "HHMM"; an end of None charges until full.
Window = tuple[str, str | None]


def check_charge_window(coordinator: DeepalDataUpdateCoordinator, start: str, end: str | None) -> None:
    """Refuse an S05 window under 30 minutes before anything is sent.

    The official S05 app refuses one ("The interval between the start time
    and the end time should be at least 30 minutes") but the cloud accepts
    it (Sunek0/ha-deepal-alternative v1.9.2-b7). Times are "HHMM".
    """
    if not coordinator.vehicle_uses_mqtt or end is None:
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


def _plan_list(condition: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Return the car's charging plans, or None when they haven't been read."""
    plans = (condition.get("charge") or {}).get("chargePlanList")
    if not isinstance(plans, list):
        return None
    return [plan for plan in plans if isinstance(plan, dict)]


def charge_plan(condition: dict[str, Any]) -> dict[str, Any]:
    """Return the plan the car follows: the first one listed."""
    return next(iter(_plan_list(condition) or []), {})


def plan_is_valid(plan: dict[str, Any]) -> bool | None:
    """Return the plan's own on/off flag, or None when the car sends none."""
    value = plan.get("isValid")
    return None if value is None else str(value) == "1"


def schedule_enabled(coordinator: DeepalDataUpdateCoordinator, condition: dict[str, Any]) -> bool | None:
    """Return whether the charging schedule is on.

    On the S05 ``isValid`` decides; the start and end switches are only used
    when it is missing. They can't tell for a plan that charges until full,
    which has no end switch. The S07 has only ever been seen reporting
    ``isValid: 0``, so there a 1 means on and a 0 proves nothing.
    """
    plans = _plan_list(condition)
    if not plans:
        return False if plans is not None and uses_phev_plans(coordinator) else None
    valid = plan_is_valid(plans[0])
    if valid or (valid is False and coordinator.vehicle_uses_mqtt):
        return valid
    return plans[0].get("startSwitch") == 1 and plans[0].get("endSwitch") == 1


def end_switch_with_end_time(coordinator: DeepalDataUpdateCoordinator, plan: dict[str, Any]) -> bool:
    """Return the end switch to send along with a new end time.

    It keeps its state, except on an S05 plan that charges until full: that has
    its end switched off, so the new end would do nothing. It then follows the start.
    """
    if coordinator.vehicle_uses_mqtt and plan.get("endTime") is None:
        return plan.get("startSwitch") == 1
    return plan.get("endSwitch") == 1


async def async_wait_for_schedule(coordinator: DeepalDataUpdateCoordinator, enabled: bool) -> None:
    """Read the electric S05's plan until it shows the schedule on or off, for up to 24 seconds.

    The car applies a change a few seconds after it accepts the command.
    """
    for _ in range(ADD_CHECKS):
        if schedule_enabled(coordinator, (coordinator.data or {}).get("condition") or {}) is enabled:
            return
        await asyncio.sleep(SETTLE_SECONDS)
        try:
            coordinator.async_set_charge_plans(await _async_read_plans(coordinator))
        except DeepalApiError as err:
            _LOGGER.debug("Deepal: couldn't read the charging plan after changing it: %s", err)


# --- S05 plug-in hybrid ------------------------------------------------------


def uses_phev_plans(coordinator: DeepalDataUpdateCoordinator) -> bool:
    """Return whether this car's plan is replaced rather than edited."""
    return getattr(coordinator, "s05_phev", False) is True


def phev_window(coordinator: DeepalDataUpdateCoordinator, condition: dict[str, Any]) -> Window:
    """Return the schedule's start and end.

    Times chosen while the schedule is off are kept in Home Assistant, as the
    car has nowhere to store them, until its own plan changes.
    """
    plan = charge_plan(condition)
    planned = coordinator.planned_charge_window
    if planned is not None and planned[1] == plan:
        return planned[0]
    if plan.get("startTime") is None:
        return DEFAULT_WINDOW
    end = plan.get("endTime")
    return str(plan["startTime"]).zfill(4), None if end is None else str(end).zfill(4)


def phev_set_by(condition: dict[str, Any]) -> str:
    """Return who set the plan that is on: the app or car, Home Assistant, or none."""
    plans = _plan_list(condition) or []
    if _app_plan_on(plans):
        return "app_or_car"
    return "home_assistant" if _added_plans(plans, only_on=True) else "none"


def _app_plan_on(plans: list[dict[str, Any]]) -> bool:
    """Return whether plan "1" is on. The app edits the first one with that id."""
    plan = next((plan for plan in plans if str(plan.get("planId")) == APP_PLAN_ID), {})
    return plan_is_valid(plan) is True


def _added_plans(plans: list[dict[str, Any]], *, only_on: bool = False) -> list[str]:
    """Return the ids of the plans that were added rather than set in the app."""
    ids = [
        str(plan["planId"])
        for plan in plans
        if plan.get("planId") is not None and (not only_on or plan_is_valid(plan))
    ]
    return [plan_id for plan_id in dict.fromkeys(ids) if plan_id != APP_PLAN_ID]


async def async_change_phev_schedule(
    entity: DeepalEntity,
    *,
    enabled: bool | None = None,
    change: Callable[[Window], Window] = lambda window: window,
) -> None:
    """Change the hybrid's schedule; ``enabled=None`` leaves it on or off as it is."""
    coordinator = entity.coordinator
    try:
        # Two edits in a row, say start then end, must each see the last one.
        async with coordinator.charge_plan_lock:
            await _async_change(coordinator, enabled, change)
    except DeepalCommandAuthError as err:
        entity.raise_command_reauth_required(err)
    except (DeepalApiError, DeepalCommandNotReady) as err:
        raise HomeAssistantError(f"Deepal charge schedule command failed: {err}") from err


async def _async_change(
    coordinator: DeepalDataUpdateCoordinator, enabled: bool | None, change: Callable[[Window], Window]
) -> None:
    client, vehicle_id = coordinator.client, coordinator.vehicle_id
    plans = await _async_read_plans(coordinator)
    condition = {"charge": {"chargePlanList": plans}}
    if _app_plan_on(plans):
        raise HomeAssistantError(
            "This charging schedule was set in the Deepal app or on the car, and the car doesn't let "
            "Home Assistant change it. Switch it off there first."
        )
    first = charge_plan(condition)
    if enabled is None:
        enabled = plan_is_valid(first) is True
    current = phev_window(coordinator, condition)
    window = change(current)
    active = _added_plans(plans, only_on=True)

    if not enabled:
        if active:
            await coordinator.async_wake_for_command()
            plans, left = await _async_delete_plans(coordinator, active)
            if left:
                raise HomeAssistantError(
                    "The car took the command, but its charging schedule is still on. "
                    "Check again in a minute; if it hasn't changed, switch it off in the Deepal app."
                )
        coordinator.planned_charge_window = (window, plans[0] if plans else {})
        coordinator.async_set_charge_plans(plans)
        return

    start, end = window
    check_charge_window(coordinator, start, end)
    if window == current and active == [str(first.get("planId"))]:
        return  # already on with these times
    time_zone = str(first.get("timeZone") or _gmt_offset(coordinator))
    await coordinator.async_wake_for_command()
    await coordinator.async_execute_command(
        lambda: client.control_charge_plan_add(
            vehicle_id=vehicle_id, start_time=start, end_time=end, time_zone=time_zone
        )
    )
    # The old plan goes only once the car lists the new one, so a lost command
    # can't leave it with no schedule at all.
    known = set(_added_plans(plans))
    for _ in range(ADD_CHECKS):
        await asyncio.sleep(SETTLE_SECONDS)
        try:
            plans = await _async_read_plans(coordinator)
        except DeepalApiError as err:
            _LOGGER.debug("Deepal: couldn't read the charging plan after adding one: %s", err)
            continue
        if set(_added_plans(plans, only_on=True)) - known:
            break
    else:
        raise HomeAssistantError(
            "The car took the command, but doesn't list the new charging schedule yet, so any earlier one "
            "was kept. Check again in a minute; if it hasn't changed, set it in the Deepal app."
        )
    coordinator.planned_charge_window = None
    coordinator.async_set_charge_plans(plans)
    if active:
        plans, left = await _async_delete_plans(coordinator, active)
        if left:
            raise HomeAssistantError(
                "The new charging schedule is set, but the car still lists the earlier one as on too. "
                "Check the schedule in the Deepal app."
            )


async def _async_delete_plans(
    coordinator: DeepalDataUpdateCoordinator, plan_ids: list[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Delete plans, repeating what the car ignores; return its list and the ids still on.

    A delete sent soon after another change can be accepted and then ignored.
    """
    client, vehicle_id = coordinator.client, coordinator.vehicle_id
    plans: list[dict[str, Any]] = []
    for _ in range(DELETE_ATTEMPTS):
        for plan_id in plan_ids:
            await coordinator.async_execute_command(
                lambda plan_id=plan_id: client.control_charge_plan_delete(vehicle_id=vehicle_id, plan_id=plan_id)
            )
        await asyncio.sleep(SETTLE_SECONDS)
        plans = await _async_read_plans(coordinator)
        coordinator.async_set_charge_plans(plans)
        still_on = _added_plans(plans, only_on=True)
        plan_ids = [plan_id for plan_id in plan_ids if plan_id in still_on]
        if not plan_ids:
            break
    return plans, plan_ids


async def _async_read_plans(coordinator: DeepalDataUpdateCoordinator) -> list[dict[str, Any]]:
    """Read the plans from REST, the only place the S05 lists them."""
    plans = _plan_list(await coordinator.client.condition(coordinator.vehicle_id))
    if plans is None:
        raise DeepalApiError("The car's charging plans couldn't be read")
    return plans


def _gmt_offset(coordinator: DeepalDataUpdateCoordinator) -> str:
    """Return Home Assistant's time zone the way the cloud writes it, "GMT+01:00"."""
    offset = datetime.now(ZoneInfo(coordinator.hass.config.time_zone)).strftime("%z")
    return f"GMT{offset[:3]}:{offset[3:5]}"
