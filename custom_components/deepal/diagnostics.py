"""Diagnostics download for the Changan Deepal Cloud integration.

Meant to make telemetry problems debuggable from Home Assistant alone: it
contains the vehicle's protocol detection, the mapped telemetry, the raw signals
the car reported and the ones no entity consumes yet. Credentials, the VIN,
licence plate and location-like values are redacted. The idea follows
Sunek0/ha-deepal-alternative (MIT).
"""

from __future__ import annotations

import asyncio
import math
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .api import (
    SDA_PROBE_PATHS,
    SDA_SHAPE_ONLY_PROBES,
    SDA_TRIMMED_PROBES,
    _redact_for_log,
    _redact_signals,
    shape_of,
    strip_url_queries,
    trim_lists,
    unmapped_signal_keys,
)
from .capabilities import capabilities_from
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CA_USER_ID,
    CONF_CAC_TOKEN,
    CONF_CAC_USER_ID,
    CONF_CONTROL_PIN,
    CONF_DEVICE_ID,
    CONF_PRIVATE_KEY,
    CONF_RC_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLE_ID,
    DOMAIN,
    live_mqtt_enabled,
    vehicle_supports_mqtt_commands,
    vehicle_uses_mqtt,
    vehicle_uses_sda,
    vehicle_uses_tlv,
)
from .device_tracker import _gps_seconds

TO_REDACT = {
    CONF_ACCESS_TOKEN,
    CONF_CAC_TOKEN,
    CONF_CAC_USER_ID,
    CONF_CA_USER_ID,
    CONF_CONTROL_PIN,
    CONF_DEVICE_ID,
    CONF_PRIVATE_KEY,
    CONF_RC_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLE_ID,
    "carId",
    "vin",
    "plateNumber",
    "imgUrl",
    "authId",
    "account",
}

#: How many endpoint probes run at the same time.
_PROBES_AT_ONCE = 4

# Large raw blobs are reported separately, not duplicated in the mapped view.
_RAW_KEYS = ("rawMqtt", "rawSda")


# Distances above this are reported only as "over", never as a number: a
# distance from a bogus point such as (0, 0) would otherwise hint at where
# the car is.
_LOCATION_CHECK_CAP_M = 50_000

# Ways a platform might encode a coordinate differently from REST degrees.
_LOCATION_CANDIDATES = {
    "as_is": (1, False),
    "divided_by_1e5": (1e5, False),
    "divided_by_1e6": (1e6, False),
    "divided_by_1e7": (1e7, False),
    "lat_lng_swapped": (1, True),
}


def _coordinate(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _decimals(value: Any) -> int | None:
    """Return how many decimal places a coordinate was sent with (format only, not the value)."""
    text = str(value) if isinstance(value, int | float | str) and not isinstance(value, bool) else None
    if text is None or _coordinate(text) is None:
        return None
    return len(text.split(".", 1)[1]) if "." in text else 0


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float | None:
    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90 and -180 <= lng1 <= 180 and -180 <= lng2 <= 180):
        return None
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(a)))


def _capped(distance: float | None) -> float | str | None:
    if distance is None:
        return None
    return round(distance, 1) if distance <= _LOCATION_CHECK_CAP_M else f"over {_LOCATION_CHECK_CAP_M // 1000} km"


