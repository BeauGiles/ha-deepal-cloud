"""Read-only checks of Deepal endpoints, for the diagnostics download.

They ask the cloud what a car offers; none of them controls the car.
"""

from __future__ import annotations

import asyncio
import json
import re
import ssl
import struct
import time
from datetime import UTC, datetime
from typing import Any

from .const import REDACTED, VOTA_READS
from .errors import DeepalApiError
from .mqtt_packets import (
    _MQTT_PING_INTERVAL_SECONDS,
    _mqtt_connect_packet,
    _mqtt_read_packet,
    _mqtt_subscribe_packet,
    _MqttPacketReader,
)

# --- E07 (SDA) listen-only MQTT probe -------------------------------------
# The E07's broker settings come from ``car-ctrl/get-mqtt-server-config`` and
# its message frame is unknown, so these helpers search the config by key name
# and summarise messages by structure only. Nothing here publishes.

#: Header fields the E07 app's message header is known to carry.
SDA_MQTT_HEADER_FIELDS = ("requestID", "productKey", "serviceKey", "methodType", "encryptFlag", "timestamp")
#: Header fields whose values are safe to keep (they name a type, not a car).
_SDA_MQTT_KEEP_VALUES = frozenset({"serviceKey", "methodType", "encryptFlag"})
SDA_MQTT_PROBE_SECONDS = 120
SDA_MQTT_PROBE_MAX_MESSAGES = 100
_ID_SEGMENT = re.compile(r"^(?:[0-9A-Fa-f-]{16,}|[0-9]{8,}|[A-HJ-NPR-Z0-9]{17})$")
_BROKER_URL = re.compile(r"^(ssl|tcp|mqtts?|wss?)://([^:/]+)(?::(\d+))?", re.IGNORECASE)


def _redact_any_topic(topic: str) -> str:
    """Hide every topic segment that looks like a device, car or user id."""
    return "/".join(REDACTED if _ID_SEGMENT.match(part) else part for part in str(topic).split("/"))


def _walk_items(value: Any, path: str = ""):
    """Yield (path, key, value) for every key in nested dicts and lists."""
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{path}.{key}" if path else str(key)
            yield here, str(key), item
            yield from _walk_items(item, here)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk_items(item, f"{path}[{index}]")


def sda_mqtt_settings(config: Any) -> dict[str, Any]:
    """Pick broker settings out of an E07 MQTT server config of unknown shape.

    Returns host, port, scheme, topics and any client id, username or password
    found, plus ``found``: the path each came from, so the probe can report
    where the settings live without reporting their values.
    """
    out: dict[str, Any] = {"host": None, "port": None, "scheme": None, "topics": [], "found": {}}
    for path, key, value in _walk_items(config):
        low = key.lower()
        if isinstance(value, str) and out["host"] is None:
            match = _BROKER_URL.match(value.strip())
            if match:
                out["scheme"] = match.group(1).lower()
                out["host"] = match.group(2)
                if match.group(3):
                    out["port"] = int(match.group(3))
                out["found"]["broker"] = path
                continue
            if low in ("host", "brokerhost", "serverhost", "broker", "brokeraddress"):
                out["host"] = value.strip()
                out["found"]["broker"] = path
                continue
        if "port" in low and out["port"] is None:
            try:
                out["port"] = int(value)
                out["found"]["port"] = path
            except (TypeError, ValueError):
                pass
            continue
        if "topic" in low:
            values = value if isinstance(value, list) else [value]
            topics = [str(item) for item in values if isinstance(item, str) and "/" in item]
            if topics:
                out["topics"].extend(topics)
                out["found"].setdefault("topics", []).append(path)
            continue
        for name, keys in (
            ("client_id", ("clientid",)),
            ("username", ("username", "user")),
            ("password", ("password", "pwd", "passwd")),
        ):
            if low in keys and isinstance(value, str | int) and name not in out:
                out[name] = str(value)
                out["found"][name] = path
    out["topics"] = sorted(set(out["topics"]))
    return out


