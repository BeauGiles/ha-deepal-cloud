"""Which controls a car has, from the feature list Deepal's own app uses.

The app reads ``function-config`` (``confList``) to decide which buttons to show.
Codes come in two spellings, for example ``#driverSeatHeat`` on some gateways and
``DriverSeatHeaterSW`` on others, with or without the leading ``#``, so they are
compared as upper-case letters and digits only. The mapping is ported from
RaiAnsar/my-deepal (MIT), ``service/src/capabilities.mjs``, and checked against
an AU S07's list (2026-12-16), which offers every control below.

An unknown list (the call failed or returned nothing) refuses nothing: every
control is created, as before this existed. A control the list does not offer is
still kept if it is already in the entity registry, so an upgrade never removes
an entity someone uses.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from typing import Any

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_NON_ALNUM = re.compile(r"[^A-Za-z0-9]")


def _norm(code: Any) -> str:
    return _NON_ALNUM.sub("", str(code)).upper()


def capabilities_from(codes: Any) -> dict[str, bool] | None:
    """Return the feature flags, or None when the list is unknown."""
    if not isinstance(codes, list) or not codes:
        return None
    normalized = [_norm(code) for code in codes]
    listed = set(normalized)

    def has(*names: str) -> bool:
        return any(_norm(name) in listed for name in names)

    def starts(*prefixes: str) -> bool:
        return any(code.startswith(_norm(prefix)) for prefix in prefixes for code in normalized)

    return {
        "climate": has("ACSW", "#acOpen"),
        "lock": has("DoorLock", "#lockControl"),
        "windows": has("WindowSW", "#windowControl"),
        "trunk": has("TrunkUnlock", "TrunkAutoSW", "#trunkControl"),
        "flash_horn": has("FlashHonk", "#findCar"),
        "driver_seat_heat": starts("DriverSeatHeater", "#driverSeatHeat"),
        "passenger_seat_heat": starts("FronSeatHeater", "#passengerSeatHeat"),
        "driver_seat_vent": starts("DriverSeatVentilator", "#driverSeatVent"),
        "passenger_seat_vent": starts("FronSeatVentilation", "#passengerSeatVent"),
        # my-deepal never saw this code; an AU S07 sends SteeringWheelSW and
        # #steeringWheelControl. Any entry naming the steering wheel counts.
        "steering_heat": any("STEER" in code for code in normalized),
        "charge_schedule": has("BatteryChargingPlan", "#chargingScheduleStartTime"),
        "charge_limit": has("BatteryMaxSoc", "#chargeSet"),
    }


async def async_load_feature_codes(coordinator: Any) -> list[Any] | None:
    """Read the car's feature list once (a cloud read; the car is not contacted)."""
    try:
        config = await coordinator.client.probe_function_config(coordinator.vehicle_id)
    except Exception as err:  # noqa: BLE001 - unknown list just means "offer everything"
        _LOGGER.debug("Feature list unavailable, offering every control: %s", err)
        return None
    codes = config.get("confList") if isinstance(config, dict) else None
    return codes if isinstance(codes, list) and codes else None


#: A known list is re-read daily; after a failed read, an hour later.
REFRESH_AFTER_S = 24 * 60 * 60
RETRY_AFTER_S = 60 * 60


async def async_refresh_feature_codes(coordinator: Any, now: float) -> None:
    """Re-read the feature list when due, keeping the last good list on failure.

    Controls are still only created when the integration loads, so a list that
    changes takes effect at the next reload; diagnostics see it straight away.
    """
    known = getattr(coordinator, "feature_codes", None) is not None
    last = getattr(coordinator, "feature_codes_read_at", None)
    if last is not None and now - last < (REFRESH_AFTER_S if known else RETRY_AFTER_S):
        return
    codes = await async_load_feature_codes(coordinator)
    coordinator.feature_codes_read_at = now
    if codes is not None:
        coordinator.feature_codes = codes


def controls_available(coordinator: Any) -> bool:
    """Whether the car's remote controls should exist.

    Only on an S07 or S05 with remote commands enabled, which needs the control
    PIN. The E07 has none.
    """
    return bool(
        coordinator.client.commands_enabled
        and (not coordinator.vehicle_uses_mqtt or coordinator.mqtt_commands_supported)
    )


#: Entities on the control platforms that send the car no signed command.
_NOT_CONTROLS = ("long_live_connection", "refresh", "sda_mqtt_listen")
#: Entities earlier versions created. Front boot was the rear boot, which Boot now
#: shows; the car refuses front defrost and doesn't answer the MQTT request.
_RETIRED = (
    ("binary_sensor", "front_trunk"),
    ("switch", "front_defrost_control"),
    ("button", "mqtt_request_test"),
)
_CONTROL_PLATFORMS = ("button", "lock", "number", "switch", "time")


def shows_charge_limit_number(coordinator: Any) -> bool:
    """Whether the car has the Charge limit number, which replaces the sensor."""
    return controls_available(coordinator) and not coordinator.vehicle_uses_mqtt


def async_remove_unused_entities(hass: Any, entry: Any, coordinator: Any) -> None:
    """Take out what turning remote commands on or off has left without an entity.

    That is every control while they are off, and the Charge limit sensor once
    the number replaces it. They would otherwise stay listed as unavailable.
    Retired entities go too (see _RETIRED).
    """
    controls = controls_available(coordinator)
    limit_sensor = f"{coordinator.vehicle_id}_charge_limit" if shows_charge_limit_number(coordinator) else None
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    gone = {(domain, f"{coordinator.vehicle_id}_{key}") for domain, key in _RETIRED}
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        unused_control = (
            not controls and item.domain in _CONTROL_PLATFORMS and not item.unique_id.endswith(_NOT_CONTROLS)
        )
        retired = (item.domain, item.unique_id) in gone
        if unused_control or retired or (item.domain == "sensor" and item.unique_id == limit_sensor):
            registry.async_remove(item.entity_id)


def offers(coordinator: Any, capability: str) -> bool:
    """Whether the car's feature list offers this control (True when unknown)."""
    caps = capabilities_from(getattr(coordinator, "feature_codes", None))
    return caps is None or caps.get(capability, True)


def filter_offered(hass: Any, coordinator: Any, platform: str, entities: Iterable[tuple[Any, str]]) -> list[Any]:
    """Keep each entity whose capability is offered, or that is already registered."""
    registry = None
    if hass is not None:
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
    kept = []
    for entity, capability in entities:
        unique_id = getattr(entity, "_attr_unique_id", None)
        if offers(coordinator, capability):
            kept.append(entity)
        elif registry is not None and unique_id and registry.async_get_entity_id(platform, DOMAIN, unique_id):
            kept.append(entity)
        else:
            _LOGGER.debug("Not creating %s: the car's feature list does not offer %s", unique_id, capability)
    return kept
