"""GPS device tracker for a Deepal vehicle.

Ported from danperks/ha-deepal. On the S05 (literal MQTT) ``locationGeo`` is
mapped from MQTT telemetry in ``api.py``'s ``_mqtt_condition_from_params``.
The S07 (TLV) REST condition carries its own top-level ``locationGeo`` block
with the same keys (confirmed on an Australian S07 with location sharing on).
Its live MQTT pushes carry the position in the same format, so with live MQTT
on they move the tracker between polls. The E07
(SDA-MQTT) condition has no location, so it gets no tracker.
"""

from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import _as_int
from .const import DOMAIN, vehicle_reports_location
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity


def _finite_float(value: Any) -> float | None:
    """Parse a finite float, rejecting blank, non-numeric, and non-finite values."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _gps_coordinates(condition: dict[str, Any]) -> tuple[float | None, float | None]:
    """Return lat/lng when locationGeo is a live fix.

    Return ``(None, None)`` only when location is missing, switched off, still on
    the ``2000-`` sentinel timestamp, not a finite coordinate pair, or both
    coordinates are exactly 0. A reported longitude of 0.0 with a real latitude
    is left as-is: the cloud lookup sometimes returns that and it is not a
    missing fix.
    """
    loc = condition.get("locationGeo") if isinstance(condition, dict) else None
    if not isinstance(loc, dict):
        return None, None
    if _as_int(loc.get("locationSwitch")) == 0:
        return None, None
    gps_time = loc.get("gpsTime")
    gps_text = "" if gps_time is None else str(gps_time).strip()
    if not gps_text or gps_text.startswith("2000-"):
        return None, None
    lat = _finite_float(loc.get("lat"))
    lng = _finite_float(loc.get("lng"))
    if lat is None or lng is None:
        return None, None
    if lat == 0.0 and lng == 0.0:
        return None, None
    return lat, lng


#: Faster than this between two readings is not a car moving, it's a bad fix.
MAX_PLAUSIBLE_KMH = 300.0
#: Readings this close count as the same place (GPS wander, the zone edge).
SAME_PLACE_KM = 1.0
#: The bad fix seen on an AU S07: latitude out by 40 arc-minutes, longitude right.
LATITUDE_SLIP_DEG = 40 / 60
#: How close a reading has to be to that slip to count as one (about 300 m).
SLIP_TOLERANCE_DEG = 0.003
#: A reading held back as a slip or as a parked car moving is only believed
#: once readings at that place span at least this much GPS time.
CONFIRM_SECONDS = 60.0


def _is_parked(condition: dict[str, Any]) -> bool | None:
    """True when the car is parked and off, False when it's on or in use, None if unknown.

    Same test as the coordinator's parked refresh: Vehicle status 2 (Parked)
    and power status 0 (off).
    """
    status = condition.get("vehicleStatus") if isinstance(condition, dict) else None
    if not isinstance(status, dict):
        return None
    car, power = _as_int(status.get("status")), _as_int(status.get("powerStatus"))
    if car is None and power is None:
        return None
    return car == 2 and power == 0


def _is_latitude_slip(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """True when b is a out by 40 arc-minutes of latitude with the longitude unchanged."""
    lat_off = abs(abs(a[0] - b[0]) - LATITUDE_SLIP_DEG)
    return lat_off <= SLIP_TOLERANCE_DEG and abs(a[1] - b[1]) <= SLIP_TOLERANCE_DEG


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance between two lat/lng pairs."""
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def _gps_seconds(value: Any) -> float | None:
    """Seconds since the epoch from a GPS time ("2026-12-11 03:29:32", or epoch s/ms)."""
    number = _finite_float(value)
    if number is not None:
        return number / 1000 if number > 1e11 else number
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip()).timestamp()
    except ValueError:
        return None