def summarise_sda_mqtt_message(topic: str, raw: bytes) -> dict[str, Any]:
    """Describe one E07 MQTT message by structure: no values but a few type names."""
    summary: dict[str, Any] = {"topic": _redact_any_topic(topic), "bytes": len(raw)}
    try:
        payload = json.loads(raw.decode())
    except (UnicodeDecodeError, ValueError):
        summary["json"] = False
        return summary
    summary["json"] = True
    if not isinstance(payload, dict):
        summary["type"] = type(payload).__name__
        return summary
    summary["keys"] = sorted(str(key) for key in payload)[:80]
    header: dict[str, Any] = {}
    for _path, key, value in _walk_items(payload):
        if key in SDA_MQTT_HEADER_FIELDS and key not in header:
            keep = key in _SDA_MQTT_KEEP_VALUES and isinstance(value, str | int | bool)
            header[key] = value if keep else type(value).__name__
    if header:
        summary["header"] = header
    nested = {
        str(key): sorted(str(inner) for inner in value)[:80]
        for key, value in payload.items()
        if isinstance(value, dict)
    }
    if nested:
        summary["nested_keys"] = nested
    return summary


def _probe_ids(vehicle_id: str) -> dict[str, str]:
    """The car ID under both names, for REST probes that failed with ``vehicleId`` alone."""
    return {"vehicleId": vehicle_id, "carId": vehicle_id}


def _strategy_codes(answer: Any, *, limit: int = 5) -> list[str]:
    """Collect distinct ``strategyCode`` values found anywhere in a strategy-list answer.

    The list answer's shape is unknown (every attempt errored before), so this
    walks the whole structure for ``strategyCode`` values to feed to getStrategy.
    """
    found: list[str] = []

    def walk(node: Any) -> None:
        if len(found) >= limit:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "strategyCode" and isinstance(value, (str, int)) and str(value) not in found:
                    found.append(str(value))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(answer)
    return found[:limit]


# E07 endpoints found in the official app (v1.12.0) and only probed, never used.
SDA_PROBE_PATHS = {
    "function_list": "/app-apigw/sda-app-control/api/v1/sda-app/app-func/get-function",
    "last_event": "/app-apigw/sda-app-control/api/v1/sda-app/car-event/last",
    "mqtt_server_config": "/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/get-mqtt-server-config",
    # The app's firmware-upgrade screen (car-info-api); the E07 has no OTA status today.
    "ota_task": "/app-apigw/car-info-api/api/v1/sda-app/ota/get-task",
    "ota_progress": "/app-apigw/car-info-api/api/v1/sda-app/ota/get-progress",
    "ota_history": "/app-apigw/car-info-api/api/v1/sda-app/ota/get-upgrade-history",
    "ota_resource_list": "/app-apigw/content-center-api/api/v1/sda-app/res/ota/list",
    # The E07 currently has no charge-schedule visibility at all - these look
    # like the equivalent of the S07's chargePlanList/charge-plan endpoints.
    "vin_charge_list": "/app-apigw/car-info-api/api/v1/sda-app/vin-charge/list",
    "vin_charge_status": "/app-apigw/car-info-api/api/v1/sda-app/vin-charge/status",
    "my_car_list": "/app-apigw/car-info-api/api/v1/sda-app/car/my-car-list",
    "my_device_list": "/app-apigw/car-info-api/api/v1/sda-app/car/my-device-list",
    "car_auth_list": "/app-apigw/car-permission-api/api/v1/sda-app/car-auth/get-car-auth-list",
    "pin_status": "/app-apigw/car-permission-api/api/v1/sda-app/pin/get-pin-status",
    # A second condition source the app lists; what it returns is unknown.
    "condition_latest": "/app-apigw/vot-vrtm-car-condition/api/car/condition/latest/get",
    # New in the overseas 2.0 app (Kotlin rewrite). Read-only; see
    # docs/sda-app-findings.md. Whether a given cluster/account exposes these is
    # unknown until a real E07 download returns something.
    "car_online_status": "/app-apigw/sda-app-control/api/v1/sda-app/car-online/car-status",
    "condition_v2": "/app-apigw/sda-app-control/api/v2/sda-app/car-ctrl/getCarConditionByCarId",
    "ota_task_new": "/app-apigw/car-info-api/api/v1/sda-app/ota/get-ota-task",
    "parking_photo": "/app-apigw/car-info-api/api/v1/sda-app/parking-number/find-photo",
    "car_profile": "/app-apigw/cloudsetting-nebula/api/v1/userCarConf/getProfile",
}
# Probes whose values could hold credentials or location: report structure only.
SDA_SHAPE_ONLY_PROBES = frozenset(
    {
        "last_event",
        "mqtt_server_config",
        "my_car_list",
        "my_device_list",
        "car_auth_list",
        "condition_latest",
        # May carry a parking-space photo URL / personal car settings: report
        # structure only.
        "parking_photo",
        "car_profile",
    }
)
# Probes that can return a long history: keep the first few entries only.
SDA_TRIMMED_PROBES = frozenset({"ota_history"})