def location_check(condition: dict[str, Any], rest: dict[str, Any] | None) -> dict[str, Any] | None:
    """Compare the S07's live MQTT position with its REST position, without revealing either.

    Reports only the distance between them (capped), the distance under a few
    common alternative encodings, the GPS time difference, and the format of
    each value (type and decimal places). If ``as_is`` is a few metres, the
    MQTT position uses the same format as REST and can be mapped as it is.

    ``rest`` is the position as REST sent it. The condition's own
    ``locationGeo`` won't do: live pushes are merged over it, so it would
    compare the live position with itself.
    """
    raw = condition.get("rawMqtt")
    if not isinstance(raw, dict) or not isinstance(rest, dict):
        return None
    mqtt_lat, mqtt_lng = raw.get("lat"), raw.get("lng")
    rest_lat, rest_lng = rest.get("lat"), rest.get("lng")
    report: dict[str, Any] = {
        "mqtt_format": {
            "type": type(mqtt_lat).__name__,
            "lat_decimals": _decimals(mqtt_lat),
            "lng_decimals": _decimals(mqtt_lng),
        },
        "rest_format": {
            "type": type(rest_lat).__name__,
            "lat_decimals": _decimals(rest_lat),
            "lng_decimals": _decimals(rest_lng),
        },
    }
    m_lat, m_lng, r_lat, r_lng = (_coordinate(v) for v in (mqtt_lat, mqtt_lng, rest_lat, rest_lng))
    if None in (m_lat, m_lng, r_lat, r_lng):
        report["result"] = "missing or non-numeric position"
        return report
    if m_lat == 0 and m_lng == 0:
        report["result"] = "mqtt position is 0,0 (no fix)"
        return report
    distances: dict[str, float | str | None] = {}
    for name, (scale, swapped) in _LOCATION_CANDIDATES.items():
        lat, lng = (m_lng, m_lat) if swapped else (m_lat, m_lng)
        distances[name] = _capped(_distance_m(lat / scale, lng / scale, r_lat, r_lng))
    report["distance_m"] = distances
    numeric = {name: d for name, d in distances.items() if isinstance(d, float)}
    report["closest"] = min(numeric, key=numeric.get) if numeric else None
    # The car sends GPS time as text ("2026-12-22 11:41:25"), or epoch s/ms.
    mqtt_time, rest_time = _gps_seconds(raw.get("gpsTime")), _gps_seconds(rest.get("gpsTime"))
    report["gps_time_difference_s"] = None if mqtt_time is None or rest_time is None else mqtt_time - rest_time
    report["location_switch"] = rest.get("locationSwitch")
    return report


async def _run_probes(client: Any, vehicle_id: str, *, source: str, vin: str | None = None) -> dict[str, Any]:
    """Run the read-only endpoint probes. Never raises; failures are reported as text.

    Also run for S05 (``source`` "mqtt"/"rest (mqtt fallback)"): these REST
    endpoints look account/vehicle-level, not tied to the live MQTT telemetry
    transport, but nobody has ever confirmed that on a real S05 - this is the
    only way to find out.
    """
    if source == "sda-rest":
        return await _run_sda_probes(client, vehicle_id)
    if source not in ("rest", "rest + live mqtt", "mqtt", "rest (mqtt fallback)"):
        return {"skipped": "only run for REST (S07), MQTT (S05) and SDA (E07) vehicles"}
    probes = {
        "function_config": lambda: client.probe_function_config(vehicle_id),
        "function_config_v2": lambda: client.probe_function_config(vehicle_id, v2=True),
        "app_func_config": lambda: client.probe_app_func_config(vehicle_id),
        "condition_v2": lambda: client.probe_condition_v2(vehicle_id),
        "departure_plans": lambda: client.probe_departure_plans(vehicle_id),
        "departure_plans_v2": lambda: client.probe_departure_plans_v2(vehicle_id),
        "ota_vota": lambda: client.probe_ota_vota(vin),
        "ota_check_latest_version": lambda: client.probe_ota_check_latest_version(vehicle_id),
        "charge_plans": lambda: client.probe_charge_plans(vehicle_id),
        "car_detail": lambda: client.probe_car_detail(vehicle_id),
        "car_vehicle_model": lambda: client.probe_car_vehicle_model(vehicle_id),
        "car_setting": lambda: client.probe_car_setting(vehicle_id),
        "shares_vehicle_permissions": lambda: client.probe_shares_vehicle_permissions(vehicle_id),
        "vot_tuid": lambda: client.probe_vot_tuid(vehicle_id),
        "health_check": lambda: client.probe_health_check(vehicle_id),
        "messages": lambda: client.probe_messages(),
        "vot_strategy_list": lambda: client.probe_vot_strategy_list(vehicle_id),
        "cloud_profile": lambda: client.probe_cloud_profile(vehicle_id),
        "ota_cmd_result": lambda: client.probe_ota_cmd_result(vin),
        "cma_app_reads": lambda: client.probe_cma_app_reads(vehicle_id),
    }
    if source in ("mqtt", "rest (mqtt fallback)"):
        # The coordinator skips OTA for MQTT cars (S05); these are the two
        # REST reads behind the S07's OTA status sensor and software version.
        # Whether they answer for an S05 is unknown until a download shows it.
        probes["ota_upgrade_status"] = lambda: client.ota_status(vehicle_id)
        probes["ota_current_version"] = lambda: client.ota_current_version(vehicle_id)
    # A few at a time, so the download does not wait for each one in turn.
    slots = asyncio.Semaphore(_PROBES_AT_ONCE)

    async def _run(call: Any) -> dict[str, Any]:
        async with slots:
            try:
                return {"ok": True, "data": await call()}
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                return {"ok": False, "error": f"{type(err).__name__}: {err}"}

    return dict(zip(probes, await asyncio.gather(*(_run(call) for call in probes.values())), strict=True))