class _JumpFilter:
    """Hold back readings that jump further than the car could have gone.

    On an AU S07 (2026-12-11 and 12) one kind of report put the car about
    74 km away: the latitude out by exactly 40 arc-minutes, the longitude
    right, and a later reading back where the car was. It comes as the parked
    car wakes, about every 30 minutes, sometimes twice a few seconds apart.

    A reading is held back when it would mean more than ``MAX_PLAUSIBLE_KMH``.
    If the next reading agrees with it, the move was real and it is accepted.

    Two kinds are held back even after a long gap, because 74 km in the 30
    minutes the car slept looks like a normal speed: the 40 arc-minute slip,
    and any move of over ``SAME_PLACE_KM`` while the car has stayed parked and
    off since the last accepted reading. These need readings at the new place
    spanning ``CONFIRM_SECONDS``, or a reading that moves on from it at a
    possible speed (a drive the parked flag missed).
    """

    def __init__(self) -> None:
        self.accepted: tuple[float, float] | None = None
        self._accepted_at: float | None = None
        self._pending: tuple[float, float] | None = None
        self._pending_at: float | None = None
        self._pending_strict = False
        self._parked_since_accept = False
        self._last_key: tuple[Any, ...] | None = None

    def update(self, fix: tuple[float, float], gps_time: Any, parked: bool | None = None) -> tuple[float, float]:
        if parked is False:
            self._parked_since_accept = False  # switched on or driven since
        key = (*fix, gps_time)
        if key == self._last_key and self.accepted is not None:
            return self.accepted
        self._last_key = key
        at = _gps_seconds(gps_time)
        if at is None:
            at = time.time()
        if self.accepted is None:
            self._accept(fix, at, parked)
            return self.accepted
        strict = self._strict(fix, parked)
        if self._plausible(fix, at, strict):
            self._accept(fix, at, parked)
        elif self._confirms_pending(fix, at):
            self._accept(fix, at, parked)  # the car really moved
        else:
            if self._pending is None or _distance_km(fix, self._pending) > SAME_PLACE_KM:
                self._pending, self._pending_at = fix, at
            self._pending_strict = strict
        return self.accepted

    def _strict(self, fix: tuple[float, float], parked: bool | None) -> bool:
        """True when the move is the known slip, or a parked car moving."""
        if _distance_km(self.accepted, fix) <= SAME_PLACE_KM:
            return False
        if _is_latitude_slip(self.accepted, fix):
            return True
        return parked is True and self._parked_since_accept

    def _plausible(self, fix: tuple[float, float], at: float, strict: bool) -> bool:
        distance = _distance_km(self.accepted, fix)
        if distance <= SAME_PLACE_KM:
            return True
        if strict:
            return False
        hours = max(at - (self._accepted_at or at), 0.0) / 3600
        return hours > 0 and distance / hours <= MAX_PLAUSIBLE_KMH

    def _confirms_pending(self, fix: tuple[float, float], at: float) -> bool:
        if self._pending is None:
            return False
        distance = _distance_km(fix, self._pending)
        since = at - (self._pending_at or at)
        if distance <= SAME_PLACE_KM:
            return not self._pending_strict or since >= CONFIRM_SECONDS
        # Moving on from the held reading at a possible speed: a real drive.
        return self._pending_strict and since > 0 and distance / (since / 3600) <= MAX_PLAUSIBLE_KMH

    def _accept(self, fix: tuple[float, float], at: float, parked: bool | None) -> None:
        self.accepted, self._accepted_at = fix, at
        self._pending, self._pending_at, self._pending_strict = None, None, False
        self._parked_since_accept = parked is True


def shared_jump_filter(coordinator: DeepalDataUpdateCoordinator) -> _JumpFilter:
    """The car's one jump filter, so every entity that uses the position agrees on it."""
    jumps = getattr(coordinator, "location_jumps", None)
    if jumps is None:
        jumps = coordinator.location_jumps = _JumpFilter()
    return jumps


def filtered_fix(condition: dict[str, Any], jumps: _JumpFilter) -> tuple[float | None, float | None]:
    """The car's position with bad fixes held back, or (None, None)."""
    loc = condition.get("locationGeo") if isinstance(condition, dict) else None
    if isinstance(loc, dict) and _as_int(loc.get("locationSwitch")) == 0:
        return None, None  # location sharing switched off in the car
    lat, lng = _gps_coordinates(condition)
    if lat is None or lng is None:
        # The parked S07 often wakes with no fix yet (blank GPS time, no
        # satellites). Keep the last good position instead of going unknown.
        return jumps.accepted or (None, None)
    return jumps.update((lat, lng), loc.get("gpsTime"), _is_parked(condition))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    vehicle = (coordinator.data or {}).get("vehicle") or {}
    if not vehicle_reports_location(vehicle):
        return
    if not coordinator.location_enabled:
        # Vehicle location is off: remove the tracker rather than leave an
        # unavailable leftover. Turning the option on creates it again.
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id("device_tracker", DOMAIN, f"{coordinator.vehicle_id}_location")
        if entity_id:
            registry.async_remove(entity_id)
        return
    async_add_entities([DeepalLocationTracker(coordinator)])


class DeepalLocationTracker(DeepalEntity, TrackerEntity):
    """GPS tracker sourced from ``condition['locationGeo']``."""

    _attr_translation_key = "location"
    _attr_name = "Location"
    _attr_icon = "mdi:car"
    _attr_entity_category = None
    _attr_source_type = SourceType.GPS

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "location")
        self._jumps = shared_jump_filter(coordinator)

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    def _fix(self) -> tuple[float | None, float | None]:
        return filtered_fix(self.condition, self._jumps)

    @property
    def latitude(self) -> float | None:
        return self._fix()[0]

    @property
    def longitude(self) -> float | None:
        return self._fix()[1]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        loc = self.condition.get("locationGeo")
        if not isinstance(loc, dict):
            loc = {}
        gps_time = loc.get("gpsTime")
        return {
            "altitude": _finite_float(loc.get("alti")),
            "heading": _finite_float(loc.get("heading")),
            "satellites": _as_int(loc.get("satNum")),
            "gps_time": None if gps_time is None else str(gps_time),
            "location_switch": _as_int(loc.get("locationSwitch")) == 1,
        }