def trim_lists(value: Any, limit: int = 5) -> Any:
    """Return ``value`` with every list cut to ``limit`` entries and a note on the rest."""
    if isinstance(value, dict):
        return {key: trim_lists(item, limit) for key, item in value.items()}
    if isinstance(value, list):
        kept = [trim_lists(item, limit) for item in value[:limit]]
        if len(value) > limit:
            kept.append(f"... {len(value) - limit} more not shown")
        return kept
    return value


def strip_url_queries(value: Any) -> Any:
    """Return ``value`` with the query string and fragment removed from every URL string.

    Signed download links carry their credentials in the query.
    """
    if isinstance(value, dict):
        return {key: strip_url_queries(item) for key, item in value.items()}
    if isinstance(value, list):
        return [strip_url_queries(item) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value.split("?", 1)[0].split("#", 1)[0]
    return value


def _scrub_value(value: Any, secrets: Any) -> Any:
    """Return ``value`` with every string found in ``secrets`` replaced by ``[redacted]``."""
    if isinstance(value, dict):
        return {key: _scrub_value(item, secrets) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub_value(item, secrets) for item in value]
    if isinstance(value, str) and value in secrets:
        return "[redacted]"
    return value


def _vot_condition_summary(answer: Any) -> Any:
    """Reduce a VOT ``condition/latest/get`` answer to its timestamp and signal names.

    Expected shape (from the 2.0 app's ``CarConditionHttpData``):
    ``basicCarCondition``, ``latestTimeIso`` and ``serviceConditionList`` of
    ``{serviceName, serviceDetailList: [{attrName, attrCode, realTimeCarCondition}]}``.
    Values are dropped: the list can hold location. Anything else is reported
    by shape only.
    """
    if not isinstance(answer, dict) or not isinstance(answer.get("serviceConditionList"), list):
        return {"shape": shape_of(answer)}
    services: dict[str, list[Any]] = {}
    for index, service in enumerate(answer["serviceConditionList"]):
        if not isinstance(service, dict):
            continue
        name = service.get("serviceName") or service.get("serviceCode") or f"service_{index}"
        details = service.get("serviceDetailList") or []
        services[str(name)] = sorted(
            {str(item.get("attrCode")) for item in details if isinstance(item, dict) and item.get("attrCode")}
        )
    return {
        "latestTimeIso": answer.get("latestTimeIso"),
        "basic_keys": sorted(answer["basicCarCondition"]) if isinstance(answer.get("basicCarCondition"), dict) else None,
        "services": services,
    }


def shape_of(value: Any) -> Any:
    """Return ``value`` with every leaf replaced by its type name (no values)."""
    if isinstance(value, dict):
        return {key: shape_of(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape_of(value[0])] if value else []
    return type(value).__name__


class DiagnosticProbes:
    """The checks, mixed into DeepalClient, which makes the requests."""

    async def probe_function_config(self, vehicle_id: str, *, v2: bool = False) -> Any:
        """Read-only probe of the app's per-vehicle feature list (diagnostics only).

        The official app (v1.12.0) calls ``vehicle/function-config`` and a ``/v2``
        variant, which list the functions a car supports. Confirmed on an S07:
        v1 takes ``{"vehicleId"}`` and returns the feature codes under ``confList``;
        v2 is a 404. The result is reported in the diagnostics download, and
        ``capabilities.py`` uses it to leave out controls a car doesn't have.
        """
        path = "/intl-app-gw/intl-app-user/api/vehicle/function-config" + ("/v2" if v2 else "")
        return await self._post(path, {"vehicleId": vehicle_id})

    async def probe_departure_plans(self, vehicle_id: str) -> Any:
        """Read-only probe of the app's departure-plan list (diagnostics only).

        The official app (v1.12.0) calls ``departure-plans/plan-list`` - scheduled
        cabin pre-conditioning, separate from the charge-schedule endpoints already
        used elsewhere. The request body is a best guess (same ``vehicleId`` the
        other intl endpoints take) and the response shape is unconfirmed, so the
        result is only reported in the diagnostics download and nothing in the
        integration acts on it. Sunek0/ha-deepal-alternative (MIT) defines the same
        path as a constant but never calls it either.
        """
        path = "/intl-app-gw/intl-app-car-control/api/departure-plans/plan-list"
        return await self._post(path, {"vehicleId": vehicle_id})

    async def probe_app_func_config(self, vehicle_id: str) -> Any:
        """Read-only probe of the per-user feature list (diagnostics only).

        New in the overseas 2.0 app: ``user/personalization/app-func-config``,
        which looks like the list of features the account/car supports and could
        later feed capability gating. Different endpoint from the existing
        ``vehicle/function-config`` probe. Body is a best guess (the car ID under
        both names); response shape unconfirmed and nothing acts on it.
        """
        path = "/intl-app-gw/intl-app-user/api/user/personalization/app-func-config"
        return await self._post(path, _probe_ids(vehicle_id))

    async def probe_departure_plans_v2(self, vehicle_id: str) -> Any:
        """Read-only probe of the v2 departure-plan list (diagnostics only).

        New in the overseas 2.0 app: ``v2/departure-plans/plan-list``. Reported
        so v1 and v2 can be compared (v2 may expose the new Commute / Long Trip
        modes); the coordinator never uses it. Body is a best guess.
        """
        path = "/intl-app-gw/intl-app-car-control/api/v2/departure-plans/plan-list"
        return await self._post(path, {"vehicleId": vehicle_id})

    async def probe_ota_vota(self, vin: str | None) -> Any:
        """Read-only probe of the new ``ota-service`` (vota) backend (diagnostics only).

        New in the overseas 2.0 app: a separate OTA service under ``/app-apigw``,
        wrapped in ``BaseVotApiResult`` and keyed by ``vin``. Distinct from the
        ``intl-app-user/api/ota/check-latest-version`` backend already used. Only
        the read-only calls are made here; the ``upgrade`` / ``upgrade-cancel``
        writes are deliberately never sent.
        """
        if not vin:
            raise DeepalApiError("No VIN available for the vota OTA service")
        base = "/app-apigw/ota-service/api/vota/v1/firmware/changan"
        out: dict[str, Any] = {}
        for name, leaf in VOTA_READS.items():
            try:
                out[name] = await self._probe_app_apigw(f"{base}/{leaf}", method="GET", query={"vin": vin})
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                out[name] = {"error": f"{type(err).__name__}: {err}"}
        return out

    async def _vot_tuid_candidates(self, vehicle_id: str) -> list[str]:
        """Device IDs from ``getConnConf`` topics, the best guesses for the app's ``tuid``.

        The overseas 2.0 app keys the VOT condition and charge-strategy calls on a
        ``tuid`` (``BasicCarCondition(tuid=...)``, ``BatteryStrategyModel(tuid=...)``).
        Where it comes from is not known; the MQTT device IDs in the topic list
        are the likeliest source, so each one is tried.
        """
        config = await self._mqtt_config(vehicle_id)
        info = ((config.get("mqttConnectionInfos") or [None])[0]) or {}
        found: list[str] = []
        for topic_info in info.get("topicInfos") or []:
            for topic in [*(topic_info.get("pubTopics") or []), *(topic_info.get("subTopics") or [])]:
                did = self._mqtt_topic_did(topic)
                if did and did not in found:
                    found.append(did)
        return found

    async def probe_vot_tuid(self, vehicle_id: str) -> dict[str, Any]:
        """Read-only probes of the two ``tuid``-keyed VOT endpoints (diagnostics only).

        From the overseas 2.0 app: ``vot-vrtm-car-condition/.../condition/latest/get``
        (which answered ``CMON_1_9_01_002 System error`` on an S07 to bodies with
        car ID, VIN or device ID, never a ``tuid``) and the charge-strategy call
        ``vot-api-server/api/strategy/getStrategy``. Both go to the CA host. Each
        device ID is tried as the ``tuid`` and reported by position only
        (``did_1``, ``did_2`` ...), never by value. The condition answer is
        reduced to its timestamp and the signal names per service, no values.
        """
        if not getattr(self, "ca_base_url", None):
            raise DeepalApiError("No CA host configured for the VOT endpoints")
        candidates = await self._vot_tuid_candidates(vehicle_id)
        if not candidates:
            raise DeepalApiError("No device IDs in getConnConf to try as tuid")
        out: dict[str, Any] = {}
        for index, tuid in enumerate(candidates, start=1):
            entry: dict[str, Any] = {}
            try:
                answer = await self._post_ca(
                    "/user-apigw/vot-vrtm-car-condition/api/car/condition/latest/get", {"tuid": tuid}
                )
                entry["condition_latest"] = _vot_condition_summary(answer)
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                entry["condition_latest"] = {"error": f"{type(err).__name__}: {err}"}
            try:
                answer = await self._post_ca(
                    "/user-apigw/vot-api-server/api/strategy/getStrategy", {"tuid": tuid, "carId": vehicle_id}
                )
                entry["charge_strategy"] = _scrub_value(answer, set(candidates))
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                entry["charge_strategy"] = {"error": f"{type(err).__name__}: {err}"}
            out[f"did_{index}"] = entry
        return out

    # Read-only S07 endpoints from the overseas 2.0 app (diagnostics only). Bodies
    # are best guesses; nothing acts on the answers.

    async def probe_health_check(self, vehicle_id: str) -> Any:
        """The app's vehicle health check (``intl-diagnose/.../check/v2/checkResult``).

        The 2.0 app turns it into ``CarDiagnoseInfoBean``: tyre pressures and
        states, the recommended pressure and a diagnosis image. A GET under
        ``/app-apigw`` keyed by ``carId``. Image URLs lose their query strings.
        """
        answer = await self._probe_app_apigw(
            "/app-apigw/intl-diagnose/api/check/v2/checkResult",
            method="GET",
            query={"carId": vehicle_id},
        )
        return trim_lists(strip_url_queries(answer))

    async def probe_messages(self) -> dict[str, Any]:
        """The app's message inbox (``intl-app-msg``): counts and structure only.

        Messages can quote addresses or names, so each list is reported as its
        total and the shape of one row. Nothing is marked as read.
        """
        page = {"pageNum": 1, "pageSize": 5}
        calls = {
            "messages": ("/intl-app-gw/intl-app-msg/api/msg/get-my-msg", page),
            "ca_messages": ("/intl-app-gw/intl-app-msg/api/ca-msg/get-my-msg", page),
            "unread_by_category": ("/intl-app-gw/intl-app-msg/api/msg/get-sub-unread-count", {}),
            "ca_unread": ("/intl-app-gw/intl-app-msg/api/ca-msg/get-unread-quantity", {}),
        }
        out: dict[str, Any] = {}
        for name, (path, payload) in calls.items():
            try:
                answer = await self._post(path, payload)
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                out[name] = {"error": f"{type(err).__name__}: {err}"}
                continue
            if "unread" in name:
                out[name] = trim_lists(answer)  # counts per category, no message text
            else:
                total = answer.get("totalSize") if isinstance(answer, dict) else None
                out[name] = {"totalSize": total, "shape": shape_of(answer)}
        return out

    async def probe_vot_strategy_list(self, vehicle_id: str) -> Any:
        """``vot-api-server/strategy/list`` under ``/app-apigw``, then getStrategy per code.

        The MQTT topics include ``strategy/req``/``strategy/res``, so it may list
        push or charge strategies. The list is keyed on ``userId`` (beta29 answered
        ``illegal parameter userId`` without it). Any ``strategyCode`` it returns is
        fed to ``getStrategy`` on the same ``/app-apigw`` host (which answered
        ``strategyCode must not be null`` on its own). Device IDs are removed; the
        ``vot_tuid`` probe keeps the older ``/user-apigw`` tuid-keyed getStrategy.
        """
        body = dict(_probe_ids(vehicle_id))
        if getattr(self, "user_id", None):
            body["userId"] = self.user_id
        answer = await self._probe_app_apigw("/app-apigw/vot-api-server/strategy/list", payload=body)
        try:
            candidates = set(await self._vot_tuid_candidates(vehicle_id))
        except Exception:  # noqa: BLE001 - scrubbing is best effort
            candidates = set()
        out: dict[str, Any] = {"list": trim_lists(_scrub_value(answer, candidates))}
        codes = _strategy_codes(answer)
        if codes:
            strategies: dict[str, Any] = {}
            for code in codes:
                strategy_body = {"strategyCode": code, **_probe_ids(vehicle_id)}
                if getattr(self, "user_id", None):
                    strategy_body["userId"] = self.user_id
                try:
                    got = await self._probe_app_apigw(
                        "/app-apigw/vot-api-server/api/strategy/getStrategy", payload=strategy_body
                    )
                    strategies[code] = trim_lists(_scrub_value(got, candidates))
                except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                    strategies[code] = {"error": f"{type(err).__name__}: {err}"}
            out["strategies"] = strategies
        return out

    async def probe_cloud_profile(self, vehicle_id: str) -> dict[str, Any]:
        """The car-settings profile under ``/app-apigw``: structure only (may hold personal settings).

        Only ``profile_v4`` is probed. The ``guest`` profile was dropped after it
        returned a ``1003`` parameter error (beta29, low value); ``profile_v4``
        answered ``40005 System busy``, which may clear on a later download.
        """
        out: dict[str, Any] = {}
        for name, path in {
            "profile_v4": "/app-apigw/cloud-setting/api/v4/open/profile/get",
        }.items():
            try:
                out[name] = shape_of(await self._probe_app_apigw(path, payload=_probe_ids(vehicle_id)))
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                out[name] = {"error": f"{type(err).__name__}: {err}"}
        return out

    async def probe_ota_cmd_result(self, vin: str | None) -> Any:
        """The one vota OTA read not covered by ``probe_ota_vota``: ``get-cmd-result``.

        Probably only answers after an update was started from the app.
        """
        if not vin:
            raise DeepalApiError("No VIN available for the vota OTA service")
        return await self._probe_app_apigw(
            "/app-apigw/ota-service/api/vota/v1/firmware/changan/get-cmd-result",
            method="GET",
            query={"vin": vin},
        )

    async def probe_condition_v2(self, vehicle_id: str) -> Any:
        """Read-only probe of ``vehicle/condition`` v2 (diagnostics only).

        The app ships a v2 of the condition endpoint next to the one used here.
        Same body as v1 is assumed. Reported so v1 and v2 can be compared; the
        coordinator never uses it.
        """
        payload = {
            "vechileCriteria": {k: "1" for k in ("seat", "door", "hvac", "charge", "lamp", "window", "tire", "vehicleStatus")},
            **_probe_ids(vehicle_id),
        }
        return await self._post("/intl-app-gw/intl-app-car-condition/api/v2/vehicle/condition", payload)

    async def probe_charge_plans(self, vehicle_id: str) -> Any:
        """Read-only probe of the charge-plan list (diagnostics only).

        Sits next to ``charge/add-plan``/``modify-plan``/``delete-plan`` (all
        writes, already used) as a plain list read. ``condition()`` already
        returns a ``chargePlanList``, so this may just duplicate that - but
        it's untested, and might return more than the single plan
        ``condition()`` reports. Response shape unconfirmed.
        """
        path = "/intl-app-gw/intl-app-car-control/api/charge/plans"
        return await self._post(path, _probe_ids(vehicle_id))

    async def probe_cma_app_reads(self, vehicle_id: str) -> dict[str, Any]:
        """Read-only calls found in the Mazda 6e ASEAN app (1.0.5), tried here (diagnostics only).

        That app runs on the same Changan backend under a ``cma-app-*`` prefix;
        these are the ``intl-app-*`` equivalents that answered on an AU S07
        (0.5.1-beta5 download). The heating-plan, vital-signs, shares,
        latest-message and ``getProtocolTypeByCarId`` reads were dropped after
        they returned 404 or an error there. Never add ``charge/validity``,
        ``departure-plans/validity``, ``heating-plans/plan-availability`` or
        ``control/fota-plan`` here: they switch a plan on or off or book an OTA
        install (see the 0.4.x changelog and issue #74).
        """
        ids = _probe_ids(vehicle_id)
        user = "/intl-app-gw/intl-app-user/api"
        calls = {
            "vehicle_model": f"{user}/vehicle/get-vehicle-model",
            "vehicle_manual": f"{user}/vehicle/get-vehicle-manual",
            "message_tags": "/intl-app-gw/intl-app-msg/api/ca-msg/get-my-tag",
        }
        out: dict[str, Any] = {}
        for name, path in calls.items():
            try:
                answer = await self._post(path, ids)
            except Exception as err:  # noqa: BLE001 - diagnostics must never fail
                out[name] = {"error": f"{type(err).__name__}: {err}"}
                continue
            out[name] = trim_lists(strip_url_queries(answer))
        return out

    async def probe_car_detail(self, vehicle_id: str) -> Any:
        """Read-only probe of per-vehicle detail, beyond ``car/vehicles`` (diagnostics only).

        Response shape unconfirmed.
        """
        path = "/intl-app-gw/intl-app-user/api/car/detail"
        return await self._post(path, _probe_ids(vehicle_id))

    async def probe_car_vehicle_model(self, vehicle_id: str) -> Any:
        """Read-only probe of model-specific metadata (diagnostics only).

        Response shape unconfirmed.
        """
        path = "/intl-app-gw/intl-app-user/api/car/get-vehicle-model"
        return await self._post(path, _probe_ids(vehicle_id))

    async def probe_car_setting(self, vehicle_id: str) -> Any:
        """Read-only probe of per-car settings/feature toggles (diagnostics only).

        Response shape unconfirmed.
        """
        path = "/intl-app-gw/intl-app-user/api/car/setting"
        return await self._post(path, _probe_ids(vehicle_id))

    async def probe_shares_vehicle_permissions(self, vehicle_id: str) -> Any:
        """Read-only probe of sharing/permission info for this vehicle (diagnostics only).

        Response shape unconfirmed.
        """
        path = "/intl-app-gw/intl-app-user/api/shares/vehicle-permissions"
        return await self._post(path, {"vehicleId": vehicle_id})

    async def probe_ota_check_latest_version(self, vehicle_id: str) -> Any:
        """Read-only probe of whether a firmware update is available (diagnostics only).

        The official app (v1.12.0) calls ``ota/check-latest-version`` next to
        ``ota/get-upgrade-status``, which this integration already uses for
        the OTA sensor block. Confirmed on a real S07: returns
        ``{"existLatest": bool, "versionInfo": {...}}`` - but ``existLatest``
        was ``True`` even when the reported version matched what's already
        installed, so it's unclear whether it actually means "an update is
        pending" or just "a target version is on record". Still only
        reported in the diagnostics download; nothing in the integration
        acts on it yet.
        """
        path = "/intl-app-gw/intl-app-user/api/ota/check-latest-version"
        return await self._post(path, {"vehicleId": int(vehicle_id)})

    async def probe_sda(self, vehicle_id: str, path: str) -> Any:
        """Read-only GET probe of an SDA-gateway endpoint (diagnostics only).

        Used for E07 endpoints the official app has but this integration does not
        use yet. Same host and token handling as ``sda_condition``. The car ID is
        sent as both ``car_id`` (what the app's own web screens use) and
        ``carId``. The HTTP method and query are a best guess; the result is only
        reported.
        """
        token = (self._headers().get("authorization") or "").removeprefix("Bearer ").strip()
        overrides = {"Accept-Encoding": "identity"}
        if token:
            overrides["X-Tsp-User-Token"] = token
        return await self._post(
            path,
            base_url=self.sda_base_url,
            method="GET",
            query={"car_id": vehicle_id, "carId": vehicle_id},
            header_overrides=overrides,
        )

    async def probe_sda_mqtt_listen(
        self, vehicle_id: str, *, seconds: float = SDA_MQTT_PROBE_SECONDS
    ) -> dict[str, Any]:
        """E07 diagnostics: connect to its MQTT broker, listen, never publish.

        Started by a button only. Reads the broker settings from
        ``car-ctrl/get-mqtt-server-config`` (falling back to the CA
        ``getConnConf`` bootstrap the S05/S07 use), authenticates with the
        ``getAuthTokenByUserId`` token unless the config carries a password,
        subscribes to every topic it lists and records each message's topic
        (ids removed), size, top-level and header keys, and only the
        ``serviceKey``, ``methodType`` and ``encryptFlag`` values. Never raises.
        """
        trace: dict[str, Any] = {"started_at": datetime.now(UTC).isoformat(timespec="seconds")}
        try:
            settings: dict[str, Any] = {}
            try:
                config = await self.probe_sda(vehicle_id, SDA_PROBE_PATHS["mqtt_server_config"])
                trace["config_shape"] = shape_of(config)
                settings = sda_mqtt_settings(config)
                trace["config_source"] = "sda"
            except DeepalApiError as err:
                trace["sda_config_error"] = f"{type(err).__name__}: {err}"
            if not settings.get("host"):
                config = await self._mqtt_config(vehicle_id)
                trace["ca_config_shape"] = shape_of(config)
                settings = sda_mqtt_settings(config)
                trace["config_source"] = "ca"
            trace["found"] = settings.get("found")
            trace["topic_count"] = len(settings.get("topics") or [])
            host = settings.get("host")
            scheme = settings.get("scheme") or "ssl"
            if not host:
                raise DeepalApiError("No broker host in either MQTT config")
            if scheme.startswith("ws"):
                raise DeepalApiError(f"Broker uses {scheme}://, which this probe does not speak")
            use_tls = scheme in ("ssl", "mqtts")
            port = int(settings.get("port") or (8883 if use_tls else 1883))
            trace["broker"] = {"scheme": scheme, "port": port}
            password = settings.get("password")
            if password is None:
                if not self.user_id:
                    raise DeepalApiError("MQTT requires user id; reauthenticate the integration")
                password = await self._mqtt_token()
                trace["auth"] = "authToken"
            else:
                trace["auth"] = "config password"
            client_id = settings.get("client_id") or str(self.user_id or "")
            username = settings.get("username") or client_id

            context = await self._mqtt_tls_context() if use_tls else None
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port, ssl=context, server_hostname=host if use_tls else None),
                timeout=15,
            )
            packets = _MqttPacketReader(reader)
            try:
                writer.write(_mqtt_connect_packet(client_id, username, password))
                await writer.drain()
                first, body = await asyncio.wait_for(_mqtt_read_packet(reader), timeout=15)
                rc = body[1] if first == 0x20 and len(body) >= 2 else None
                trace["connack_rc"] = rc
                if rc != 0:
                    raise DeepalApiError(f"MQTT broker rejected connection: rc={rc}")
                topics = settings.get("topics") or []
                if topics:
                    writer.write(_mqtt_subscribe_packet(1, topics))
                    await writer.drain()
                    first, body = await asyncio.wait_for(_mqtt_read_packet(reader), timeout=15)
                    if first >> 4 == 9:
                        trace["suback"] = list(body[2:])
                messages: list[dict[str, Any]] = []
                started = time.monotonic()
                last_ping = started
                deadline = started + seconds
                while time.monotonic() < deadline and len(messages) < SDA_MQTT_PROBE_MAX_MESSAGES:
                    if time.monotonic() - last_ping >= _MQTT_PING_INTERVAL_SECONDS:
                        writer.write(bytes([0xC0, 0x00]))
                        await writer.drain()
                        last_ping = time.monotonic()
                    try:
                        first, body = await packets.read(
                            timeout=max(1, min(_MQTT_PING_INTERVAL_SECONDS, deadline - time.monotonic())),
                        )
                    except TimeoutError:
                        continue
                    if first >> 4 != 3:
                        continue
                    try:
                        topic_len = struct.unpack("!H", body[:2])[0]
                        topic = body[2 : 2 + topic_len].decode(errors="replace")
                        pos = 2 + topic_len
                        if (first >> 1) & 0x03:
                            packet_id = struct.unpack("!H", body[pos : pos + 2])[0]
                            pos += 2
                            writer.write(bytes([0x40, 0x02]) + struct.pack("!H", packet_id))
                            await writer.drain()
                    except (struct.error, IndexError):
                        continue
                    summary = summarise_sda_mqtt_message(topic, body[pos:])
                    summary["after_s"] = round(time.monotonic() - started, 1)
                    messages.append(summary)
                trace["messages"] = messages
                trace["listened_s"] = round(time.monotonic() - started, 1)
                trace["result"] = "messages" if messages else ("connected, no messages" if topics else "connected, no topics")
            finally:
                packets.close()
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, TimeoutError, ssl.SSLError):
                    pass
        except Exception as err:  # noqa: BLE001 - diagnostics must never fail
            trace["result"] = "error"
            trace["error"] = f"{type(err).__name__}: {err}"
        self.last_sda_mqtt_probe = trace
        return trace
