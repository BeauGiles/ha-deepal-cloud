"""GPS device tracker for a Deepal vehicle.

Ported from danperks/ha-deepal. On the S05 (literal MQTT) ``locationGeo`` is
mapped from MQTT telemetry in ``api.py``'s ``_mqtt_condition_from_params``.
The S07 (TLV) REST condition carries its own top-level ``locationGeo`` block
with the same keys (confirmed on an Australian S07 with location sharing on).
Its live MQTT pushes carry ``lat``/``lng`` too, but those aren't mapped until
their encoding is checked against REST. The E07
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
    """Hold back a single reading that jumps further than the car could travel.

    On an AU S07 (2026-12-11) one kind of cloud report twice put the car about
    74 km away for one update: the latitude out by exactly 40 arc-minutes,
    the longitude right, and the next live push back where the car was. A
    reading that would mean more than ``MAX_PLAUSIBLE_KMH`` is held back;
    if the next one agrees with it, the move was real and it is accepted.
    """

    def __init__(self) -> None:
        self.accepted: tuple[float, float] | None = None
        self._accepted_at: float | None = None
        self._pending: tuple[float, float] | None = None
        self._last_key: tuple[Any, ...] | None = None

    def update(self, fix: tuple[float, float], gps_time: Any) -> tuple[float, float]:
        key = (*fix, gps_time)
        if key == self._last_key and self.accepted is not None:
            return self.accepted
        self._last_key = key
        at = _gps_seconds(gps_time)
        if at is None:
            at = time.time()
        if self.accepted is None or self._plausible(fix, at):
            self._accept(fix, at)
        elif self._pending is not None and _distance_km(fix, self._pending) <= SAME_PLACE_KM:
            self._accept(fix, at)  # two readings agree: the car really moved
        else:
            self._pending = fix
        return self.accepted

    def _plausible(self, fix: tuple[float, float], at: float) -> bool:
        distance = _distance_km(self.accepted, fix)
        if distance <= SAME_PLACE_KM:
            return True
        hours = max(at - (self._accepted_at or at), 0.0) / 3600
        return hours > 0 and distance / hours <= MAX_PLAUSIBLE_KMH

    def _accept(self, fix: tuple[float, float], at: float) -> None:
        self.accepted, self._accepted_at, self._pending = fix, at, None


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
        self._jumps = _JumpFilter()

    @property
    def source_type(self) -> SourceType:
        return SourceType.GPS

    def _fix(self) -> tuple[float | None, float | None]:
        lat, lng = _gps_coordinates(self.condition)
        if lat is None or lng is None:
            return None, None
        loc = self.condition.get("locationGeo") or {}
        return self._jumps.update((lat, lng), loc.get("gpsTime"))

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
