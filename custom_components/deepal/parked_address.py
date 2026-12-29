"""Parked address: the zone or street address where the car was last parked.

Off unless the user turns on Look up parked address, because a lookup sends the
parked position to OpenStreetMap's Nominatim service. Nothing is sent while the
car is on, or when it is parked inside a Home Assistant zone. The address format
is the one used by BeauGiles/ha-polestar-c3 and BeauGiles/ha-volvo-c3.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

import aiohttp
from homeassistant.components import zone
from homeassistant.components.sensor import SensorEntity
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from .api import _as_int
from .coordinator import DeepalDataUpdateCoordinator
from .device_tracker import _distance_km, _finite_float, _is_latitude_slip, filtered_fix, shared_jump_filter
from .entity import DeepalEntity

_LOGGER = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
#: Nominatim asks applications to identify themselves. Nothing about the user or car.
USER_AGENT = "deepal-ha-integration/1.0"
LOOKUP_TIMEOUT = 15
#: Shortest gap between two lookups, and the wait after a failed one.
LOOKUP_GAP = 60
RETRY_AFTER_FAILURE = 300
#: Parked readings this close to the last looked-up spot are GPS wander, not a move.
SAME_SPOT_KM = 0.03
#: An odometer this much higher (km) means a drive: more than the step between
#: REST's whole kilometres and live's decimals.
DROVE_KM = 1.0
#: More than a last reading can arrive late after parking (km).
MISSED_DRIVE_KM = 2.0
#: Home Assistant's limit for a state.
MAX_STATE_LENGTH = 255


def is_switched_off(condition: dict[str, Any]) -> bool:
    """True when the car is parked and off.

    The S05 never reports Vehicle status, so its power status alone decides.
    """
    status = condition.get("vehicleStatus") if isinstance(condition, dict) else None
    if not isinstance(status, dict):
        return False
    return _as_int(status.get("powerStatus")) == 0 and _as_int(status.get("status")) in (None, 2)


class ParkedTimer:
    """When the car was switched off after its last drive.

    Switching it on without driving, or remote climate, isn't a new stop. The
    time is unknown while driving, and when Home Assistant missed the parking.
    """

    def __init__(self) -> None:
        self.since: datetime | None = None
        self._driving = False
        self._odometer: float | None = None
        #: Restored while driving and not seen since: the car may have parked meanwhile.
        self._unsure = False

    def update(self, condition: dict[str, Any], now: datetime) -> None:
        status = condition.get("vehicleStatus") if isinstance(condition, dict) else None
        if not isinstance(status, dict):
            return
        odometer = _finite_float(status.get("totalMileage"))
        gained = odometer - self._odometer if odometer is not None and self._odometer is not None else 0.0
        if is_switched_off(condition):
            if self._driving:
                self.since = None if self._unsure else now
            elif gained >= MISSED_DRIVE_KM:
                self.since = None
            self._driving = self._unsure = False
            if odometer is not None:
                self._odometer = odometer
            return
        speed = _finite_float(status.get("speed")) or 0.0
        if self._driving or _as_int(status.get("status")) == 1 or speed > 0 or gained >= DROVE_KM:
            self.since, self._driving = None, True
            if _as_int(status.get("powerStatus")) is not None:
                self._unsure = False

    def as_dict(self) -> dict[str, Any]:
        since = self.since.isoformat() if self.since else None
        return {"since": since, "driving": self._driving, "odometer": self._odometer}

    def restore(self, saved: Any) -> None:
        if not isinstance(saved, dict):
            return
        try:
            self.since = datetime.fromisoformat(saved["since"])
        except (KeyError, TypeError, ValueError):
            self.since = None
        self._driving = self._unsure = saved.get("driving") is True
        self._odometer = _finite_float(saved.get("odometer"))


def pretty_address(reply: Any) -> tuple[str | None, dict[str, Any]]:
    """Return (short address, its parts) from a Nominatim reverse reply."""
    reply = reply if isinstance(reply, dict) else {}
    found = reply.get("address")
    addr = found if isinstance(found, dict) else {}

    def first(*keys: str) -> str | None:
        return next((str(addr[key]) for key in keys if addr.get(key)), None)

    house_number = first("house_number")
    road = first("road", "pedestrian", "footway")
    suburb = first("suburb", "neighbourhood", "city_district")
    city = first("city", "town", "village")
    postcode = first("postcode")
    if road:
        place = f"{house_number} {road}" if house_number else road
    else:
        place = first("shop", "amenity", "building")
    parts = [place, suburb, city if city != suburb else None, postcode]
    text = ", ".join(part for part in parts if part) or reply.get("display_name")
    if not text:
        return None, {}
    details = {
        "house_number": house_number,
        "road": road,
        "suburb": suburb,
        "city": city,
        "postcode": postcode,
        "country": first("country"),
    }
    return str(text)[:MAX_STATE_LENGTH], details


class DeepalParkedAddressSensor(DeepalEntity, SensorEntity, RestoreEntity):
    """Where the car was last parked. Keeps its value during a drive and a restart."""

    _attr_translation_key = "parked_address"
    _attr_name = "Parked address"
    _attr_attribution = "Addresses © OpenStreetMap contributors"

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "parked_address")
        self._address: str | None = None
        self._details: dict[str, Any] = {}
        #: Where the current value is for. Saved for restarts, never shown.
        self._position: tuple[float, float] | None = None
        self._parked = ParkedTimer()
        self._next_lookup = 0.0
        self._looking_up = False

    @property
    def native_value(self) -> str | None:
        return self._address

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {**self._details, "parked_since": self._parked.since}

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        lat, lng = self._position or (None, None)
        return RestoredExtraData(
            {
                "address": self._address,
                "details": self._details,
                "lat": lat,
                "lng": lng,
                "parked": self._parked.as_dict(),
            }
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        saved = await self.async_get_last_extra_data()
        if saved is not None:
            self._restore(saved.as_dict())
        self._check_position()

    def _restore(self, saved: dict[str, Any]) -> None:
        self._parked.restore(saved.get("parked"))
        lat, lng = _finite_float(saved.get("lat")), _finite_float(saved.get("lng"))
        if lat is None or lng is None:
            return
        self._position = (lat, lng)
        self._address = saved.get("address")
        self._details = saved.get("details") or {}

    @callback
    def _handle_coordinator_update(self) -> None:
        self._check_position()
        super()._handle_coordinator_update()

    @callback
    def _check_position(self) -> None:
        """Name the zone the parked car is in, or start a lookup when it's somewhere new."""
        self._parked.update(self.condition, datetime.now(UTC).replace(microsecond=0))
        # Read even while driving: the filter has to see the drive, or it takes
        # the next parking spot for a jump (the tracker may be disabled).
        lat, lng = filtered_fix(self.condition, shared_jump_filter(self.coordinator))
        if lat is None or lng is None or not is_switched_off(self.condition):
            return
        fix = (lat, lng)
        if self._position is not None and _is_latitude_slip(self._position, fix):
            return  # the S07's bad fix, as the first reading after a restart
        active = zone.async_active_zone(self.hass, lat, lng)
        if active is not None:
            self._position, self._address, self._details = fix, active.name, {"zone": active.name}
            return
        if (
            self._position is not None
            and "zone" not in self._details
            and _distance_km(self._position, fix) <= SAME_SPOT_KM
        ):
            return
        if self._looking_up or time.monotonic() < self._next_lookup:
            return
        self._looking_up = True
        self.coordinator.entry.async_create_background_task(self.hass, self._look_up(fix), "deepal parked address")

    async def _look_up(self, fix: tuple[float, float]) -> None:
        """Ask Nominatim for the address. A failed lookup shows unknown, not the last place."""
        try:
            reply = await self._fetch(fix)
        finally:
            self._looking_up = False
        self._next_lookup = time.monotonic() + (RETRY_AFTER_FAILURE if reply is None else LOOKUP_GAP)
        self._address, self._details = pretty_address(reply)
        self._position = None if reply is None else fix
        self.async_write_ha_state()

    async def _fetch(self, fix: tuple[float, float]) -> dict[str, Any] | None:
        params = {
            "format": "jsonv2",
            "lat": f"{fix[0]:.6f}",
            "lon": f"{fix[1]:.6f}",
            "zoom": "18",
            "addressdetails": "1",
        }
        try:
            async with async_get_clientsession(self.hass).get(
                NOMINATIM_URL,
                params=params,
                headers={"User-Agent": USER_AGENT},
                timeout=aiohttp.ClientTimeout(total=LOOKUP_TIMEOUT),
            ) as response:
                if response.status != 200:
                    _LOGGER.debug("Parked address lookup failed: HTTP %s", response.status)
                    return None
                reply = await response.json()
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # Only the type: the message can hold the URL, and so the position.
            _LOGGER.debug("Parked address lookup failed: %s", type(err).__name__)
            return None
        return reply if isinstance(reply, dict) else None
