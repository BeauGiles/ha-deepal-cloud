"""Data coordinator for Deepal vehicles."""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    POWER_READY,
    VOTA_READS,
    DeepalApiError,
    DeepalAuthError,
    DeepalClient,
    DeepalRateLimitError,
    DeepalSessionInvalidated,
    _as_float,
    _as_int,
    add_seat_roles,
    is_transient_error,
    merge_condition,
    place_front_doors_and_windows,
    s05_warning_registers,
    settle_charge_status,
)
from .const import (
    CAR_EVENT_REPEAT_WINDOW,
    CHARGE_PLAN_REFRESH_INTERVAL,
    CHARGE_PLAN_SETTLE_TIME,
    COMMAND_INQUIRY_WAIT,
    COMMAND_SUCCESS_GRACE,
    CONF_ACCESS_TOKEN,
    CONF_ACTIVE_REFRESH_INTERVAL,
    CONF_CA_TOKEN_KIND,
    CONF_CAC_TOKEN,
    CONF_LONG_LIVE_SESSION,
    CONF_PARKED_REFRESH_MINUTES,
    CONF_REFRESH_TOKEN,
    DEFAULT_ACTIVE_REFRESH_INTERVAL,
    DEFAULT_PARKED_REFRESH_MINUTES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EVENT_CAR,
    LIVE_PUSH_FRESH_SECONDS,
    LIVE_VALUES_STALE_SECONDS,
    MAX_QUEUED_COMMANDS,
    MQTT_BACKOFF_BASE,
    MQTT_BACKOFF_MAX,
    MQTT_LIVE_ERROR_BACKOFF_BASE,
    MQTT_LIVE_ERROR_BACKOFF_MAX,
    MQTT_LIVE_RECONNECT_DELAY,
    MQTT_LIVE_SESSION_DURATION,
    MQTT_LONG_LIVE_SESSION_DURATION,
    OTA_PARTIAL_RETRY,
    OTA_REFRESH_INTERVAL,
    PARKED_SCAN_INTERVAL,
    RATE_LIMIT_MAX_BACKOFF,
    RATE_LIMIT_MIN_BACKOFF,
    SESSION_REFRESH_MIN_INTERVAL,
    VEHICLE_LIST_REFRESH_INTERVAL,
    WAKE_COOLDOWN,
    WAKE_POLL_INTERVAL,
    WAKE_REPORT_TIMEOUT,
    WAKE_STALE_AFTER,
    WARNING_REGISTER_INTERVAL,
    location_enabled,
    vehicle_needs_location_qr,
    vehicle_reports_location,
    vehicle_supports_mqtt_commands,
    vehicle_uses_mqtt,
    vehicle_uses_sda,
    vehicle_uses_tlv,
)
from .last_values import fill, readings

_LOGGER = logging.getLogger(__name__)

#: Live-only values, forgotten LIVE_VALUES_STALE_SECONDS after the last push (see
#: _expire_volatile_live_values). The S07 sends a snapshot every 30 s while
#: awake, so five minutes of silence means the session or the car has stopped.
_VOLATILE_SIGNALS = frozenset({"vehicleSpeed", "totalVoltage", "totalCurrent", "frontReqWindLevel", "airConditioningHairRatings"})

#: Raw MQTT signals that describe where the car is, dropped with locationGeo
#: while Vehicle location is off.
_LOCATION_SIGNALS = frozenset({"lat", "lng", "alti", "heading", "satNum", "gpsTime"})

# Result code the car returns when it refuses a remote command because it is
# powered on (seen with the air conditioner and the windows; also reported by
# Sunek0/ha-deepal-alternative).
POWER_NOT_OFF_RESULT_CODE = 1032
POWER_NOT_OFF_HINT = (
    " The car is powered on, so it refused this remote command. Switch the car off "
    "(or wait for it to power down) and try again."
)


#: How long after a door shuts its window is still settling. Usually under a second,
#: but a rear one took 10 s (AU S07, 2026-12-14).
WINDOW_SETTLE_SECONDS = 15
#: How long the S07 must report no cable before it counts as unplugged. It says so
#: for up to 0.6 s when the charger starts again (AU S07, 2026-12-25).
UNPLUG_SETTLE_SECONDS = 5
#: How long the S07 must report charging before Charging turns on. At its charge
#: limit it says so for 0.1 to 20 s at a time (AU S07, 2026-12-25).
CHARGING_SETTLE_SECONDS = 30
#: Seconds to wait before writing changed readings to disk (see last_values.py).
LAST_VALUES_SAVE_DELAY = 30
#: The seats the S07 reports live, by their REST position.
_LIVE_SEATS = ("leftFront", "rightFront")


def _parked_and_unplugged(condition: dict[str, Any]) -> bool:
    """Whether the car is known to be parked, off and unplugged. Anything unknown is no."""
    status = condition.get("vehicleStatus")
    charge = condition.get("charge")
    if not isinstance(status, dict) or not isinstance(charge, dict):
        return False
    guns = (charge.get("chargeConStatus"), charge.get("dcChargeGunConnectStatus"))
    parked = status.get("status") == 2 and status.get("powerStatus") == 0
    return parked and None not in guns and 3 not in guns and charge.get("chargeStatus") != 6


def command_failure_message(result_code: Any, error_message: Any) -> str:
    """Build the error shown when the car reports a failed command."""
    message = f"Deepal command failed with result code {result_code}: {error_message}"
    if result_code == POWER_NOT_OFF_RESULT_CODE:
        message += POWER_NOT_OFF_HINT
    return message


# Kept out of deepal_car_event data: identifiers and location.
_EVENT_PRIVATE_KEYS = frozenset(
    {"vin", "uid", "cid", "ruid", "did", "userid", "carid", "deviceid", "lat", "lon", "lng", "latitude", "longitude"}
)
# Change in every repeat of an event, so left out when spotting a burst.
_EVENT_TIMESTAMP_KEYS = frozenset({"latestDate", "lastUpdatedTime", "dt", "ts"})


def last_values_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Where the car's last readings are kept across restarts (see last_values.py)."""
    return Store(hass, 1, f"{DOMAIN}_{entry_id}_last_values")


def unplug_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Where the S07's unplugged state is kept across restarts."""
    return Store(hass, 1, f"{DOMAIN}_{entry_id}_unplugged")


class DeepalDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch vehicle list and condition data."""

    #: The last real tyre pressures, shown while the car sends all zeros.
    _last_tyre_pressures: dict[str, float] | None = None

    #: The last real seat heat/vent gears, shown while the car sends -1 (no reading).
    _last_seat_gears: dict[str, dict[str, int]] | None = None

    #: Saved readings the car hasn't reported since the restart, and all that are saved.
    _restored_values: dict[str, Any] | None = None
    _saved_values: dict[str, Any] | None = None
    _last_values_store: Store[dict[str, Any]] | None = None

    #: The task that keeps the live MQTT session open, once started.
    _live_mqtt_task: asyncio.Task[None] | None = None

    #: S07: REST's front seat readings at the last poll, to spot when they change.
    _rest_seats: tuple[Any, ...] | None = None

    #: S07: what REST's charge data said while the live gun states showed nothing
    #: plugged in. Saved, so a restart doesn't bring a stale "Charging" back.
    _saved_unplug: tuple[Any, ...] | None = None
    _unplug_store: Store[dict[str, Any]] | None = None

    #: S07: cancels the wait before a live unplug counts, while one is running.
    _cancel_unplug: CALLBACK_TYPE | None = None
    #: S07: cancels the wait before live charging counts, while one is running.
    _cancel_charging: CALLBACK_TYPE | None = None

    #: S07: the user's poll interval while polling is slowed for a sleeping car, else None.
    _normal_interval: timedelta | None = None

    #: S05: when the charging plan was last read over REST, and the plan list.
    _charge_plan_cache: tuple[float, list[Any]] | None = None
    _charge_plan_settles_at: float = 0
    #: S05: the warning registers only REST has, and when they were last read.
    _warning_registers: dict[str, Any] | None = None
    _warning_registers_read_at: float = -math.inf
    #: S05 hybrid: a window chosen while the schedule is off, and the plan it was chosen over.
    planned_charge_window: tuple[tuple[str, str | None], dict[str, Any]] | None = None

    #: True during the first poll, which Home Assistant's startup waits for.
    starting: bool = False

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: DeepalClient, vehicle_id: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        )
        # The car's app feature list (confList), read once at setup; None when
        # unknown. capabilities.py turns it into which controls to create.
        self.feature_codes: list[Any] | None = None
        self.feature_codes_read_at: float | None = None
        self.entry = entry
        self.client = client
        self.vehicle_id = vehicle_id
        self.refresh_failure_count = 0
        self.last_refresh_failure: str | None = None
        self._command_lock = asyncio.Lock()
        self._last_car_events: dict[str, tuple[str, float]] = {}
        self._queued_commands = 0  # running + waiting
        self._last_active_refresh_at: float | None = None
        self._last_wake_at: float | None = None
        self._mqtt_failures = 0
        self._mqtt_next_attempt = 0.0
        self._mqtt_last_error: DeepalApiError | None = None
        self.mqtt_fallback_active = False
        self._rate_limited_until = 0.0
        self._last_session_refresh: float | None = None
        self._wake_lock = asyncio.Lock()
        self.charge_plan_lock = asyncio.Lock()
        # S07 (TLV) only: the latest live MQTT overlay and when it arrived (ms),
        # re-applied over a REST poll that is older than it.
        self._live_overlay: dict[str, Any] | None = None
        self._live_overlay_at_ms = 0
        # S07: the position from the last REST poll, before live values are
        # merged over it. Only the diagnostics location check reads it.
        self.rest_location: dict[str, Any] | None = None
        # The last live fan level, and whether it was seen going from running to
        # stopped (climate off) with nothing newer since.
        self._last_live_fan: float | None = None
        # S07 doors seen open, by position: None while open, then when they shut.
        self._door_shut_at: dict[int, float | None] = {}
        self._live_fan_stopped = False
        self._rest_charge_at_unplug: tuple[Any, ...] | None = None
        self._rest_charge_at_live_status: tuple[Any, ...] | None = None
        # S07: parked and no longer sending the battery current, so it is held at
        # 0, and what REST said for it then.
        self._parked_current_cleared = False
        self._rest_current_when_cleared: float | None = None
        self._live_status: dict[str, Any] | None = None

    async def async_load_saved_unplug(self) -> None:
        """Restore the S07's unplugged state, before the first refresh."""
        self._unplug_store = unplug_store(self.hass, self.entry.entry_id)
        stored = await self._unplug_store.async_load()
        saved = stored.get("rest_charge") if isinstance(stored, dict) else None
        # JSON turned the tuple into a list, which would never compare equal.
        self._saved_unplug = tuple(saved) if isinstance(saved, list) else None

    async def async_load_last_values(self) -> None:
        """Restore the readings saved before a restart, before the first refresh."""
        self._last_values_store = last_values_store(self.hass, self.entry.entry_id)
        stored = await self._last_values_store.async_load()
        saved = stored.get("values") if isinstance(stored, dict) else None
        self._saved_values = dict(saved) if isinstance(saved, dict) else {}
        self._restored_values = dict(self._saved_values)

    async def async_save_last_values(self) -> None:
        """Write the readings now, so a reload doesn't read an older copy."""
        if self._last_values_store is not None:
            await self._last_values_store.async_save({"values": self._saved_values or {}})

    def _keep_last_values(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Fill gaps left by a restart, and note the readings for the next one."""
        if self._last_values_store is None:
            return condition
        if self._restored_values:
            condition = fill(condition, self._restored_values)
        saved = {**(self._saved_values or {}), **readings(condition)}
        if saved != self._saved_values:
            self._saved_values = saved
            self._last_values_store.async_delay_save(lambda: {"values": self._saved_values}, LAST_VALUES_SAVE_DELAY)
        return condition

    def start_live_mqtt_session(self) -> None:
        """Start the live MQTT session as a background task tied to this entry.

        Idempotent: does nothing if a session is already running. The caller
        is responsible for only calling this for a literal "MQTT" vehicle or a
        "TLV" one (see vehicle_uses_mqtt/vehicle_uses_sda/vehicle_uses_tlv)
        with the option enabled - this does not re-check either.
        """
        if self._live_mqtt_task is not None and not self._live_mqtt_task.done():
            return
        self._live_mqtt_task = self.entry.async_create_background_task(
            self.hass, self._async_live_mqtt_loop(), name=f"deepal_live_mqtt_{self.entry.entry_id}"
        )

    @property
    def live_mqtt_status(self) -> dict[str, Any]:
        """Health of the live MQTT session, for the diagnostics download.

        Counts completed sessions and pushes, and keeps the last error, so a
        download shows whether a broker was reached and telemetry arrived.
        """
        if getattr(self, "_live_status", None) is None:
            self._live_status = {
                "sessions_completed": 0,
                "pushes": 0,
                "last_push_at": None,
                "consecutive_failures": 0,
                "last_error": None,
                "last_error_at": None,
                "events": 0,
                "recent_events": [],
                # For judging the longer live connection: how long each one lasts.
                "failures": 0,
                "last_session_seconds": None,
                "longest_session_seconds": None,
            }
        return self._live_status

    @property
    def long_live_session(self) -> bool:
        """Whether the longer live connection (S07 trial) is switched on."""
        return bool(self.entry.options.get(CONF_LONG_LIVE_SESSION, False))

    @callback
    def set_long_live_session(self, enabled: bool) -> None:
        """Switch the longer live connection on or off, without reloading the entry.

        The current connection ends within a few seconds and the next one uses
        the new length, so nothing has to wait out the old one.
        """
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, CONF_LONG_LIVE_SESSION: enabled}
        )
        self.client.end_live_session()

    def _note_live_session_length(self, seconds: float) -> None:
        status = self.live_mqtt_status
        status["last_session_seconds"] = round(seconds)
        status["longest_session_seconds"] = max(status["longest_session_seconds"] or 0, round(seconds))

    async def stop_live_mqtt_session(self) -> None:
        """Cancel the live MQTT session and wait for it to actually stop."""
        task, self._live_mqtt_task = self._live_mqtt_task, None
        self._stop_waiting_to_unplug()
        self._stop_waiting_to_charge()
        self._live_overlay = None
        self._last_live_fan = None
        self._live_fan_stopped = False
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def _async_live_mqtt_loop(self) -> None:
        """Reconnect loop around DeepalClient.mqtt_live_condition_stream.

        A cycle that completes normally (the bounded duration elapsed) is
        followed by a short, fixed delay before the next one; a cycle that
        raises is followed by an exponential backoff. Either way, this never
        stops on its own - only cancellation (stop_live_mqtt_session) ends
        it - so a transient failure does not silently turn this feature off.
        """
        failures = 0
        while True:
            # Only passed when set, so the S05 call is exactly as before.
            extra = {"on_event": self._on_live_event}
            if self._live_session_is_tlv:
                extra["tlv"] = True
                extra["on_steady"] = self._note_live_session_works
            # Only the S07: an S05's poll takes the connection every minute.
            long = extra.get("tlv") and self.long_live_session
            duration = MQTT_LONG_LIVE_SESSION_DURATION if long else MQTT_LIVE_SESSION_DURATION
            started = time.monotonic()
            try:
                await self.client.mqtt_live_condition_stream(
                    self.vehicle_id, self._on_live_condition, duration=duration, **extra
                )
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - any failure just retries with backoff
                self._note_live_session_length(time.monotonic() - started)
                if time.monotonic() - started > MQTT_LIVE_SESSION_DURATION:
                    failures = 0  # it worked for a good while, so retry quickly
                failures += 1
                delay = min(MQTT_LIVE_ERROR_BACKOFF_MAX, MQTT_LIVE_ERROR_BACKOFF_BASE * 2 ** (failures - 1))
                if isinstance(err, DeepalSessionInvalidated) and await self._async_refresh_session_once():
                    # The login session expired mid-run (seen at a fixed hour
                    # overnight): refresh it here and reconnect straight away,
                    # instead of retrying with the dead token until the next
                    # REST poll happens to refresh it.
                    delay = MQTT_LIVE_RECONNECT_DELAY
                _LOGGER.debug("Deepal live MQTT session error (%s); retrying in %s s", err, delay)
                status = self.live_mqtt_status
                status["failures"] += 1
                status["consecutive_failures"] = failures
                status["last_error"] = f"{type(err).__name__}: {err}"
                status["last_error_at"] = datetime.now(UTC).isoformat()
                # Slow polling relies on live pushes to notice the car waking.
                self._resume_normal_polling()
            else:
                self._note_live_session_length(time.monotonic() - started)
                failures = 0
                delay = MQTT_LIVE_RECONNECT_DELAY
                status = self.live_mqtt_status
                status["sessions_completed"] += 1
                status["consecutive_failures"] = 0
            await asyncio.sleep(delay)

    def _note_live_session_works(self) -> None:
        """Stop counting an earlier failure against a connection that now works.

        A long connection only completes after 30 minutes. Until then the count
        kept Awake unknown and slow parked polling off.
        """
        self.live_mqtt_status["consecutive_failures"] = 0

    @property
    def _live_session_is_tlv(self) -> bool:
        """Return whether the live session is for an S07 (TLV) vehicle."""
        return vehicle_uses_tlv((getattr(self, "data", None) or {}).get("vehicle") or {})

    def _on_live_event(self, item: dict[str, Any]) -> None:
        """Fire a ``deepal_car_event`` for a notice the car pushed on its event topic (S05, S07).

        A burst of the same event code with the same params (the car sends
        AbnNotSleepEvent once per control unit within seconds) fires once.
        """
        code = str(item.get("event_code"))
        params = item.get("params") if isinstance(item.get("params"), dict) else {}
        params = {
            key: value
            for key, value in params.items()
            if value not in (None, "") and key.lower() not in _EVENT_PRIVATE_KEYS
        }
        now = time.monotonic()
        seen = self.__dict__.setdefault("_last_car_events", {})
        last = seen.get(code)
        fingerprint = repr(sorted((k, repr(v)) for k, v in params.items() if k not in _EVENT_TIMESTAMP_KEYS))
        if last and last[0] == fingerprint and now - last[1] < CAR_EVENT_REPEAT_WINDOW:
            return
        seen[code] = (fingerprint, now)

        data: dict[str, Any] = {
            "vehicle_id": self.vehicle_id,
            "event_code": code,
            "service_code": item.get("service_code"),
            "params": params,
        }
        device = dr.async_get(self.hass).async_get_device(identifiers={(DOMAIN, self.vehicle_id)})
        if device is not None:
            data["device_id"] = device.id
        status = self.live_mqtt_status
        status["events"] += 1
        status["recent_events"] = [
            {"at": datetime.now(UTC).isoformat(), "event_code": code, "service_code": item.get("service_code")},
            *status["recent_events"],
        ][:10]
        self.hass.bus.async_fire(EVENT_CAR, data)

    def _on_live_condition(self, condition: dict[str, Any]) -> None:
        """Push a live MQTT update between polls, without disturbing the rest
        of the coordinator's data (vehicle list, vehicle metadata, OTA).

        This runs alongside the existing periodic poll, not instead of it:
        the poll keeps running on its own schedule regardless of whether this
        session is healthy, so a live-session outage never makes telemetry go
        stale beyond the normal poll interval.
        """
        current = self.data or {}
        status = self.live_mqtt_status
        status["pushes"] += 1
        status["last_push_at"] = datetime.now(UTC).isoformat()
        self._note_live_session_works()
        if self._live_session_is_tlv:
            # An S07 push is a partial overlay of verified fields: merge it
            # into the REST condition rather than replacing it. The car sends
            # a full snapshot every 30 s and small change-only deltas in
            # between (seen 2026-12-11), so accumulate pushes: a delta must not
            # drop the fields or raw signals the previous snapshot set.
            self._expire_volatile_live_values()
            condition = self._wait_to_charge(self._wait_to_unplug(condition))
            self._forget_unplugged_state(condition)
            condition = self._clear_parked_current(condition)
            self._live_overlay = merge_condition(self._live_overlay or {}, condition)
            self._live_overlay_at_ms = int(time.time() * 1000)
            self._track_live_fan(condition)
            condition = self._apply_live_climate(self._apply_live_overlay(current.get("condition") or {}))
        else:
            # An S05 push replaces the condition, and never carries what only REST has.
            self._add_cached_rest_values(condition)
        condition = self._finish_condition(condition, current.get("vehicle") or {})
        self._async_set_live_data({**current, "condition": condition})
        self._resume_normal_polling()  # the car is awake

    def _wait_to_unplug(self, push: dict[str, Any]) -> dict[str, Any]:
        """Keep the cable connected until the S07 has reported it out for a few seconds.

        With the cable in all day, an AU S07 reported both guns out 17 times for
        0.05 to 0.6 s as its wallbox started again, while the wallbox itself never
        saw it leave (2026-12-25). Only the cable waits: "not charging" in the
        same push applies at once.
        """
        charge = push.get("charge")
        if not isinstance(charge, dict):
            return push
        guns = (charge.get("chargeConStatus"), charge.get("dcChargeGunConnectStatus"))
        if 3 in guns:
            self._stop_waiting_to_unplug()
        live = (self._live_overlay or {}).get("charge") or {}
        if guns != (0, 0) or 3 not in (live.get("chargeConStatus"), live.get("dcChargeGunConnectStatus")):
            return push
        if self._cancel_unplug is None:
            self._cancel_unplug = async_call_later(self.hass, UNPLUG_SETTLE_SECONDS, self._unplug_now)
        kept = {k: v for k, v in charge.items() if k not in ("chargeConStatus", "dcChargeGunConnectStatus")}
        return {**push, "charge": kept}

    def _stop_waiting_to_unplug(self) -> None:
        if self._cancel_unplug is not None:
            self._cancel_unplug()
            self._cancel_unplug = None

    @callback
    def _unplug_now(self, _now: datetime) -> None:
        """Show the cable as out: no push has said it's back since the wait began."""
        self._cancel_unplug = None
        if not self._live_overlay:
            return
        unplugged = {"charge": dict(_UNPLUGGED_VALUES)}
        self._live_overlay = merge_condition(self._live_overlay, unplugged)
        current = self.data or {}
        self._async_set_live_data(
            {**current, "condition": merge_condition(current.get("condition") or {}, unplugged)}
        )

    def _wait_to_charge(self, push: dict[str, Any]) -> dict[str, Any]:
        """Keep Charging off until the S07 has reported it for a while.

        Sitting at its charge limit, an AU S07 reported charging dozens of times
        in an afternoon, mostly for under a second (2026-12-25). Only the start
        waits: anything else applies at once.
        """
        charge = push.get("charge")
        if not isinstance(charge, dict) or "chargeStatus" not in charge:
            return push
        if charge["chargeStatus"] != 6:
            self._stop_waiting_to_charge()
            return push
        shown = (((self.data or {}).get("condition") or {}).get("charge") or {}).get("chargeStatus")
        if shown is None or shown == 6:
            self._stop_waiting_to_charge()
            return push
        if self._cancel_charging is None:
            self._cancel_charging = async_call_later(self.hass, CHARGING_SETTLE_SECONDS, self._charging_now)
        # The raw flag waits with it, as Charging status reads it for the reason.
        raw = dict(push.get("rawMqtt") or {})
        before = ((self._live_overlay or {}).get("rawMqtt") or {}).get("batteryChargeStatus")
        if before is None:
            raw.pop("batteryChargeStatus", None)
        else:
            raw["batteryChargeStatus"] = before
        return {**push, "charge": {**charge, "chargeStatus": shown}, "rawMqtt": raw}

    def _stop_waiting_to_charge(self) -> None:
        if self._cancel_charging is not None:
            self._cancel_charging()
            self._cancel_charging = None

    @callback
    def _charging_now(self, _now: datetime) -> None:
        """Show charging: no push has said otherwise since the wait began."""
        self._cancel_charging = None
        if not self._live_overlay:
            return
        charging = {"charge": {"chargeStatus": 6}, "rawMqtt": {"batteryChargeStatus": 1}}
        self._live_overlay = merge_condition(self._live_overlay, charging)
        current = self.data or {}
        self._async_set_live_data(
            {**current, "condition": merge_condition(current.get("condition") or {}, charging)}
        )

    @callback
    def _async_set_live_data(self, data: dict[str, Any]) -> None:
        """Publish a live push without moving the next poll.

        Home Assistant's async_set_updated_data restarts the poll timer. The
        S07 pushes every 30 s, so with it the 60 s REST poll never ran while
        the car was awake (seen 2026-12-17: no condition poll for 10+ minutes
        during a charge), and REST values only updated once the car slept.
        """
        self.data = data
        self.last_update_success = True
        self.async_update_listeners()

    def _slow_polling_while_parked(self, condition: dict[str, Any]) -> None:
        """Poll less often while an S07 sleeps parked, off and unplugged.

        Only with a working live connection, which reports the car waking.
        """
        if (
            not self._live_overlay  # nothing pushed since the start, so not proven to work
            or not self._live_session_running
            or self.live_mqtt_status["consecutive_failures"]
            or self._live_pushes_are_fresh()
            or not _parked_and_unplugged(condition)
            or self.update_interval is None
            or self.update_interval.total_seconds() >= PARKED_SCAN_INTERVAL
        ):
            return
        self._normal_interval = self.update_interval
        self.update_interval = timedelta(seconds=PARKED_SCAN_INTERVAL)

    @callback
    def _resume_normal_polling(self, *, refresh: bool = True) -> None:
        """Go back to the user's poll interval, and poll now, if polling was slowed."""
        if self._normal_interval is None:
            return
        self.update_interval, self._normal_interval = self._normal_interval, None
        if refresh:
            self.hass.async_create_task(self.async_request_refresh())

    @property
    def _live_session_running(self) -> bool:
        task = self._live_mqtt_task
        return task is not None and not task.done()

    def _hold_odometer(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Keep the live odometer's decimals over REST's whole kilometres.

        REST truncates the odometer, live reports carry a fraction. Without this
        the reading steps back (18498.4 to 18498) whenever a poll follows a live
        report, which a total-increasing sensor would record as a reset. A lower
        or equal reading within the same kilometre keeps the last value (equal
        too, or 18640 and 18640.0 take turns in the history); anything else
        passes through. Idea from RaiAnsar/my-deepal (MIT).
        """
        status = condition.get("vehicleStatus")
        value = status.get("totalMileage") if isinstance(status, dict) else None
        if not isinstance(value, int | float):
            return condition
        last = getattr(self, "_last_odometer", None)
        if isinstance(last, int | float) and value <= last and math.floor(last) == math.floor(value):
            return {**condition, "vehicleStatus": {**status, "totalMileage": last}}
        self._last_odometer = value
        return condition

    def seed_odometer(self, value: float) -> None:
        """Start the odometer hold from the value saved before a restart."""
        last = getattr(self, "_last_odometer", None)
        if not isinstance(last, int | float) or value > last:
            self._last_odometer = value

    def _finish_condition(self, condition: dict[str, Any], vehicle: dict[str, Any]) -> dict[str, Any]:
        """Tidy a condition before it is shown: the same steps for a poll, a push and a refresh."""
        condition = self._hold_seat_gears(condition)
        if vehicle_uses_tlv(vehicle):
            condition = self._hold_windows_at_open_doors(condition)
        condition = add_seat_roles(condition, vehicle.get("driveSeatPosition"), by_role=vehicle_uses_tlv(vehicle))
        condition = self._hold_odometer(self._settle_charge_status(self._hold_tyre_pressures(condition)))
        return self._without_location_if_off(self._keep_last_values(condition))

    def _hold_windows_at_open_doors(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Keep each S07 window's last reading while its own door is open.

        The frameless glass drops to 10 as a door opens and goes back up as it
        closes, and the driver's flashes 100 for under a second after that (AU
        S07, 2026-12-14 to 23), so opening a door also "opened" its window. A
        window really moved meanwhile shows at the first update after the door
        has been shut for WINDOW_SETTLE_SECONDS.
        """
        door, window = condition.get("door"), condition.get("window")
        doors = door.get("doors") if isinstance(door, dict) else None
        if not isinstance(doors, list) or not isinstance(window, dict):
            return condition
        now = time.monotonic()
        shut = self._door_shut_at = getattr(self, "_door_shut_at", None) or {}
        for index, state in enumerate(doors):
            if state == 1:
                shut[index] = None  # open now
            elif shut.get(index, now) is None:
                shut[index] = now
        held = {i for i, shut_at in shut.items() if shut_at is None or now - shut_at < WINDOW_SETTLE_SECONDS}
        shown = ((self.data or {}).get("condition") or {}).get("window")
        if not held or not isinstance(shown, dict):
            return condition
        kept = dict(window)
        for key in ("windows", "openDegree"):
            new, old = window.get(key), shown.get(key)
            if isinstance(new, list) and isinstance(old, list) and len(new) == len(old):
                kept[key] = [old[i] if i in held and old[i] is not None else value for i, value in enumerate(new)]
        return {**condition, "window": kept}

    def _settle_charge_status(self, condition: dict[str, Any]) -> dict[str, Any]:
        """S05 only: a "charging" state with no current is not charging (see settle_charge_status)."""
        if not self.mqtt_commands_supported:
            return condition
        return settle_charge_status(condition, (self.data or {}).get("condition"))

    def _hold_tyre_pressures(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Treat all tyres at 0 kPa as no reading and keep the last real values.

        An S07 sends 0 for all four while it has nothing from the sensors. One
        tyre at 0 with the others reading is passed through: it may be flat.
        """
        tyres = condition.get("tire")
        if not isinstance(tyres, dict):
            return condition
        pressures = {
            wheel: tyre["pressure"]
            for wheel, tyre in tyres.items()
            if isinstance(tyre, dict) and isinstance(tyre.get("pressure"), int | float)
        }
        if not pressures:
            return condition
        if any(pressures.values()):
            self._last_tyre_pressures = pressures
            return condition
        held = {
            wheel: {**tyres[wheel], "pressure": (self._last_tyre_pressures or {}).get(wheel)} for wheel in pressures
        }
        return {**condition, "tire": {**tyres, **held}}

    def _hold_seat_gears(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Treat a seat heatStatus / ventStatus of -1 as no reading, keep the last real gear.

        A parked S07 reports -1 for every seat between wakes (seen on an AU S07,
        2026-12-14); a forced refresh reads the real value (0 when off). Holding
        the last real reading stops the seat heater and ventilation entities
        flipping to "on" (-1 is not 0) and the levels to -1 on each ordinary poll.
        Runs before add_seat_roles so the driver/passenger aliases inherit it.
        """
        seats = condition.get("seat")
        if not isinstance(seats, dict):
            return condition
        remembered = {position: dict(gears) for position, gears in (self._last_seat_gears or {}).items()}
        held: dict[str, Any] = {}
        for position, seat in seats.items():
            if not isinstance(seat, dict):
                continue
            seat = dict(seat)
            last = remembered.setdefault(position, {})
            for key in ("heatStatus", "ventStatus"):
                reading = seat.get(key)
                if isinstance(reading, int) and not isinstance(reading, bool) and reading >= 0:
                    last[key] = reading
                elif key in last:
                    seat[key] = last[key]
            held[position] = seat
        self._last_seat_gears = {position: gears for position, gears in remembered.items() if gears}
        return {**condition, "seat": {**seats, **held}}

    def _apply_live_overlay(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Merge the latest S07 live overlay into a REST condition, stamped with its time."""
        if not self._live_overlay:
            return condition
        merged = merge_condition(condition, self._live_overlay)
        stamp = self._live_overlay_at_ms
        top = condition.get("lastUpdatedAt")
        merged["lastUpdatedAt"] = str(stamp) if isinstance(top, str) else stamp
        if isinstance(merged.get("vehicleStatus"), dict):
            merged["vehicleStatus"] = {**merged["vehicleStatus"], "lastUpdatedAt": stamp}
        return merged

    def _merge_live_into_rest(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Combine a fresh S07 REST condition with the latest live push."""
        condition = place_front_doors_and_windows(
            condition, getattr(getattr(self, "client", None), "drive_side", None)
        )
        self.rest_location = condition.get("locationGeo") if self.location_enabled else None
        rest_charge = _charge_fingerprint(condition.get("charge"))
        self._note_rest_seats(condition)
        return self._hold_saved_unplug(self._combine_live_and_rest(condition), rest_charge)

    def _note_rest_seats(self, condition: dict[str, Any]) -> None:
        """Forget the live seat levels once REST reports different ones than before.

        REST may only change at a vehicle refresh or a command, so an unchanged
        reading is older than the live one. A -1 is no reading.
        """
        seats = condition.get("seat")
        if not isinstance(seats, dict):
            return
        reading = tuple(
            (seats.get(position) or {}).get(key) for position in _LIVE_SEATS for key in ("heatStatus", "ventStatus")
        )
        if any(value is None or value < 0 for value in reading):
            return
        if reading != self._rest_seats and not self._overlay_is_newer(condition):
            (self._live_overlay or {}).pop("seat", None)
        self._rest_seats = reading

    def _keep_live_seats(self, condition: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
        """Keep the live seat levels over a poll that repeats an old reading.

        Also once pushes stop, if the live connection still works: the car is
        asleep then, so nothing has changed since its last push.
        """
        quiet = self._live_session_running and not self.live_mqtt_status["consecutive_failures"]
        if not overlay.get("seat") or not (quiet or self._live_pushes_are_fresh()):
            return condition
        return merge_condition(condition, {"seat": overlay["seat"]})

    def _hold_saved_unplug(self, condition: dict[str, Any], rest_charge: tuple[Any, ...]) -> dict[str, Any]:
        """Keep the S07 unplugged after a restart, until live data or a REST change says otherwise.

        _keep_live_plug_state does this from the live overlay, which a restart
        empties. A sleeping car pushes nothing, so REST's old "charging" could
        otherwise stay up until the car next wakes. Idea from
        Sunek0/ha-deepal-alternative v1.10.0.
        """
        live = (self._live_overlay or {}).get("charge") or {}
        guns = (live.get("chargeConStatus"), live.get("dcChargeGunConnectStatus"))
        if 3 not in guns and None in guns:  # no live word on the guns yet
            if self._saved_unplug is None or rest_charge != self._saved_unplug:
                self._save_unplug(None)
                return condition
            return {**condition, "charge": {**(condition.get("charge") or {}), **_UNPLUGGED_VALUES}}
        charge = condition.get("charge") or {}
        unplugged = guns == (0, 0) and all(charge.get(key) == 0 for key in _UNPLUGGED_FIELDS[:2])
        self._save_unplug(rest_charge if unplugged else None)
        return condition

    def _save_unplug(self, rest_charge: tuple[Any, ...] | None) -> None:
        if rest_charge == self._saved_unplug:
            return
        self._saved_unplug = rest_charge
        if self._unplug_store is not None:
            self._unplug_store.async_delay_save(
                lambda: {"rest_charge": None if self._saved_unplug is None else list(self._saved_unplug)}, 5
            )

    def _combine_live_and_rest(self, condition: dict[str, Any]) -> dict[str, Any]:
        self._expire_volatile_live_values()
        if self._overlay_is_newer(condition):
            # A REST poll older than the last live push would otherwise roll
            # the pushed fields back until the next push.
            return self._apply_live_climate(self._apply_live_overlay(condition))
        overlay = self._live_overlay
        if not overlay:
            return condition
        # A newer REST poll wins for every field it has, but REST never has
        # some live-only fields (the raw MQTT signals, the S07's speed): keep
        # the latest of those so their entities don't drop to unknown until
        # the next push.
        rest_charge = _charge_fingerprint(condition.get("charge"))
        condition = merge_condition(overlay, condition)
        condition = self._keep_live_plug_state(condition, overlay, rest_charge)
        condition = self._keep_parked_current(condition)
        condition = self._keep_live_car_status(condition, overlay)
        condition = self._keep_live_seats(condition, overlay)
        condition = self._apply_live_climate(condition)
        return _keep_precise_tyres(_keep_precise_odometer(condition, overlay), overlay)

    def _track_live_fan(self, push: dict[str, Any]) -> None:
        """Note the fan level in an S07 push, and whether the fan has just stopped."""
        raw = push.get("rawMqtt")
        fan = raw.get("frontReqWindLevel") if isinstance(raw, dict) else None
        if not isinstance(fan, int | float):
            return
        if fan > 0:
            self._live_fan_stopped = False
        elif (getattr(self, "_last_live_fan", None) or 0) > 0:
            self._live_fan_stopped = True
        self._last_live_fan = fan

    def note_climate_on_requested(self) -> None:
        """Stop holding climate off when no live data can show it starting."""
        if not self._live_pushes_are_fresh():
            self._live_fan_stopped = False

    def _apply_live_climate(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Set the S07's climate on or off from the live fan.

        REST's acStatus only changes at a vehicle refresh, which is skipped
        while pushes arrive. The S07's live airStatus reads 1 even with the
        climate off, but frontReqWindLevel is above 0 while it runs and 0 when
        it's off. A fan seen stopping means off, and stays so after pushes end
        so the old REST value doesn't come back. A fan that was never seen
        running doesn't override REST.
        """
        hvac = condition.get("hvac")
        if not isinstance(hvac, dict):
            return condition
        if getattr(self, "_live_fan_stopped", False):
            return {**condition, "hvac": {**hvac, "acStatus": 0}}
        raw = (self._live_overlay or {}).get("rawMqtt")
        fan = raw.get("frontReqWindLevel") if isinstance(raw, dict) else None
        if not isinstance(fan, int | float) or fan <= 0 or not self._live_pushes_are_fresh():
            return condition
        return {**condition, "hvac": {**hvac, "acStatus": 1}}

    def _keep_live_car_status(self, condition: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
        """Keep the live Vehicle status over a newer REST poll while pushes are fresh.

        REST's status only changes at a vehicle refresh, which is skipped while
        pushes arrive, so on a drive it kept saying parked. Once pushes stop,
        REST decides again.
        """
        live = (overlay.get("vehicleStatus") or {}).get("status")
        status = condition.get("vehicleStatus")
        if live is None or not isinstance(status, dict) or not self._live_pushes_are_fresh():
            return condition
        return {**condition, "vehicleStatus": {**status, "status": live}}

    def _forget_unplugged_state(self, push: dict[str, Any]) -> None:
        """Drop the "not charging" an earlier unplugged push left in the overlay.

        Both guns at 0 also set the charging status to not charging and the
        time left to 0. A later push with a gun connected only sets that gun,
        and pushes accumulate, so the old "not charging" stayed and was applied
        over the poll for the whole charge (AU S07, 2026-12-12: Charge status
        said Not Charging at 44 A until the integration was reloaded).
        """
        charge = push.get("charge")
        if not isinstance(charge, dict) or 3 not in (charge.get("chargeConStatus"), charge.get("dcChargeGunConnectStatus")):
            return
        kept = (self._live_overlay or {}).get("charge")
        if not isinstance(kept, dict):
            return
        stale = {"chargeStatus", "remainChargeTime"} - charge.keys()
        self._live_overlay["charge"] = {
            key: value
            for key, value in kept.items()
            if key not in stale and not (key in ("chargeConStatus", "dcChargeGunConnectStatus") and value == 0)
        }

    def _clear_parked_current(self, push: dict[str, Any]) -> dict[str, Any]:
        """Set the battery current to 0 once a parked S07 stops sending it.

        Switched off, the car keeps sending the pack voltage but often leaves
        the current out. Pushes accumulate, so the last current from the drive
        stayed, and Battery power with it (AU S07, 2026-12-29: 3 A and 1.11 kW
        while parked and off). Some stops do carry the current, and that is
        used as it is. Not while plugged in, when current may be flowing.

        The push at the end of an AC charge does carry a current, but the
        charge's last one, so that is cleared as well (see _charge_current_is_old).
        """
        raw = push.get("rawMqtt")
        raw = raw if isinstance(raw, dict) else {}
        if self._charge_current_is_old(raw):
            return self._with_no_battery_current(push, raw)
        if "totalCurrent" in raw:
            self._parked_current_cleared = False
            return push
        if "totalVoltage" not in raw or raw.get("powerStatusFeedBack") != 0:
            return push
        overlay = self._live_overlay or {}
        charge = {**(overlay.get("charge") or {}), **(push.get("charge") or {})}
        if 3 in (charge.get("chargeConStatus"), charge.get("dcChargeGunConnectStatus")):
            return push
        return self._with_no_battery_current(push, raw)

    def _charge_current_is_old(self, raw: dict[str, Any]) -> bool:
        """Return whether a push carries the current of a charge that has stopped.

        When an AU S07 finished charging (2026-12-30), its full push said
        complete and no current from the charger, but still -14.5 A into the
        battery. With the car off nothing else can charge it. DC charging is
        left alone, as the AC current says nothing about it.
        """
        current = _as_float(raw.get("totalCurrent"))
        if current is None or current >= 0:
            return False
        known = {**((self._live_overlay or {}).get("rawMqtt") or {}), **raw}
        return (
            known.get("batteryChargeStatus") in (0, 2, 3, 4)
            and known.get("obcChrgInpAcI") == 0
            and known.get("powerStatusFeedBack") == 0
            and known.get("dcDhargeGunConnectionState") != 1
        )

    def _with_no_battery_current(self, push: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
        """Return the push with the battery current at 0, and hold it over the poll."""
        if not getattr(self, "_parked_current_cleared", False):
            self._parked_current_cleared = True
            self._rest_current_when_cleared = None
        # None rather than left out: the last poll's condition has them as well,
        # and a missing key would let its older reading back in.
        return {
            **push,
            "charge": {**(push.get("charge") or {}), "dcChargeCurrent": 0.0},
            "rawMqtt": {**raw, "totalCurrent": None, "battDCChrgInCurr": None},
        }

    def _keep_parked_current(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Keep that 0 over a newer REST poll, which repeats the drive's last current.

        Until REST's value changes from what it said then, so a charge that
        starts while the live session is down still shows.
        """
        charge = condition.get("charge")
        if not getattr(self, "_parked_current_cleared", False) or not isinstance(charge, dict):
            return condition
        current = charge.get("dcChargeCurrent")
        if self._rest_current_when_cleared is None:
            self._rest_current_when_cleared = current
        if current != self._rest_current_when_cleared:
            return condition
        return {**condition, "charge": {**charge, "dcChargeCurrent": 0.0}}

    def _keep_live_plug_state(
        self, condition: dict[str, Any], overlay: dict[str, Any], rest_charge: tuple[Any, ...]
    ) -> dict[str, Any]:
        """Keep the live plug state over a newer REST poll whose charge data is stale.

        REST's charge block lags: on an AU S07 it still said charging, gun
        connected and 89 minutes left after the car was unplugged and driven,
        while both live gun states said 0. A live "nothing plugged in" holds
        until REST's charge data actually changes from what it said then, even
        after the pushes stop as the car sleeps, so a stale "Charging" can't come
        back. A real change in REST (say the car is plugged in while the live
        session is down) wins. A live "connected" only holds while pushes are
        fresh.
        """
        live = overlay.get("charge")
        live = live if isinstance(live, dict) else {}
        if live.get("chargeConStatus") == 0 and live.get("dcChargeGunConnectStatus") == 0:
            stale = getattr(self, "_rest_charge_at_unplug", None)
            if stale is None:
                self._rest_charge_at_unplug = stale = rest_charge
            if rest_charge != stale:
                return condition
            kept = {key: live[key] for key in _UNPLUGGED_FIELDS if key in live}
        else:
            self._rest_charge_at_unplug = None
            fresh = self._live_pushes_are_fresh()
            plugged = 3 in (live.get("chargeConStatus"), live.get("dcChargeGunConnectStatus"))
            # The live charging flag holds the same way a live unplug does:
            # REST's charge status lags by up to a quarter of an hour (seen at
            # the start of an AU S07 charge), so once the car stops and sleeps
            # a stale REST "Charging" must not come back. It holds until REST's
            # charge data changes from what it said at the last fresh push.
            hold = None
            if plugged and live.get("chargeStatus") in (1, 6):
                at_status = getattr(self, "_rest_charge_at_live_status", None)
                if fresh or at_status is None:
                    self._rest_charge_at_live_status = at_status = rest_charge
                if rest_charge == at_status:
                    hold = live["chargeStatus"]
            else:
                self._rest_charge_at_live_status = None
            kept = {}
            if fresh:
                kept = {key: live[key] for key in ("chargeConStatus", "dcChargeGunConnectStatus") if live.get(key) == 3}
            if hold is not None:
                kept["chargeStatus"] = hold
        if not kept:
            return condition
        return {**condition, "charge": {**(condition.get("charge") or {}), **kept}}

    def _expire_volatile_live_values(self) -> None:
        """Forget live-only values that go stale, once pushes have stopped.

        REST has nothing to replace the S07's speed or the pack voltage and
        current behind Charging power, so without this they would keep their
        last pushed reading (a parked car still "doing 60") after the live
        session drops. Body states such as the bonnet are kept: they can't
        change while the car sleeps, which is when pushes stop. The next push
        brings everything back.
        """
        overlay = self._live_overlay
        if not overlay or time.time() * 1000 - self._live_overlay_at_ms < LIVE_VALUES_STALE_SECONDS * 1000:
            return
        status = overlay.get("vehicleStatus")
        raw = overlay.get("rawMqtt")
        # A last speed of 0 stays: the car stopped before it went quiet, so
        # 0 is still true, and dropping it turned the parked history into a
        # 0/unknown sawtooth. Only a nonzero reading is forgotten.
        parked = isinstance(status, dict) and status.get("speed") == 0
        if isinstance(status, dict) and "speed" in status and not parked:
            overlay["vehicleStatus"] = {k: v for k, v in status.items() if k != "speed"}
        if isinstance(raw, dict) and _VOLATILE_SIGNALS & raw.keys():
            overlay["rawMqtt"] = {
                k: v for k, v in raw.items() if k not in _VOLATILE_SIGNALS or (parked and k == "vehicleSpeed")
            }

    def _overlay_is_newer(self, condition: dict[str, Any]) -> bool:
        """Return whether the live overlay arrived after the REST condition's own timestamp."""
        if not self._live_overlay:
            return False
        rest_at = _as_int(condition.get("lastUpdatedAt"))
        if rest_at is None:
            rest_at = _as_int((condition.get("vehicleStatus") or {}).get("lastUpdatedAt"))
        return rest_at is None or self._live_overlay_at_ms > rest_at

    def _start_rate_limit_backoff(self, err: DeepalRateLimitError) -> float:
        """Stop calling the API for the gateway's Retry-After (bounded); return the delay."""
        delay = min(RATE_LIMIT_MAX_BACKOFF, max(err.retry_after or 0, RATE_LIMIT_MIN_BACKOFF))
        self._rate_limited_until = time.monotonic() + delay
        _LOGGER.warning("The Deepal API rate limited the request; not calling it again for %.0f s", delay)
        return delay

    async def _async_refresh_and_persist_tokens(self) -> None:
        """Refresh the session tokens and store them in the config entry."""
        await self.client.refresh_tokens()
        self.save_refreshed_tokens()

    def save_refreshed_tokens(self) -> None:
        """Persist the client's current tokens to the config entry.

        Called both by the poll's refresh above and by the client itself when
        ``_post`` refreshes an expired token outside the poll, so a token the
        client renewed on a command or a probe survives a restart.
        """
        tokens = self.client.tokens
        new_data = dict(self.entry.data)
        new_data[CONF_ACCESS_TOKEN] = tokens.access_token
        if tokens.refresh_token:
            new_data[CONF_REFRESH_TOKEN] = tokens.refresh_token
        # Some regions send a new cacToken as well, which goes with the new access token.
        cac_token = getattr(self.client, "cac_token", None)
        if cac_token:
            new_data[CONF_CAC_TOKEN] = cac_token
        self.hass.config_entries.async_update_entry(self.entry, data=new_data)

    def save_ca_token_kind(self, kind: str) -> None:
        """Store which token the CA gateway accepted, to try it first after a restart."""
        if self.entry.data.get(CONF_CA_TOKEN_KIND) != kind:
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, CONF_CA_TOKEN_KIND: kind})

    async def _async_refresh_session_once(self) -> bool:
        """Refresh the session after a session-invalid answer, at most once per interval.

        Returns whether a refresh happened. Failures never raise: this must not
        push an account the CA gateway rejects into a re-login flow.
        """
        now = time.monotonic()
        if self._last_session_refresh is not None and now - self._last_session_refresh < SESSION_REFRESH_MIN_INTERVAL:
            return False
        self._last_session_refresh = now
        try:
            await self._async_refresh_and_persist_tokens()
        except DeepalApiError as err:  # includes auth and rate-limit errors
            _LOGGER.debug("Session refresh after a session-invalid answer failed: %s", err)
            return False
        return True

    async def _async_update_data(self) -> dict[str, Any]:
        # Decided afresh after each poll, so a failed one is retried at the normal pace.
        self._resume_normal_polling(refresh=False)
        remaining = self._rate_limited_until - time.monotonic()
        if remaining > 0:
            raise UpdateFailed(f"The Deepal API rate limited the request; waiting {remaining:.0f} s before the next one")
        try:
            vehicles, condition = await self._async_fetch()
        except DeepalAuthError:
            vehicles, condition = await self._async_renew_and_fetch()
        except DeepalApiError as err:
            raise self._update_failed(err) from err

        self.last_refresh_failure = None
        vehicle = self._vehicle_from_list(vehicles)
        self._async_sync_location_permission_issue(condition, vehicle or {})
        ota, firmware_version, ota_vota = await self._async_ota_info(vehicle or {})
        if vehicle_uses_tlv(vehicle or {}):
            condition = self._merge_live_into_rest(condition)
        condition = self._finish_condition(condition, vehicle or {})
        if vehicle_uses_tlv(vehicle or {}):
            self._slow_polling_while_parked(condition)
        return {
            "vehicles": vehicles,
            "vehicle": vehicle or {},
            "condition": condition,
            "ota": ota,
            "firmware_version": firmware_version,
            "ota_vota": ota_vota,
        }

    def _update_failed(self, err: DeepalApiError) -> UpdateFailed:
        """Note a failed poll and return the error that makes Home Assistant retry it."""
        if isinstance(err, DeepalRateLimitError):
            self._start_rate_limit_backoff(err)
        self._record_refresh_failure(err)
        return UpdateFailed(str(err))

    async def _async_renew_and_fetch(self) -> tuple[Any, Any]:
        """Renew an expired session and read the car again.

        Only a refused renewal, or a renewed session that is refused as well,
        asks the user to sign in again. Any other error is retried at the next poll.
        """
        try:
            await self._async_refresh_and_persist_tokens()
        except DeepalRateLimitError as limited:
            raise self._update_failed(limited) from limited
        except DeepalApiError as err:
            self._record_refresh_failure(err)
            if is_transient_error(err):
                # A network or server failure while renewing the session is
                # not a bad login (Sunek0/ha-deepal-alternative v1.9.2-b7).
                raise UpdateFailed(f"Couldn't renew the Deepal session: {err}") from err
            raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        try:
            return await self._async_fetch()
        except DeepalAuthError as err:
            self._record_refresh_failure(err)
            raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        except DeepalApiError as err:
            raise self._update_failed(err) from err

    async def _async_ota_info(self, vehicle: dict[str, Any]) -> tuple[Any, Any, Any]:
        """Return OTA status, firmware version and the vota OTA block.

        Re-read every OTA_REFRESH_INTERVAL. Only the S07 path has them (MQTT
        vehicles skip all three). They change weeks apart, so reading them on
        every poll was half of the S07's calls. The vota block (the 2.0 OTA
        backend, keyed by VIN) feeds the firmware ``update`` entity. Failures
        are a nice-to-have miss, not a failed update, and are retried at the
        next poll rather than after six hours. When only some of the vota reads
        fail, the rest are kept and all are read again after OTA_PARTIAL_RETRY.
        """
        if vehicle_uses_mqtt(vehicle):
            return None, None, None
        cached = getattr(self, "_ota_cache", None)
        now = time.monotonic()
        if cached is not None and now - cached[0] < OTA_REFRESH_INTERVAL:
            return cached[1], cached[2], cached[3]
        ok = True

        async def _read(what: str, call: Awaitable[Any]) -> Any:
            nonlocal ok
            try:
                return await call
            except DeepalApiError as err:
                _LOGGER.debug("Deepal: failed to fetch %s: %s", what, err)
                ok = False
                return None

        # All at once: one after the other they took about 3 s of every start.
        ota, firmware_version, ota_vota = await asyncio.gather(
            _read("OTA status", self.client.ota_status(self.vehicle_id)),
            _read("firmware version", self.client.ota_current_version(self.vehicle_id)),
            _read("vota OTA info", self.client.ota_vota(vehicle.get("vin"))),
        )
        partial = ota_vota is not None and any(name not in ota_vota for name in VOTA_READS)
        if partial and cached is not None:
            ota_vota = {**(cached[3] or {}), **ota_vota}
        if ok:
            read_at = now - OTA_REFRESH_INTERVAL + OTA_PARTIAL_RETRY if partial else now
            self._ota_cache = (read_at, ota, firmware_version, ota_vota)
        elif cached is not None:
            # Keep showing the last good values while the retry is pending.
            ota = ota if ota is not None else cached[1]
            firmware_version = firmware_version if firmware_version is not None else cached[2]
            ota_vota = ota_vota if ota_vota is not None else cached[3]
        return ota, firmware_version, ota_vota

    async def _async_vehicle_list(self) -> list[dict[str, Any]]:
        """Return the account's vehicles, re-read every VEHICLE_LIST_REFRESH_INTERVAL.

        The list holds the car's model, protocol and drive side, which don't
        change, so it isn't needed on every poll. It is read at startup (and so
        after every login, which reloads the entry).
        """
        cached = getattr(self, "_vehicles_cache", None)
        now = time.monotonic()
        if cached is not None and now - cached[0] < VEHICLE_LIST_REFRESH_INTERVAL:
            return cached[1]
        vehicles = await self.client.vehicles()
        if self._vehicle_from_list(vehicles or []) is not None:
            self._vehicles_cache = (now, vehicles)
            return vehicles
        # The server sometimes answers with no cars (or without this one) for
        # a moment. Keep the last good list; with none yet (startup), fail this
        # refresh so Home Assistant retries rather than setting the car up as
        # an unknown model with the wrong entities.
        if cached is not None:
            _LOGGER.debug("Deepal: vehicle list came back without this car; keeping the last one")
            return cached[1]
        raise DeepalApiError("Deepal vehicle list did not include this car; retrying")

    def _live_pushes_are_fresh(self) -> bool:
        """Return whether an S07 live push arrived in the last LIVE_PUSH_FRESH_SECONDS."""
        if not getattr(self, "_live_overlay", None):
            return False
        return time.time() * 1000 - self._live_overlay_at_ms < LIVE_PUSH_FRESH_SECONDS * 1000

    @property
    def car_awake(self) -> bool | None:
        """Whether the S07 is awake, going by its live pushes: every 30 s awake, none asleep.

        None while there is nothing to go by: a failing live connection, or no
        push yet and no connection that has lasted long enough to notice one.
        """
        if self._live_pushes_are_fresh():
            return True
        status = self.live_mqtt_status
        if not self._live_session_running or status["consecutive_failures"]:
            return None
        return False if self._live_overlay or status["sessions_completed"] else None

    async def async_authorize_qr_code(self, qr_code_or_url: str) -> dict[str, Any]:
        """Authorise a head-unit location QR code, then refresh vehicle data.

        Token refresh matches ``_async_update_data``: one refresh and config-entry
        update on ``DeepalAuthError``, then a single retry. Ported from
        danperks/ha-deepal. Only a refused session is reported as a failed
        login; other errors are passed on as they are.
        """
        try:
            result = await self.client.authorize_qr_code(qr_code_or_url)
        except DeepalAuthError:
            try:
                await self._async_refresh_and_persist_tokens()
            except DeepalApiError as err:
                if is_transient_error(err):
                    raise
                raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
            try:
                result = await self.client.authorize_qr_code(qr_code_or_url)
            except DeepalAuthError as err:
                raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err
        ir.async_delete_issue(self.hass, DOMAIN, f"{self.entry.entry_id}_location_permission")
        await self.async_request_refresh()
        return result

    def _async_sync_location_permission_issue(self, condition: dict[str, Any], vehicle: dict[str, Any]) -> None:
        """Warn while the head unit is not sharing location, and clear it when it is.

        Only for vehicles that get a location tracker (S05 and S07, see
        ``vehicle_reports_location``); never for the E07.
        """
        issue_id = f"{self.entry.entry_id}_location_permission"
        if not vehicle_reports_location(vehicle) or not self.location_enabled:
            # No tracker, so nothing to warn about (also clears an issue from
            # before the Vehicle location option or this gate existed).
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        loc = condition.get("locationGeo") if isinstance(condition, dict) else None
        if not isinstance(loc, dict):
            return
        switch = _as_int(loc.get("locationSwitch"))
        if switch == 0:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                # Only the S05 has a known QR fix; an S07 is switched on in the car.
                is_fixable=vehicle_needs_location_qr(vehicle),
                is_persistent=True,
                severity=ir.IssueSeverity.WARNING,
                translation_key=(
                    "location_permission" if vehicle_needs_location_qr(vehicle) else "location_sharing_off"
                ),
            )
        elif switch == 1:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def _async_fetch(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Fetch vehicle metadata and condition."""
        vehicles = await self._async_vehicle_list()
        vehicle = self._vehicle_from_list(vehicles) or {}
        self.client.drive_side = vehicle.get("driveSeatPosition")
        self.client.absolute_humidity = vehicle_uses_mqtt(vehicle) and not vehicle_uses_sda(vehicle)
        if vehicle_uses_sda(vehicle):
            condition = await self.client.sda_condition(self.vehicle_id)
        elif vehicle_uses_mqtt(vehicle):
            condition = await self._async_mqtt_condition_with_fallback()
            await self._async_overlay_rest_values(
                condition,
                charge_plan=vehicle_supports_mqtt_commands(vehicle) and self.client.commands_enabled,
            )
        else:
            await self._async_maybe_active_condition_refresh()
            condition = await self.client.condition(self.vehicle_id)
        return vehicles, condition

    async def _async_overlay_rest_values(self, condition: dict[str, Any], *, charge_plan: bool = True) -> None:
        """Add what the S05's MQTT reports lack: the charge plan and three warning registers.

        Best-effort: a failed read is logged, keeps the last values and is
        retried at a later poll. One REST read serves both.

        The plan (only with remote commands on) is read every
        CHARGE_PLAN_REFRESH_INTERVAL, and again after any command or a manual
        refresh (see _forget_charge_plan). The car applies a change some seconds
        after taking the command, so it is then read at every poll for a while.

        The airbag, ABS and power steering registers are read every
        WARNING_REGISTER_INTERVAL while the car is on, since a fault only counts then.
        """
        now = time.monotonic()
        status = condition.get("vehicleStatus") or {}
        # Both are already there when REST is the fallback.
        plans = (condition.get("charge") or {}).get("chargePlanList")
        registers = {} if "rawMqtt" in condition else s05_warning_registers(condition)
        cached = self._charge_plan_cache
        plan_due = (
            charge_plan
            and plans is None
            and (
                cached is None
                or now < self._charge_plan_settles_at
                or now - cached[0] >= CHARGE_PLAN_REFRESH_INTERVAL
            )
        )
        registers_due = (
            not registers
            and status.get("powerStatus") == POWER_READY
            and now - self._warning_registers_read_at >= WARNING_REGISTER_INTERVAL
        )
        if plan_due or registers_due:
            try:
                rest_condition = await self.client.condition(self.vehicle_id)
            except DeepalApiError as err:
                _LOGGER.debug("Deepal: reading the REST-only S05 values failed: %s", err)
            else:
                registers = s05_warning_registers(rest_condition)
                self._warning_registers_read_at = now
                if charge_plan:
                    plans = (rest_condition.get("charge") or {}).get("chargePlanList")
        if registers:
            self._warning_registers = registers
        if charge_plan and plans is not None:
            self._charge_plan_cache = (now, plans)
        self._add_cached_rest_values(condition)

    def _add_cached_rest_values(self, condition: dict[str, Any]) -> None:
        """Put the last REST-only values read into an S05 condition that has none."""
        if self._charge_plan_cache is not None:
            charge = condition.get("charge") or {}
            if charge.get("chargePlanList") is None:
                condition["charge"] = {**charge, "chargePlanList": self._charge_plan_cache[1]}
        if self._warning_registers:
            condition["vehicleStatus"] = {**self._warning_registers, **(condition.get("vehicleStatus") or {})}

    def _forget_charge_plan(self) -> None:
        """Read the S05's charging plan again at the next poll, and at each one for a while.

        The last plan stays on show until a read succeeds.
        """
        if self._charge_plan_cache is not None:
            self._charge_plan_cache = (-math.inf, self._charge_plan_cache[1])
        self._charge_plan_settles_at = time.monotonic() + CHARGE_PLAN_SETTLE_TIME

    def async_set_charge_plans(self, plans: list[Any]) -> None:
        """Show charging plans just read from the car."""
        self._charge_plan_cache = (time.monotonic(), plans)
        if self.data:
            condition = self.data.get("condition") or {}
            charge = {**(condition.get("charge") or {}), "chargePlanList": plans}
            self.data = {**self.data, "condition": {**condition, "charge": charge}}
        self.async_update_listeners()

    async def async_wake_for_command(self) -> None:
        """Wake an S05 before a command that a sleeping car may not apply."""
        async with self._wake_lock:
            if self._last_wake_at is not None and time.monotonic() - self._last_wake_at < WAKE_COOLDOWN:
                return
            try:
                await self.client.mqtt_wake(self.vehicle_id)
            except (DeepalApiError, DeepalAuthError) as err:
                _LOGGER.debug("Deepal: waking the car before a command failed: %s", err)
                return
            self._last_wake_at = time.monotonic()

    async def _async_mqtt_condition_with_fallback(self) -> dict[str, Any]:
        """Read MQTT telemetry; if it fails, use the REST condition and back off.

        An account whose token the CA gateway rejects would otherwise get nothing
        and a rejected request every poll. Authentication errors are not swallowed.
        """
        now = time.monotonic()
        if now >= self._mqtt_next_attempt:
            try:
                condition = await self._async_read_mqtt()
            except (DeepalAuthError, DeepalRateLimitError):
                raise
            except DeepalApiError as err:
                self._mqtt_failures += 1
                self._mqtt_last_error = err
                if self._mqtt_no_answer:
                    # Most likely a sleeping car or a dropped connection, not a
                    # rejected account: don't back off further each time.
                    delay = MQTT_BACKOFF_BASE
                else:
                    delay = min(MQTT_BACKOFF_MAX, MQTT_BACKOFF_BASE * 2 ** (self._mqtt_failures - 1))
                self._mqtt_next_attempt = now + delay
                if self._mqtt_failures == 1:
                    _LOGGER.log(
                        logging.DEBUG if self._mqtt_no_answer else logging.WARNING,
                        "MQTT telemetry unavailable (%s); using the REST condition and retrying MQTT in %s s",
                        err,
                        delay,
                    )
            else:
                if self.mqtt_fallback_active:
                    _LOGGER.info("MQTT telemetry is working again")
                self._clear_mqtt_failures()
                return condition

        rest = await self._async_usable_rest_condition()
        if rest is not None:
            self.mqtt_fallback_active = True
            return _s05_rest_waiting_for_schedule(rest)
        raise self._mqtt_last_error or DeepalApiError("MQTT telemetry is unavailable")

    @property
    def _mqtt_no_answer(self) -> bool:
        """Whether the last MQTT failure was a timeout or a lost connection, not a refusal."""
        return isinstance(getattr(self._mqtt_last_error, "__cause__", None), OSError | EOFError)

    def _clear_mqtt_failures(self) -> None:
        self._mqtt_failures = 0
        self._mqtt_next_attempt = 0.0
        self._mqtt_last_error = None
        self.mqtt_fallback_active = False

    async def _async_read_mqtt(self) -> dict[str, Any]:
        """Read MQTT telemetry; if the gateway says the session is invalid, refresh it once and retry."""
        try:
            return await self.client.mqtt_condition(self.vehicle_id)
        except DeepalSessionInvalidated:
            if not await self._async_refresh_session_once():
                raise
            return await self.client.mqtt_condition(self.vehicle_id)

    async def _async_usable_rest_condition(self) -> dict[str, Any] | None:
        """Return the REST condition if it carries data (it may be partial), else None."""
        try:
            condition = await self.client.condition(self.vehicle_id)
        except DeepalAuthError:
            raise
        except DeepalApiError as err:
            _LOGGER.debug("REST condition fallback failed: %s", err)
            return None
        status = condition.get("vehicleStatus") if isinstance(condition, dict) else None
        if isinstance(status, dict) and any(value is not None for value in status.values()):
            return condition
        return None

    def _vehicle_from_list(self, vehicles: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Return the configured vehicle metadata from a vehicle list response."""
        return next((item for item in vehicles if str(item.get("carId")) == self.vehicle_id), None)

    @property
    def vehicle_uses_mqtt(self) -> bool:
        """Return whether the configured vehicle uses MQTT telemetry."""
        return vehicle_uses_mqtt((self.data or {}).get("vehicle") or {})

    @property
    def mqtt_commands_supported(self) -> bool:
        """Return whether MQTT remote commands are available for this vehicle."""
        return vehicle_supports_mqtt_commands((self.data or {}).get("vehicle") or {})

    @property
    def s05_charge_schedule_supported(self) -> bool:
        """Return whether the charge-schedule switch/time entities should exist.

        S05 with commands enabled. The electric S05's plan is edited in place;
        the plug-in hybrid's is replaced (see charge_schedule.py).
        """
        return bool(self.mqtt_commands_supported and self.client.commands_enabled)

    @property
    def s05_phev(self) -> bool:
        """Return whether this is a plug-in hybrid S05 that takes commands.

        Known once an MQTT message has carried the model code: SC6460AAAA7HEV,
        where the electric S05 is SC6464AAKBEV.
        """
        code = (self.client.last_mqtt_model_code or "").upper()
        return self.s05_charge_schedule_supported and "HEV" in code and "BEV" not in code

    def _should_wake(self, report_ts: int | None) -> bool:
        """Return whether a manual refresh should wake the car.

        Throttled: never within the cooldown of the last wake, and only when the
        last report is older than the stale threshold. A report with no real
        timestamp never triggers a wake.
        """
        if self._last_wake_at is not None and time.monotonic() - self._last_wake_at < WAKE_COOLDOWN:
            return False
        if report_ts is None:
            return False
        return time.time() - report_ts / 1000 > WAKE_STALE_AFTER

    async def async_refresh_vehicle(self) -> None:
        """Refresh vehicle data, waking an MQTT car first when its report is stale.

        Only for MQTT telemetry vehicles (S05). SDA (E07) telemetry is REST and
        needs no wake. The periodic poll never wakes the car; only this explicit
        refresh does, and at most once per cooldown.
        """
        self._forget_charge_plan()
        if (
            not self.vehicle_uses_mqtt
            # A car that just didn't answer may be asleep, so it can still be woken.
            or (self.mqtt_fallback_active and not self._mqtt_no_answer)
            or vehicle_uses_sda((self.data or {}).get("vehicle") or {})
        ):
            await self.async_request_refresh()
            return

        # REST, the fallback's source, can send the timestamp as text.
        previous = _as_int(((self.data or {}).get("condition") or {}).get("lastUpdatedAt"))
        if not self._should_wake(previous):
            await self.async_request_refresh()
            return

        async with self._wake_lock:
            if not self._should_wake(previous):
                await self.async_request_refresh()
                return
            try:
                await self.client.mqtt_wake(self.vehicle_id)
            except (DeepalApiError, DeepalAuthError) as err:
                _LOGGER.warning("Deepal wake request failed: %s", err)
                await self.async_request_refresh()
                return
            # Record the wake as soon as it is accepted, whether or not a
            # report arrives, so a silent car is not woken repeatedly.
            self._last_wake_at = time.monotonic()

            loop = asyncio.get_running_loop()
            deadline = loop.time() + WAKE_REPORT_TIMEOUT
            while loop.time() < deadline:
                await asyncio.sleep(WAKE_POLL_INTERVAL)
                try:
                    condition = await self.client.mqtt_condition(self.vehicle_id)
                except (DeepalApiError, DeepalAuthError) as err:
                    _LOGGER.debug("Deepal wake poll failed: %s", err)
                    continue
                report_ts = condition.get("lastUpdatedAt")
                if previous is None or (report_ts is not None and report_ts > previous):
                    self._clear_mqtt_failures()
                    self._async_set_condition(condition)
                    return
            await self.async_request_refresh()
            raise HomeAssistantError(
                "The vehicle did not report fresh data after the wake request; "
                "it may be offline or asleep"
            )

    async def _async_maybe_active_condition_refresh(self) -> None:
        """Periodically ask the car/cloud for fresh condition data."""
        if not self.client.commands_enabled:
            return
        if self.starting:
            # Home Assistant waits for the first poll, and this can take 30 s
            # when the car doesn't answer. Setup polls again once it is done.
            return

        loop = asyncio.get_running_loop()
        now = loop.time()
        # Worked out at each poll, so plugging in or driving off shortens the
        # wait straight away.
        interval = self._active_refresh_interval()
        if self._last_active_refresh_at is not None and now < self._last_active_refresh_at + interval:
            return
        if self._live_pushes_are_fresh():
            # The car is awake and pushing, so the data is already fresh; check
            # again at the next poll.
            return

        self._last_active_refresh_at = now
        try:
            await self.async_execute_command(
                lambda: self.client.control_condition_inquiry(vehicle_id=self.vehicle_id),
                is_done=lambda: True,  # fresh data is all it asks for
                raise_if_busy=False,
                timeout=30,
            )
        except (DeepalApiError, DeepalAuthError, HomeAssistantError) as err:
            _LOGGER.warning("Deepal active condition refresh failed: %s", err)

    def _active_refresh_interval(self) -> float:
        """Return the active refresh interval: longer while the S07 sleeps parked.

        Only with the live session running, which brings the data in as soon
        as the car is switched on or plugged in. Anything unknown keeps the
        configured interval. The parked interval is the user's, and 0 is never.
        """
        interval = float(self.entry.options.get(CONF_ACTIVE_REFRESH_INTERVAL, DEFAULT_ACTIVE_REFRESH_INTERVAL))
        if not self._live_session_running or not _parked_and_unplugged((self.data or {}).get("condition") or {}):
            return interval
        parked = float(self.entry.options.get(CONF_PARKED_REFRESH_MINUTES, DEFAULT_PARKED_REFRESH_MINUTES)) * 60
        return max(interval, parked) if parked else math.inf

    async def async_execute_command(
        self,
        send_command: Callable[[], Awaitable[str]],
        *,
        is_done: Callable[[], bool] | None = None,
        raise_if_busy: bool = True,
        timeout: float = 30,
        interval: float = 2,
    ) -> None:
        """Run one command. Commands queue and run one at a time.

        A background caller (``raise_if_busy=False``, the periodic condition
        refresh) skips instead of waiting when a command is running. User
        commands wait their turn; the queue is capped so a stuck car cannot pile
        up physical commands.
        """
        if not raise_if_busy and self._command_lock.locked():
            return
        if self._queued_commands >= MAX_QUEUED_COMMANDS:
            raise HomeAssistantError(
                "Too many Deepal commands are waiting for the vehicle; try again in a moment"
            )
        self._queued_commands += 1
        try:
            async with self._command_lock:
                await self._async_run_command(send_command, is_done=is_done, timeout=timeout, interval=interval)
        finally:
            self._queued_commands -= 1

    async def _async_run_command(
        self,
        send_command: Callable[[], Awaitable[str]],
        *,
        is_done: Callable[[], bool] | None,
        timeout: float,
        interval: float,
    ) -> None:
        """Send one command and wait for its result and the resulting vehicle data."""
        previous_last_updated = self._condition_last_updated()
        command_id = await send_command()
        if self.vehicle_uses_mqtt:
            # MQTT commands are acknowledged by the broker response, so
            # there is no HTTP command result to poll; just re-read state.
            self._forget_charge_plan()
            try:
                await self.async_request_refresh()
            except (DeepalApiError, UpdateFailed) as err:
                _LOGGER.warning(
                    "MQTT command %s was acknowledged but the follow-up state refresh failed: %s",
                    command_id,
                    err,
                )
            return
        await self.async_poll_command_update(
            command_id,
            previous_last_updated=previous_last_updated,
            is_done=is_done,
            timeout=timeout,
            interval=interval,
        )

    async def async_poll_command_update(
        self,
        command_id: str,
        *,
        previous_last_updated: str | None,
        is_done: Callable[[], bool] | None = None,
        timeout: float = 30,
        interval: float = 2,
    ) -> None:
        """Poll command result and condition until the cloud reports fresh data."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        condition_changed = False
        success_at: float | None = None

        while True:
            try:
                result = await self.client.control_result(vehicle_id=self.vehicle_id, command_id=command_id)
                condition = await self.client.condition(self.vehicle_id)
            except DeepalApiError as err:
                # The car already took the command (it has an id); a network
                # or server hiccup while checking on it is not a failure.
                # Keep checking until the deadline, then let the next poll
                # show the result.
                if not is_transient_error(err):
                    raise
                if loop.time() >= deadline:
                    _LOGGER.warning(
                        "Deepal command %s was sent, but its result couldn't be read (%s); "
                        "the next update will show it",
                        command_id,
                        err,
                    )
                    return
                _LOGGER.debug("Deepal command %s: result check failed (%s); retrying", command_id, err)
                await asyncio.sleep(interval)
                continue
            self._async_set_condition(condition)

            # Compare the merged data's stamp: on the S07 the one from before
            # the command can be a live push's, newer than REST's own, and an
            # old REST snapshot must not count as fresh data.
            condition_changed = self._is_newer_stamp(self._condition_last_updated(), previous_last_updated)
            result_code = result.get("resultCode")
            # Without a state to check (horn, lights, charge limit, schedule),
            # new data says nothing about the command: wait for its result.
            confirmed = is_done() if is_done is not None else result_code == 0
            if condition_changed and confirmed:
                return

            if result_code not in (None, -100, 0, 1015):
                raise HomeAssistantError(command_failure_message(result_code, result.get("errorMsg")))

            if result_code == 0 and success_at is None:
                success_at = loop.time()
            if success_at is not None and loop.time() - success_at >= COMMAND_SUCCESS_GRACE:
                await self._async_settle_after_success(command_id, is_done)
                return

            if loop.time() >= deadline:
                if not condition_changed:
                    _LOGGER.warning(
                        "Deepal command %s timed out before lastUpdatedAt changed from %s",
                        command_id,
                        previous_last_updated,
                    )
                return

            await asyncio.sleep(interval)

    async def _async_settle_after_success(
        self, command_id: str, is_done: Callable[[], bool] | None
    ) -> None:
        """The cloud reported success but the vehicle data has not caught up.

        Ask the car for fresh data once and read it. If the data still shows the
        old state, say so (a stale cloud snapshot or a command the car ignored
        both look like this) and stop waiting, so the next command is not held up.
        """
        try:
            await self.client.control_condition_inquiry(vehicle_id=self.vehicle_id)
            await asyncio.sleep(COMMAND_INQUIRY_WAIT)
            self._async_set_condition(await self.client.condition(self.vehicle_id))
        except (DeepalApiError, DeepalAuthError, HomeAssistantError) as err:
            _LOGGER.debug("Deepal condition inquiry after command %s failed: %s", command_id, err)
        if is_done is not None and not is_done():
            _LOGGER.warning(
                "Deepal command %s was accepted (result: success) but the vehicle data still shows the "
                "previous state; the change may not have been applied or the cloud data is stale",
                command_id,
            )

    def _async_set_condition(self, condition: dict[str, Any]) -> None:
        """Update coordinator data with a freshly fetched condition payload."""
        data = dict(self.data or {})
        if vehicle_uses_tlv(data.get("vehicle") or {}):
            # Same merge as the regular poll, so the active refresh and command
            # follow-ups don't drop the live S07 values every few minutes.
            condition = self._merge_live_into_rest(condition)
        else:
            self._add_cached_rest_values(condition)
        data["condition"] = self._finish_condition(condition, data.get("vehicle") or {})
        self.async_set_updated_data(data)

    @property
    def location_enabled(self) -> bool:
        """Return whether the Vehicle location option is on."""
        entry = getattr(self, "entry", None)
        return entry is None or location_enabled(entry.data | entry.options)

    def _without_location_if_off(self, condition: dict[str, Any]) -> dict[str, Any]:
        """Drop the position from the car's data while Vehicle location is off.

        Then no entity (the tracker, Raw condition data) holds a position.
        """
        if self.location_enabled or not isinstance(condition, dict):
            return condition
        stripped = {key: value for key, value in condition.items() if key != "locationGeo"}
        raw = stripped.get("rawMqtt")
        if isinstance(raw, dict) and _LOCATION_SIGNALS & raw.keys():
            stripped["rawMqtt"] = {key: value for key, value in raw.items() if key not in _LOCATION_SIGNALS}
        return stripped

    @staticmethod
    def _is_newer_stamp(current: str | None, previous: str | None) -> bool:
        """Whether the data's timestamp moved forward (any change, if they aren't numbers)."""
        if not current:
            return False
        now, before = _as_int(current), _as_int(previous)
        return current != previous if now is None or before is None else now > before

    def _condition_last_updated(self, condition: dict[str, Any] | None = None) -> str | None:
        """Return the condition last-updated marker as a stable string."""
        if condition is None:
            condition = (self.data or {}).get("condition") or {}
        value = condition.get("lastUpdatedAt")
        if value is None:
            value = (condition.get("vehicleStatus") or {}).get("lastUpdatedAt")
        return str(value) if value is not None else None

    def _record_refresh_failure(self, err: Exception) -> None:
        """Track and log failed API refreshes for rate-limit observation."""
        self.refresh_failure_count += 1
        self.last_refresh_failure = str(err)
        _LOGGER.warning(
            "Deepal refresh failed for vehicle %s; failure_count=%s; error=%s",
            self.vehicle_id,
            self.refresh_failure_count,
            err,
        )


#: The REST charge fields a live "nothing plugged in" replaces.
_UNPLUGGED_FIELDS = ("chargeConStatus", "dcChargeGunConnectStatus", "chargeStatus", "remainChargeTime")
#: What a live "both guns out" sets them to (see api._live_plug_state).
_UNPLUGGED_VALUES = dict(zip(_UNPLUGGED_FIELDS, (0, 0, 1, 0), strict=True))


def _s05_rest_waiting_for_schedule(condition: dict[str, Any]) -> dict[str, Any]:
    """Show an S05 waiting for its charge schedule as plugged in, not charging.

    The S05's REST data reports state 8 (AC cable in, waiting for the schedule)
    as its charge status, with a plug field that can't be trusted on the S05
    (Sunek0/ha-deepal-alternative v1.9.2-b8).
    """
    charge = condition.get("charge")
    if not isinstance(charge, dict) or _as_int(charge.get("chargeStatus")) != 8:
        return condition
    return {**condition, "charge": {**charge, "chargeStatus": 1, "chargeConStatus": 3, "dcChargeGunConnectStatus": 0}}


def _charge_fingerprint(charge: Any) -> tuple[Any, ...]:
    charge = charge if isinstance(charge, dict) else {}
    return tuple(charge.get(key) for key in _UNPLUGGED_FIELDS)


def _keep_precise_odometer(condition: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Keep the live odometer when REST only has the same reading rounded down.

    S07 REST reports the odometer in whole km (18333) while MQTT has a decimal
    (18333.3). Without this, every newer REST poll swaps the decimal for the
    whole number until the next push, so the sensor flaps between the two.
    """
    status = condition.get("vehicleStatus")
    live = (overlay.get("vehicleStatus") or {}).get("totalMileage")
    if not isinstance(status, dict) or isinstance(live, bool) or not isinstance(live, int | float):
        return condition
    rest = status.get("totalMileage")
    if isinstance(rest, bool) or not isinstance(rest, int | float):
        return condition
    if rest == int(live) and live != rest:
        return {**condition, "vehicleStatus": {**status, "totalMileage": live}}
    return condition


def _keep_precise_tyres(condition: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Keep each live tyre pressure when REST only has the same reading cut to whole kPa.

    An AU S07 sends 249.886 live and 249 over REST, so the sensors swapped
    between the two each time it woke and slept (seen 2026-12-25).
    """
    tyres, live_tyres = condition.get("tire"), overlay.get("tire")
    if not isinstance(tyres, dict) or not isinstance(live_tyres, dict):
        return condition
    kept = {}
    for wheel, tyre in tyres.items():
        live_tyre = live_tyres.get(wheel)
        if not isinstance(tyre, dict) or not isinstance(live_tyre, dict):
            continue
        rest, live = tyre.get("pressure"), live_tyre.get("pressure")
        if isinstance(rest, int | float) and isinstance(live, int | float) and rest != live and rest == int(live):
            kept[wheel] = {**tyre, "pressure": live}
    return {**condition, "tire": {**tyres, **kept}} if kept else condition