async def _run_sda_probes(client: Any, vehicle_id: str) -> dict[str, Any]:
    """E07 probes. Some report structure only, as their values may be sensitive."""
    results: dict[str, Any] = {}
    for name, path in SDA_PROBE_PATHS.items():
        try:
            data = await client.probe_sda(vehicle_id, path)
            if name in SDA_SHAPE_ONLY_PROBES:
                data = shape_of(data)
            else:
                data = strip_url_queries(data)
                if name in SDA_TRIMMED_PROBES:
                    data = trim_lists(data)
            results[name] = {"ok": True, "shape_only": name in SDA_SHAPE_ONLY_PROBES, "data": data}
        except Exception as err:  # noqa: BLE001 - diagnostics must never fail
            results[name] = {"ok": False, "error": f"{type(err).__name__}: {err}"}
    try:
        results["cma_app_reads"] = {"ok": True, "data": await client.probe_cma_app_reads(vehicle_id)}
    except Exception as err:  # noqa: BLE001 - diagnostics must never fail
        results["cma_app_reads"] = {"ok": False, "error": f"{type(err).__name__}: {err}"}
    return results


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    client = coordinator.client
    data = coordinator.data or {}
    vehicle = data.get("vehicle") or {}
    condition = data.get("condition") or {}
    integration = await async_get_integration(hass, DOMAIN)

    raw_sda = condition.get("rawSda")
    raw_mqtt = condition.get("rawMqtt")
    if vehicle_uses_sda(vehicle):
        source = "sda-rest"
    elif vehicle_uses_mqtt(vehicle):
        source = "rest (mqtt fallback)" if coordinator.mqtt_fallback_active else "mqtt"
    elif vehicle_uses_tlv(vehicle) and isinstance(raw_mqtt, dict):
        source = "rest + live mqtt"
    else:
        source = "rest"

    report: dict[str, Any] = {
        "integration_version": str(integration.version),
        "vehicle": vehicle,
        "detection": {
            "protocol_type": vehicle.get("protocolType"),
            "condition_source": source,
            "uses_mqtt": vehicle_uses_mqtt(vehicle),
            "uses_sda": vehicle_uses_sda(vehicle),
            "uses_tlv": vehicle_uses_tlv(vehicle),
            "mqtt_commands_supported": vehicle_supports_mqtt_commands(vehicle),
            "commands_enabled": client.commands_enabled,
            "country": client.country,
            "base_url": client.base_url,
            "sda_base_url": client.sda_base_url,
            "ca_base_url": getattr(client, "ca_base_url", None),
            "gateway_prefix": client.gateway_prefix,
            # Model code from the MQTT message envelope (diagnostic only). Tells an
            # S05 EV (...BEV) from a PHEV (...HEV); None if the car sends none.
            "mqtt_model_code": getattr(client, "last_mqtt_model_code", None),
        },
        # Replaces a separate probe: whether the opt-in live MQTT session
        # reached a broker, how many pushes arrived and the last error.
        "live_mqtt": {
            "enabled": live_mqtt_enabled(entry.data | entry.options, (data or {}).get("vehicle")),
            **(getattr(coordinator, "live_mqtt_status", None) or {}),
        },
        # The car's app feature list and which controls it offers (capabilities.py).
        # offered is None when the list is unknown: every control is then created.
        "feature_list": {
            "codes": getattr(coordinator, "feature_codes", None),
            "read_at": getattr(coordinator, "feature_codes_read_at", None),
            "offered": capabilities_from(getattr(coordinator, "feature_codes", None)),
        },
        # Last press of the S07 "Test MQTT condition request" button, if any.
        "mqtt_request_test": getattr(client, "last_mqtt_request_test", None),
        # Last press of the E07 "Test MQTT listen" button, if any.
        "sda_mqtt_probe": getattr(client, "last_sda_mqtt_probe", None),
        "refresh": {
            "last_update_success": coordinator.last_update_success,
            "failure_count": coordinator.refresh_failure_count,
            "last_failure": coordinator.last_refresh_failure,
            "update_interval": str(coordinator.update_interval),
            "mqtt_fallback_active": coordinator.mqtt_fallback_active,
            "mqtt_failures": coordinator._mqtt_failures,
            "mqtt_last_error": str(coordinator._mqtt_last_error) if coordinator._mqtt_last_error else None,
        },
        "config_entry_data": dict(entry.data),
        "config_entry_options": dict(entry.options),
        "mapped_telemetry": {k: v for k, v in condition.items() if k not in _RAW_KEYS},
        "raw_sda": _redact_signals(raw_sda),
        "raw_mqtt": _redact_signals(raw_mqtt),
        # Named without "key": the generic log redaction hides keys containing it.
        "unmapped_signals": (
            unmapped_signal_keys(raw_sda, sda=True)
            if isinstance(raw_sda, dict)
            else unmapped_signal_keys(raw_mqtt, sda=False, tlv=vehicle_uses_tlv(vehicle))
            if isinstance(raw_mqtt, dict)
            else None
        ),
        # S07 only: how far the live MQTT position is from the REST one,
        # without either position (see location_check).
        "location_check": location_check(condition, coordinator.rest_location) if vehicle_uses_tlv(vehicle) else None,
        "mqtt_topics": client.last_mqtt_topics,
        # Recent REST/MQTT exchanges, already redacted when captured. Only
        # filled while "Enable redacted API logging" is on.
        "api_capture": {
            "enabled": bool(getattr(client, "enable_api_logging", False)),
            "records": list(getattr(client, "api_capture", None) or []),
        },
        "ota": data.get("ota"),
        "firmware_version": data.get("firmware_version"),
        # Read-only calls to endpoints the official app has but this integration
        # does not use yet. Reported only, to learn what real cars return.
        "endpoint_probes": (
            await _run_probes(client, coordinator.vehicle_id, source=source, vin=vehicle.get("vin"))
            if hasattr(client, "probe_function_config") or hasattr(client, "probe_sda")
            else None
        ),
    }
    # Key-based log redaction for everything except the raw signal dumps (which
    # get exact-key redaction only, above), then the explicit config keys.
    # The capture's signal dumps were redacted on the way in with the same
    # exact-key rules, so they skip the key-based pass too.
    raw = {name: report.pop(name) for name in ("raw_sda", "raw_mqtt", "api_capture")}
    redacted = async_redact_data(_redact_for_log(report), TO_REDACT)
    # Exact-key config redaction (carId, plate, image URL...) still applies to
    # the capture; it can't hide a signal name the way the substring rules can.
    raw["api_capture"] = async_redact_data(raw["api_capture"], TO_REDACT)
    redacted.update(raw)
    return redacted
