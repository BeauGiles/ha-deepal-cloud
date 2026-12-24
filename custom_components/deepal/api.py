"""Async client for the Changan Deepal cloud API."""

from __future__ import annotations

import ast
import asyncio
import base64
import email.utils
import functools
import gzip
import hashlib
import inspect
import json
import logging
import math
import re
import ssl
import struct
import time
import zlib
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from aiohttp import ClientError, ClientResponseError, ClientSession
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives import padding as symmetric_padding
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .const import (
    AC_MAX_TEMP_C,
    AC_MIN_TEMP_C,
    APP_ID_DEEPAL,
    CA_BASE_URL,
    DEFAULT_GATEWAY,
    MQTT_CONFIG_TTL,
    MQTT_LIVE_SESSION_DURATION,
    MQTT_LIVE_SILENCE_LIMIT,
    MQTT_LIVE_YIELD_CHECK_SECONDS,
    MQTT_TOKEN_TTL,
    REQUEST_ENCRYPTION_PUBLIC_KEY,
    region_for_country,
)
from .error_codes import describe_vehicle_code

_LOGGER = logging.getLogger(__name__)

# The MQTT Door_Lock motor enum is lock=1, unlock=2. This differs from the
# open/close request enum used by the tailgate. (Validated on an S05 only.)
_S05_LOCK = 1
_S05_UNLOCK = 2
_S05_OPEN = 1
_S05_CLOSE = 2
_S05_POSITION_OPEN = 100
_S05_POSITION_CLOSED = 0
# Ported from danperks/ha-deepal's S05 MQTT climate/seat/steering commands
# (MIT): "limited live use" per their own release notes, not verified here.
# The EU app's AUTOMATIC_TIME floor for a remote climate/seat/steering run;
# the S07 REST climate command keeps its own, unrelated 30-minute default.
_S05_REMOTE_RUN_MINUTES = 15
# S05 MQTT telemetry uses 2 for on and 1 for off (per danperks, observed on a
# real S05), unlike the head-unit property enum used elsewhere.
_S05_STEERING_ON = 2
_S05_STEERING_OFF = 1
_MQTT_WAKE_SETTLE_SECONDS = 2

_S05_VEHICLE_ERROR_MESSAGES = {
    "VVCC_-1_-1_02_023": "door status does not meet the command requirements",
}

# troubleDiagonotics (sic, Changan's spelling) carries the dashboard warning
# lights in S05 live reports (hrkvalvik/homey-deepal, seen on a real S05).
_MQTT_SERVICE_CODES = (
    None,
    "car_condition",
    "BDC_Service",
    "BMS_Service",
    "OBC_Service",
    "THU_Service",
    "troubleDiagonotics",
)
# The S05 sends its own notices (charging, a control unit that did not sleep)
# on this topic as service items with an event_code. Not in the CA topic
# config, so it is subscribed to by name (as homey-deepal does).
_MQTT_EVENT_TOPIC = "$vdp/{did}/{did}/server/event"

_REDACTED = "[redacted]"
#: How many redacted API/MQTT exchanges the client keeps for Download
#: diagnostics while API logging is on (oldest dropped first).
# About 2 MB of redacted JSON: roughly 4 hours of charging or driving, longer parked.
API_CAPTURE_MAX = 2000
_MAX_LOG_STRING_LENGTH = 500
_SAFE_LOG_HEADER_KEYS = ("selectcountry", "appversion", "language")
_SENSITIVE_EXACT_KEYS = {
    "access_token",
    "authcode",
    "authorization",
    "bearer",
    "cactoken",
    "cacuserid",
    "cacuser_id",
    "cac_token",
    "causerid",
    "ca_user_id",
    "control_pin",
    "cookie",
    "deviceid",
    "email",
    "hwi",
    "hwid",
    "hw_id",
    "mobile",
    "password",
    "phone",
    "private_key_pem",
    "privatekey",
    "public_key",
    "pubkey",
    "publickey",
    "rctoken",
    "refresh_token",
    "refreshtoken",
    "safecode",
    "seriralno",
    "serial",
    "sign",
    "signature",
    "sms",
    "token",
    "userid",
    "user_id",
    "vehicleid",
    "vin",
    # Licence plate and location values (exact match only: "lat" must not catch
    # keys such as "latestDate").
    "address",
    "alti",
    "altitude",
    "gps",
    "gpstime",
    "hashcode",
    "heading",
    "lat",
    "latitude",
    "licenseplate",
    "licenceplate",
    "lng",
    "location",
    "lon",
    "longitude",
    "plate",
    "platenumber",
    "plateno",
    "qrcode",
    # Signals in the S07's condition v2 answer that identify the car or where
    # it is: unit ID, SIM and battery serials, and two more position names.
    "bcubatttracecoden",
    "carlocationlatitude",
    "carlocationlongitude",
    "iccid",
    "imei",
    "parkingnumberdata",
    "tuid",
}
_SENSITIVE_KEY_PARTS = (
    "authorization",
    "bearer",
    "cookie",
    "email",
    "key",
    "mobile",
    "password",
    "pem",
    "phone",
    "pin",
    "rctoken",
    "serial",
    "signature",
    "sms",
    "token",
    "vehicleid",
    "vin",
)


def _is_sensitive_log_key(key: Any) -> bool:
    """Return whether a JSON/header key should never be logged raw."""
    normalized = str(key).lower().replace("-", "_")
    compact = normalized.replace("_", "")
    return (
        normalized in _SENSITIVE_EXACT_KEYS
        or compact in _SENSITIVE_EXACT_KEYS
        or any(part in compact for part in _SENSITIVE_KEY_PARTS)
    )


def _redact_topic(topic: str) -> str:
    """Replace the device-id segment of a $vdp/<did>/... topic for logging."""
    parts = str(topic).split("/")
    if len(parts) > 2 and parts[0] == "$vdp":
        parts[1] = _REDACTED
    return "/".join(parts)


def _is_private_signal(name: Any) -> bool:
    """Whether a raw signal name is exactly one that holds private data."""
    normalized = str(name).lower().replace("-", "_")
    return normalized in _SENSITIVE_EXACT_KEYS or normalized.replace("_", "") in _SENSITIVE_EXACT_KEYS


def _redact_named_signal(item: dict[Any, Any]) -> dict[Any, Any] | None:
    """Redact a ``{"attrCode": name, "realTimeCarCondition": value}`` entry.

    The signal name is a value here, so key-based redaction never sees it.
    Returns None when the entry holds nothing private.
    """
    if "attrCode" not in item or not _is_private_signal(item["attrCode"]):
        return None
    return {key: value if key in ("attrCode", "attrName") or value == "" else _REDACTED for key, value in item.items()}


def _redact_signals(value: Any) -> Any:
    """Redact only exactly-sensitive keys (VIN, plate, location, ids) in raw signals.

    Raw vehicle signal names are arbitrary, so the substring rules of
    ``_redact_for_log`` (``key``, ``pin``, ...) would hide legitimate signals.
    """
    if isinstance(value, dict):
        named = _redact_named_signal(value)
        if named is not None:
            return named
        return {
            key: _REDACTED if _is_private_signal(key) else _redact_signals(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_signals(item) for item in value]
    return value


def _redact_command_id(value: Any) -> Any:
    """Hide the vehicle ID that starts a command ID ("<vehicle id>_<time>_<n>")."""
    text = str(value)
    head, sep, tail = text.partition("_")
    return f"{_REDACTED}{sep}{tail}" if sep and head.isdigit() else _REDACTED


def _without_serial(path: str, body: Any) -> Any:
    """Hide the encrypted command serial that /serial-no/get returns."""
    if path.endswith("/serial-no/get") and isinstance(body, dict) and "data" in body:
        return {**body, "data": _REDACTED}
    return body


def _redact_for_log(value: Any) -> Any:
    """Return a redacted, log-safe copy of an API payload."""
    if isinstance(value, dict):
        named = _redact_named_signal(value)
        if named is not None:
            return named
        redacted: dict[Any, Any] = {}
        for key, item in value.items():
            if _is_sensitive_log_key(key) or _is_private_signal(key):
                redacted[key] = _REDACTED
            elif str(key).lower() == "commandid":
                redacted[key] = _redact_command_id(item)
            else:
                redacted[key] = _redact_for_log(item)
        return redacted
    if isinstance(value, list):
        return [_redact_for_log(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_for_log(item) for item in value)
    if isinstance(value, str):
        # MQTT topics carry the car's or device's ID: $vdp/<id>/...
        if value.startswith("$vdp/"):
            return _redact_topic(value)
        if len(value) > _MAX_LOG_STRING_LENGTH:
            return f"{value[:_MAX_LOG_STRING_LENGTH]}...[truncated {len(value) - _MAX_LOG_STRING_LENGTH} chars]"
        return value
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    return value


def _safe_log_headers(headers: dict[str, str]) -> dict[str, str]:
    """Return only non-sensitive headers useful for debugging country/region behavior."""
    return {key: headers[key] for key in _SAFE_LOG_HEADER_KEYS if key in headers}


def _qr_code_from_query(query: str) -> str | None:
    """Return the first non-empty qrCode query value."""
    if not query:
        return None
    values = parse_qs(query, keep_blank_values=False).get("qrCode")
    if not values:
        return None
    code = values[0].strip()
    return code or None


def extract_qr_code(value: str) -> str:
    """Return a tmp-auth qrCode from a pasted URL or a bare token.

    Head-unit QR codes encode
    ``.../api/qr-code/tmp-auth/scan?qrCode=<uuid>``. Some app links put that
    query in a ``#/...?qrCode=`` fragment instead. Ported from
    danperks/ha-deepal.
    """
    raw = value.strip()
    if not raw:
        raise ValueError("QR code is empty")
    if "://" in raw or "qrCode=" in raw:
        split = urlsplit(raw)
        code = _qr_code_from_query(split.query)
        if not code and split.fragment:
            fragment = split.fragment
            if "?" in fragment:
                fragment_query = fragment.split("?", 1)[1]
            elif "qrCode=" in fragment:
                fragment_query = fragment
            else:
                fragment_query = ""
            code = _qr_code_from_query(fragment_query)
        if not code and "qrCode=" in raw and not split.query:
            _, _, tail = raw.partition("qrCode=")
            code = unquote(tail.split("&", 1)[0]).strip() or None
        if not code:
            raise ValueError("QR URL did not include a qrCode")
        return code
    if any(char.isspace() for char in raw):
        raise ValueError("QR code must be a single token")
    return raw


def _mqtt_string(value: str) -> bytes:
    data = value.encode()
    return struct.pack("!H", len(data)) + data


def _mqtt_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        encoded = length % 128
        length //= 128
        if length:
            encoded |= 128
        out.append(encoded)
        if not length:
            return bytes(out)


#: Keep-alive declared in CONNECT. The broker may drop a client that sends
#: nothing for 1.5x this, so long sessions must send PINGREQ in between.
_MQTT_KEEPALIVE_SECONDS = 60
_MQTT_PING_INTERVAL_SECONDS = 30
_MQTT_PINGREQ = b"\xc0\x00"


def _mqtt_connect_packet(client_id: str, username: str, password: str) -> bytes:
    payload = _mqtt_string(client_id) + _mqtt_string(username) + _mqtt_string(password)
    variable = _mqtt_string("MQTT") + bytes([4, 0xC2]) + struct.pack("!H", _MQTT_KEEPALIVE_SECONDS)
    body = variable + payload
    return bytes([0x10]) + _mqtt_remaining_length(len(body)) + body


def _mqtt_subscribe_packet(packet_id: int, topics: list[str]) -> bytes:
    payload = b"".join(_mqtt_string(topic) + b"\x01" for topic in topics)
    body = struct.pack("!H", packet_id) + payload
    return bytes([0x82]) + _mqtt_remaining_length(len(body)) + body


def _mqtt_publish_packet(topic: str, payload: dict[str, Any]) -> bytes:
    body = _mqtt_string(topic) + json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    return bytes([0x30]) + _mqtt_remaining_length(len(body)) + body


async def _mqtt_read_packet(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    first = (await reader.readexactly(1))[0]
    multiplier = 1
    remaining = 0
    while True:
        byte = (await reader.readexactly(1))[0]
        remaining += (byte & 0x7F) * multiplier
        if not byte & 0x80:
            break
        multiplier *= 128
    return first, await reader.readexactly(remaining)


async def _mqtt_receive(writer: asyncio.StreamWriter, first: int, body: bytes) -> tuple[str, dict[str, Any]] | None:
    """Return a packet's topic and payload, acknowledged, or None if it isn't a readable message."""
    if first >> 4 != 3:
        return None
    parsed = _mqtt_try_parse_publish(first, body)
    if parsed is None:
        return None
    topic, payload, packet_id = parsed
    if packet_id is not None:
        writer.write(bytes([0x40, 0x02]) + struct.pack("!H", packet_id))
        await writer.drain()
    return topic, payload


@dataclass
class _MqttRoute:
    """Where to connect and which topics to use, from the CA connection config."""

    host: str
    port: int
    subscribe: list[str]
    login_topic: str | None = None
    login_did: str | None = None
    request_topic: str | None = None
    response_topic: str | None = None
    device_did: str | None = None


class _MqttPacketReader:
    """Read packets with a timeout that never loses part of one.

    Cancelling a read partway through a packet drops the bytes already taken,
    and everything after them is then misread. Here a read that times out keeps
    going and the next call picks it up.
    """

    def __init__(self, reader: asyncio.StreamReader) -> None:
        self._reader = reader
        self._task: asyncio.Task[tuple[int, bytes]] | None = None

    async def read(self, timeout: float) -> tuple[int, bytes]:
        if self._task is None:
            self._task = asyncio.ensure_future(_mqtt_read_packet(self._reader))
        done, _ = await asyncio.wait({self._task}, timeout=timeout)
        if not done:
            raise TimeoutError
        task, self._task = self._task, None
        return task.result()

    def close(self) -> None:
        """Stop a read that is still waiting."""
        task, self._task = self._task, None
        if task is None:
            return
        if task.done():
            if not task.cancelled():
                task.exception()  # mark it as seen
        else:
            task.cancel()


def _mqtt_parse_publish(first: int, body: bytes) -> tuple[str, dict[str, Any], int | None]:
    pos = 0
    topic_len = struct.unpack("!H", body[pos : pos + 2])[0]
    pos += 2
    topic = body[pos : pos + topic_len].decode(errors="replace")
    pos += topic_len
    packet_id: int | None = None
    qos = (first >> 1) & 0x03
    if qos:
        packet_id = struct.unpack("!H", body[pos : pos + 2])[0]
        pos += 2
    payload = json.loads(body[pos:].decode())
    return topic, payload, packet_id


def _mqtt_model_code(payload: dict[str, Any]) -> str | None:
    """Return the vehicle model code from an MQTT envelope, if it carries one.

    The envelope's ``b`` block can hold the model code (``mc``, or ``modelCode``).
    dec_deepal reports codes such as ``SC6464AAKBEV`` (S05 EV) and
    ``SC6460AAAA7HEV`` (S05 PHEV); this is only recorded for diagnostics.
    """
    basic = payload.get("b")
    if not isinstance(basic, dict):
        return None
    code = basic.get("mc") or basic.get("modelCode")
    return str(code) if code else None


def _mqtt_try_parse_publish(first: int, body: bytes) -> tuple[str, dict[str, Any], int | None] | None:
    """Parse a PUBLISH packet, or return None for a malformed one.

    A truncated topic or packet id, bad UTF-8, or a payload that is not a JSON
    object is skipped rather than aborting the whole telemetry or command exchange.
    """
    try:
        topic, payload, packet_id = _mqtt_parse_publish(first, body)
    except (ValueError, IndexError, TypeError, struct.error, UnicodeDecodeError) as err:
        _LOGGER.debug("Skipping a malformed MQTT PUBLISH packet: %s", err)
        return None
    if not isinstance(payload, dict):
        _LOGGER.debug("Skipping an MQTT PUBLISH packet whose payload is not an object")
        return None
    return topic, payload, packet_id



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
    return "/".join(_REDACTED if _ID_SEGMENT.match(part) else part for part in str(topic).split("/"))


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


#: What a damaged encrypted MQTT payload raises (bad base64 and JSON are ValueErrors).
_MQTT_DECODE_ERRORS = (ValueError, gzip.BadGzipFile, EOFError, zlib.error)


def _b64decode(value: str) -> bytes:
    return base64.b64decode(value + "=" * ((4 - len(value) % 4) % 4))


def _mqtt_aes_decrypt(encrypted: str, secret_key: str, req_id: str) -> list[dict[str, Any]]:
    decryptor = Cipher(
        algorithms.AES(secret_key.encode()),
        modes.CBC(hashlib.md5(req_id.encode()).digest()),
    ).decryptor()
    padded = decryptor.update(_b64decode(encrypted)) + decryptor.finalize()
    unpadder = symmetric_padding.PKCS7(128).unpadder()
    plaintext = unpadder.update(padded) + unpadder.finalize()
    compressed = _b64decode(plaintext.decode().strip())
    decoded = json.loads(gzip.decompress(compressed).decode())
    return decoded if isinstance(decoded, list) else []


def _mqtt_aes_encrypt(data: list[dict[str, Any]], secret_key: str, req_id: str) -> str:
    compressed_b64 = base64.b64encode(
        gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    )
    padder = symmetric_padding.PKCS7(128).padder()
    padded = padder.update(compressed_b64) + padder.finalize()
    encryptor = Cipher(
        algorithms.AES(secret_key.encode()),
        modes.CBC(hashlib.md5(req_id.encode()).digest()),
    ).encryptor()
    return base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode()

def _mqtt_command_result_error(
    payload: dict[str, Any], secret_key: str, req_id: str
) -> str | None:
    """Return an explicit command error from a correlated MQTT response."""
    items = _mqtt_command_response_items(payload, secret_key, req_id)

    candidates: list[dict[str, Any]] = [payload, *items]
    for key in ("h", "header", "d", "data"):
        nested = payload.get(key)
        if isinstance(nested, dict):
            candidates.append(nested)
    for item in items:
        for key in ("params", "data"):
            nested = item.get(key)
            if isinstance(nested, dict):
                candidates.append(nested)

    for item in candidates:
        for key in ("p", "params", "data"):
            nested = item.get(key)
            if isinstance(nested, dict) and nested not in candidates:
                candidates.append(nested)

    for item in candidates:
        success = item.get("success")
        if success is False:
            return str(
                item.get("msg") or item.get("message") or "vehicle rejected the command"
            )
        for key in ("resultCode", "result_code", "code"):
            code = item.get(key)
            if code not in (
                None,
                "",
                0,
                "0",
                200,
                "200",
                "000000",
                "00000",
                "OK",
                "SUCCESS",
                "success",
            ):
                message = item.get("msg") or item.get("message")
                detail = _S05_VEHICLE_ERROR_MESSAGES.get(str(code))
                detail_code = str(code)
                if detail is None and message:
                    match = next(
                        (
                            (error_code, text)
                            for error_code, text in _S05_VEHICLE_ERROR_MESSAGES.items()
                            if error_code in str(message)
                        ),
                        None,
                    )
                    if match:
                        detail_code, detail = match
                if detail is None and not message:
                    detail = describe_vehicle_code(code)
                if detail:
                    return f"{detail} ({detail_code})"
                return str(message or f"result code {code}")
    return None

def _mqtt_command_response_items(
    payload: dict[str, Any], secret_key: str, req_id: str
) -> list[dict[str, Any]]:
    """Decrypt the result items in an MQTT command response."""
    items: list[dict[str, Any]] = []
    for field in ("rs", "sers"):
        value = payload.get(field)
        if isinstance(value, str) and value:
            try:
                items.extend(_mqtt_aes_decrypt(value, secret_key, req_id))
            except _MQTT_DECODE_ERRORS as err:
                raise DeepalApiError(
                    f"Could not decrypt MQTT command response: {err}"
                ) from err
        elif isinstance(value, list):
            items.extend(item for item in value if isinstance(item, dict))
    return items

def _mqtt_command_response_log_view(
    payload: dict[str, Any], secret_key: str, req_id: str
) -> dict[str, Any]:
    """Return a useful command response view without IDs or ciphertext."""
    status_keys = (
        "mt",
        "e",
        "z",
        "tf",
        "a",
        "success",
        "code",
        "resultCode",
        "result_code",
        "msg",
        "message",
    )
    return {
        "envelope": {key: payload[key] for key in status_keys if key in payload},
        "items": _mqtt_command_response_items(payload, secret_key, req_id),
    }

def _mqtt_payload_req_id(payload: dict[str, Any]) -> str | None:
    """Return a request id from either supported MQTT response envelope."""
    req_id = payload.get("r")
    if isinstance(req_id, str):
        return req_id
    for key in ("h", "header"):
        header = payload.get(key)
        if isinstance(header, dict) and isinstance(header.get("r"), str):
            return header["r"]
    return None


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        # OverflowError: an "Infinity" in a payload; NaN raises ValueError.
        return None


def _as_float(value: Any) -> float | None:
    """Return a finite float, or None for anything else (including NaN and Infinity)."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


#: REST fuel range fields, in order of preference (WLTP first).
_REST_FUEL_RANGE_KEYS = (
    "fuelWltcRemainingMileage",
    "fuelNedcRemainingMileage",
    "fuelCltcRemainingMileage",
    "fuelSumRemainingMileage",
    "remainedOilMile",
)


def _rest_fuel(raw: Any) -> dict[str, Any]:
    """Map the REST fuel block onto the S05 live fuel fields, or {} if none.

    Field names from Sunek0/ha-deepal-alternative and danperks/ha-deepal (both
    read a real S05 PHEV): ``leftPercent``, ``leftVolume``, ``tankVolume`` and
    the per-standard range fields. A block with no reading above zero is
    treated as no fuel at all, so a BEV that answers with an empty or zeroed
    block never gets fuel entities.
    """
    if not isinstance(raw, dict):
        return {}
    range_km = next((_as_int(raw.get(key)) for key in _REST_FUEL_RANGE_KEYS if _as_int(raw.get(key))), None)
    fuel = {
        "levelPercent": _percent_or_none(_as_int(_first(raw, "leftPercent", "levelPercent"))),
        "volumeL": _as_float(_first(raw, "leftVolume", "volumeL")),
        "remainingRangeKm": range_km,
        "tankCapacityL": _as_float(raw.get("tankVolume")),
    }
    if not any(isinstance(value, int | float) and value > 0 for value in fuel.values()):
        return {}
    return {key: value for key, value in fuel.items() if value is not None}


def _percent_or_none(value: int | None) -> int | None:
    """Return a percentage only if it is 0-100; markers such as 255 mean "invalid"."""
    return value if value is not None and 0 <= value <= 100 else None


def _iso_to_millis(value: Any) -> int | None:
    """Return epoch milliseconds from an ISO-8601 string or epoch seconds/milliseconds."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float) or (isinstance(value, str) and value.strip().lstrip("-").replace(".", "", 1).isdigit()):
        number = int(float(value))
        return number if abs(number) >= 100_000_000_000 else number * 1000
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp() * 1000)


def _first(params: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = params.get(key)
        if value is not None:
            return value
    return None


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


SDA_CONDITION_PATH = "/app-apigw/sda-app-control/api/v1/sda-app/car-ctrl/getCarConditionByCarId"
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
_SDA_SIGNAL_KEYS = ("BcuSocDisp", "VIUSocDisp", "VcuResiMilg", "CdcTotMilg", "DrvrDoorSts")
_CHARGE_TIME_SENTINEL = 8191


def _front_pair(driver: Any, passenger: Any, drive_side: str | None, *, legacy_driver_left: bool) -> tuple[Any, Any]:
    """Return (front-left, front-right) for a driver/passenger pair.

    The vehicle reports front items by role (driver/passenger) but the shared
    condition is positional. A right-hand-drive car has the driver on the right.
    When the drive side is unknown, keep the arrangement this mapper used before
    drive-side support existed.
    """
    side = (drive_side or "").upper()
    if side == "RHD":
        return passenger, driver
    if side == "LHD":
        return driver, passenger
    return (driver, passenger) if legacy_driver_left else (passenger, driver)


def place_front_doors_and_windows(condition: dict[str, Any], drive_side: str | None) -> dict[str, Any]:
    """Put an S07's REST front doors and windows on the side they are really on.

    REST lists the driver's first and the passenger's second whatever the drive
    side, the same as its front seats: on an AU (RHD) S07 every poll taken with
    the driver's door open read ``doors [1, 0, 0, 0]`` and ``windows [1, 0, 0, 0]``
    while live driverDoor was 1, and the passenger's read ``[0, 1, 0, 0]``
    (2026-12-16 to 23).
    """
    if (drive_side or "").upper() != "RHD":
        return condition
    placed = dict(condition)
    for group, keys in (("door", ("doors",)), ("window", ("windows", "openDegree"))):
        values = condition.get(group)
        if not isinstance(values, dict):
            continue
        values = dict(values)
        for key in keys:
            items = values.get(key)
            if isinstance(items, list) and len(items) >= 2:
                values[key] = [items[1], items[0], *items[2:]]
        placed[group] = values
    return placed


def add_seat_roles(condition: dict[str, Any], drive_side: str | None, *, by_role: bool = False) -> dict[str, Any]:
    """Add seat.driver / seat.passenger aliases to a positional condition.

    The driver's seat is front-right on RHD cars and front-left on LHD cars.
    Defaults to RHD, which is what the seat entities assumed before.

    ``by_role`` is for the S07, whose REST data uses leftFront for the driver
    and rightFront for the passenger whatever the drive side: on an AU (RHD)
    S07 (2026-12-11) the driver ("master") command changed leftFront and the
    passenger ("copilot") command changed rightFront.
    """
    seat = condition.get("seat")
    if not isinstance(seat, dict):
        return condition
    # A parked S07 reports heatStatus / ventStatus -1 for "no reading" (seen on
    # an AU S07, 2026-12-14). Scrub negatives to None so the seat heater/vent
    # binary sensors read unknown, not "on", and the levels read unknown, not -1.
    seat = {position: _clean_seat_gears(value) for position, value in seat.items()}
    driver_left = by_role or (drive_side or "RHD").upper() == "LHD"
    driver_key, passenger_key = ("leftFront", "rightFront") if driver_left else ("rightFront", "leftFront")
    seat["driver"] = seat.get(driver_key) or {}
    seat["passenger"] = seat.get(passenger_key) or {}
    return {**condition, "seat": seat}


def _clean_seat_gears(value: Any) -> Any:
    """Replace a seat's negative heatStatus / ventStatus (the "no reading" value) with None."""
    if not isinstance(value, dict):
        return value
    cleaned = dict(value)
    for key in ("heatStatus", "ventStatus"):
        reading = cleaned.get(key)
        if isinstance(reading, int) and not isinstance(reading, bool) and reading < 0:
            cleaned[key] = None
    return cleaned


def _charge_minutes(value: Any) -> int | None:
    """Return remaining charge minutes; the app reports 8191 for "no estimate"."""
    minutes = _as_int(value)
    return None if minutes == _CHARGE_TIME_SENTINEL else minutes


def _sda_charge_status(
    raw: int | None, ac_amps: float | None, dc_amps: float | None, battery_amps: float | None
) -> int | None:
    """Translate the E07's BcuChrgSts into the shared charge status codes.

    The shared condition uses the S07 REST codes (1 = not charging, 6 = charging,
    0 = charge complete). The E07 reports a different enum: on an AU E07 a car
    charging at 7 kW reported 1, and 0 is idle. So any non-zero value means a
    charge session, which is confirmed by current when currents are reported
    (battery current is negative while charging into the pack). A session
    without any current is treated as complete. This enum is inferred from one
    car's report plus Sunek0/ha-deepal-alternative's rule that non-zero means
    charging.
    """
    if raw is None:
        return None
    if raw == 0:
        return 1
    currents = (ac_amps, dc_amps, battery_amps)
    if all(value is None for value in currents):
        return 6
    drawing = (
        (ac_amps or 0) > 1 or (dc_amps or 0) > 1 or (battery_amps is not None and battery_amps < -1)
    )
    return 6 if drawing else 0


def _sda_params_from_body(body: Any) -> dict[str, Any]:
    """Return the flat SDA signal object from a condition response, if any."""
    if not isinstance(body, dict):
        return {}
    candidates = [body]
    for key in ("data", "params"):
        value = body.get(key)
        if isinstance(value, dict):
            candidates.append(value)
    for candidate in reversed(candidates):
        if any(key in candidate for key in _SDA_SIGNAL_KEYS):
            return candidate
    return {}


def _sda_status(value: Any, closed_value: int = 2) -> int | None:
    """Map an SDA status signal to 1 (open) or 0 (closed), or None if it wasn't sent."""
    parsed = _as_int(value)
    if parsed is None:
        return None
    return 0 if parsed == closed_value else 1


def _sda_lock(value: Any) -> int | None:
    """Map an SDA lock signal to the REST convention (0 = locked).

    The E07 reports 2 while locked. Missing values stay unknown.
    """
    parsed = _as_int(value)
    if parsed is None:
        return None
    return 0 if parsed == 2 else 1


def door_locked(value: Any) -> bool | None:
    """Whether a door lock reads locked (0); None when missing or 3, "no reading"."""
    return None if value is None or value == 3 else value == 0


def _sda_gun_connected(value: int | None) -> bool | None:
    """Whether an E07 connector signal says plugged in: 0 and 1 mean no, as on the S07."""
    return None if value is None else value not in (0, 1)


def _tenths(value: Any) -> float | None:
    """Celsius from the car as the tenths of a degree the shared condition uses."""
    parsed = _as_float(value)
    return parsed * 10 if parsed is not None else None


def _max_known(*values: int | None) -> int | None:
    """The highest value the car sent, or None if it sent none of them."""
    return max((value for value in values if value is not None), default=None)


def _sda_condition_from_params(params: dict[str, Any], drive_side: str | None = None) -> dict[str, Any]:
    """Map flat SDA condition signals into the shared nested condition shape.

    Signal names and value conventions come from an app trace of a real E07, as
    documented in Sunek0/ha-deepal-alternative (MIT): status 2 means closed,
    lock 2 means locked, window positions are percentages with 0 closed.
    """
    soc = _percent_or_none(_as_int(params.get("VIUSocDisp")))
    if soc is None:
        raw_soc = _as_float(params.get("BcuSocDisp"))
        soc = _percent_or_none(round(raw_soc)) if raw_soc is not None else None
    ac_connected = _sda_gun_connected(_as_int(params.get("AcChrgCnctrSts")))
    dc_connected = _sda_gun_connected(_as_int(params.get("DcChrgCnctrSts")))
    battery_amps = _as_float(params.get("BcuBattI"))
    ac_amps = _as_float(params.get("ObcChrgInpAcIL1"))
    dc_amps = _as_float(params.get("ObcChrgDcI"))
    charge_status = _sda_charge_status(_as_int(params.get("BcuChrgSts")), ac_amps, dc_amps, battery_amps)
    # A charging car is connected whatever the connector signals say.
    cable_connected = True if charge_status == 6 or dc_connected else ac_connected
    charge_minutes = _charge_minutes(params.get("BcuChrgTiDisp"))
    door_left, door_right = _front_pair(
        _sda_status(params.get("DrvrDoorSts")),
        _sda_status(params.get("PassDoorSts")),
        drive_side,
        legacy_driver_left=True,
    )
    window_left, window_right = _front_pair(
        _as_int(params.get("DrvrWinPos")),
        _as_int(params.get("PassWinPos")),
        drive_side,
        legacy_driver_left=True,
    )
    seat_left, seat_right = _front_pair(
        {"heatStatus": _as_int(params.get("DrHeatGear")), "ventStatus": _as_int(params.get("DrVentGear"))},
        {"heatStatus": _as_int(params.get("PsgHeatGear")), "ventStatus": _as_int(params.get("PsgVentGear"))},
        drive_side,
        legacy_driver_left=True,
    )
    return {
        "lastUpdatedAt": int(time.time() * 1000),
        "vehicleStatus": {
            "soc": soc,
            "drvMileage": _as_int(params.get("VcuResiMilg")),
            "totalMileage": _as_float(params.get("CdcTotMilg")),
            "speed": _as_float(params.get("EspVehSpd")),
            "engineSts": _as_int(params.get("VcuRdySts")),
            "connectStatus": 1,
            "powerStatus": _as_int(params.get("BcmPwrStsFb")),
            "steeringWheelHeater": _as_int(params.get("SteeringHeat")),
        },
        "charge": {
            "chargeStatus": charge_status,
            "chargeConStatus": _gun_value(cable_connected),
            "dcChargeGunConnectStatus": _gun_value(dc_connected),
            # Battery current is negative while charging into the pack.
            "chargeCurrent": max(0.0, -battery_amps) if battery_amps is not None else None,
            "acChargeCurrent": ac_amps,
            "dcChargeCurrent": dc_amps,
            "remainChargeTime": charge_minutes,
            "maxSocPercent": _percent_or_none(_as_int(params.get("TboxSocChrgTarSet"))),
        },
        "door": {
            "doors": [
                door_left,
                door_right,
                _sda_status(params.get("LeReDoorSts")),
                _sda_status(params.get("RiReDoorSts")),
            ],
            "trunk": _sda_status(params.get("ObjStTypePLGDoorSt")),
            "hood": _sda_status(params.get("FrtGateSts")),
            "driverLock": _sda_lock(params.get("DrvrDoorLockLogicSts")),
            "passengerLock": _sda_lock(params.get("PassDoorLockLogicSts")),
        },
        "window": {
            "windows": [
                window_left,
                window_right,
                _as_int(params.get("LeReWinPos")),
                _as_int(params.get("RiReWinPos")),
            ],
        },
        "hvac": {
            "insideTemp": _tenths(params.get("ITMSAcIntT")),
            "remoteTemp": _tenths(params.get("ITMSDrvrAutT")),
            "acStatus": _as_int(params.get("ITMSACOnOff")),
            "insidePm25": _as_float(params.get("ITMSPm25InCarDens")),
            "insideAirQualityLevel": _as_int(params.get("ITMSAirQlyInCarLvl")),
            "defrostStatus": _as_int(params.get("ITMSFrntDefroster")),
        },
        "seat": {
            "leftFront": seat_left,
            "rightFront": seat_right,
            "leftBack": {
                "heatStatus": _as_int(params.get("RearLeHeatGear")),
                "ventStatus": _as_int(params.get("RearLeVentGear")),
            },
            "rightBack": {
                "heatStatus": _as_int(params.get("RearRiHeatGear")),
                "ventStatus": _as_int(params.get("RearRiVentGear")),
            },
        },
        "lamp": {
            "highBeam": _max_known(
                _as_int(params.get("HCM_LeHiBeSt")),
                _as_int(params.get("HCM_RiHiBeSt")),
            ),
            "lowBeam": _max_known(
                _as_int(params.get("HCM_LeLoBeSt")),
                _as_int(params.get("HCM_RiLoBeSt")),
            ),
        },
        "rawSda": params,
    }


def _signal_keys_used(function: Any) -> frozenset[str]:
    """Return the raw signal names a *_condition_from_params mapper reads.

    Used by diagnostics to show which signals the vehicle reports but no entity
    consumes yet.
    """
    tree = ast.parse(inspect.getsource(function))
    keys: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "get":
            args = node.args[:1]
        elif isinstance(func, ast.Name) and func.id == "_first":
            args = node.args[1:]
        else:
            continue
        keys.update(a.value for a in args if isinstance(a, ast.Constant) and isinstance(a.value, str))
    return frozenset(keys)


# Attribute names Home Assistant itself writes on a state; a signal with one of
# these names is skipped rather than allowed to overwrite it.
_RESERVED_ATTRIBUTES = frozenset(
    {"friendly_name", "icon", "entity_picture", "unit_of_measurement", "device_class", "state_class", "supported_features", "attribution"}
)


@functools.cache
def _sda_mapped_keys() -> frozenset[str]:
    return _signal_keys_used(_sda_condition_from_params)


#: S05 warning light signals (the ones mapped above plus the three that
#: glitch), and the power state that gates them: 2 is ready.
S05_WARNING_LIGHT_SIGNALS = frozenset(
    {
        "batt12VLightStatus",
        "tpmsLightStatus",
        "absLightStatus",
        "airBagLightStatus",
        "brakeFluidLightStatus",
        "brakeLightStatus",
        "epsLightStatus",
        "powerLimitLightStatus",
        "powerSystemLightStatus",
        "bcuBattSocLightStatus",
        "coolanTemperatureLightStatus",
    }
)
POWER_READY = 2


def drop_stale_warning_lights(accumulated: dict[str, Any], params: dict[str, Any]) -> None:
    """Forget light bits from before the car became ready.

    Within a session, pushes are merged. When a push moves the power state from
    off (or unknown) to ready, light bits it does not resend come from the wake
    self-test, so they are dropped rather than carried into the ready state.
    """
    incoming = _as_int(params.get("powerStatusFeedBack"))
    if incoming != POWER_READY:
        return
    if _as_int(accumulated.get("powerStatusFeedBack")) == POWER_READY:
        return
    for key in S05_WARNING_LIGHT_SIGNALS - params.keys():
        accumulated.pop(key, None)


@functools.cache
def _mqtt_mapped_keys() -> frozenset[str]:
    return _signal_keys_used(_mqtt_condition_from_params)


def _unmapped_attributes(raw: Any, mapped_keys: frozenset[str]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    redacted = _redact_signals(raw)
    return {
        str(key): redacted[key]
        for key in sorted(set(raw) - mapped_keys, key=str)
        if str(key) not in _RESERVED_ATTRIBUTES
    }


def sda_unmapped_attributes(raw: Any) -> dict[str, Any]:
    """Return the raw SDA signals no entity reads yet, as flat name -> value pairs.

    VIN, plate, location and ids are redacted. Used by the "SDA Data" sensor so
    signals that are not mapped yet are still visible in Home Assistant.
    """
    return _unmapped_attributes(raw, _sda_mapped_keys())


def mqtt_unmapped_attributes(raw: Any) -> dict[str, Any]:
    """Return the raw MQTT (S05) signals no entity reads yet, as flat name -> value pairs.

    Same idea as ``sda_unmapped_attributes``, for the S05's MQTT signals - VIN,
    plate, location and ids are redacted. Used by the "MQTT data" sensor.
    """
    return _unmapped_attributes(raw, _mqtt_mapped_keys())


def tlv_unmapped_attributes(raw: Any) -> dict[str, Any]:
    """Return the raw S07 (TLV) live MQTT signals no entity reads yet.

    Same as ``mqtt_unmapped_attributes``, but against the S07 overlay's much
    shorter list of mapped signals.
    """
    return _unmapped_attributes(raw, _TLV_MAPPED_KEYS)


def unmapped_signal_keys(raw: dict[str, Any], *, sda: bool, tlv: bool = False) -> list[str]:
    """Return raw signal names in ``raw`` that the condition mapper ignores."""
    if tlv:
        return sorted(set(raw) - _TLV_MAPPED_KEYS)
    mapper = _sda_condition_from_params if sda else _mqtt_condition_from_params
    return sorted(set(raw) - _signal_keys_used(mapper))


# S05 ChrgSts charging states, observed live on an S05 by moving the gun through
# every state (as documented by Sunek0/ha-deepal-alternative, MIT). Any other
# value is unknown and must not be translated into one. State 5 was seen with the
# wallbox disabled and the cable still connected: zero current, no estimate, so
# the charge stopped and the car is not charging.
# State 8 is the AC cable connected and waiting for the charge schedule
# (Sunek0/ha-deepal-alternative v1.9.2-b8): plugged in, not charging.
_CHARGE_STATES = (0, 1, 2, 3, 4, 5, 8)  # 0 not charging, 1 AC plugged, 2 DC plugged, 3 AC charging, 4 DC charging, 5 charge stopped, 8 AC waiting for schedule
_CHARGING_STATES = frozenset({3, 4})
_AC_GUN_STATES = frozenset({1, 3, 8})
_DC_GUN_STATES = frozenset({2, 4})
# The S05 reported 2538 A in BattDCChrgInCurr while parked after a DC session;
# nothing can approach this, so a reading outside 0..this is a glitch (DC peak ~480 A).
_MAX_CHARGE_CURRENT_A = 600.0
# The S05 PHEV published 400 A while charging at about 17-18 A (2026-11-13);
# its real peak is about 200 A (Sunek0/ha-deepal-alternative v1.9.2-b4).
_MAX_PHEV_CHARGE_CURRENT_A = 250.0


def is_phev_model_code(model_code: str | None) -> bool:
    """Whether an S05 model code is the PHEV: a HEV code that isn't a BEV one."""
    code = (model_code or "").upper()
    return "HEV" in code and "BEV" not in code


def _charge_state(value: Any) -> int | None:
    """Return the S05 charging state (0-5 or 8), or None when it is not one."""
    parsed = _as_int(value)
    return parsed if parsed in _CHARGE_STATES else None


def _mqtt_charge_status(state: int | None) -> int | None:
    """Translate an S05 charging state into the shared status codes (6 charging, 1 not)."""
    if state is None:
        return None
    return 6 if state in _CHARGING_STATES else 1


#: Below this the car is not taking charge, whatever its charging state says.
MIN_CHARGE_CURRENT_A = 0.5


def settle_charge_status(condition: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    """Correct an S05 "charging" state that stays on after the charge has ended.

    Ported from RaiAnsar/my-deepal (MIT). Their PK S05 reported charging state 3
    at 100 %, 0 A and 0 minutes left on 2026-12-13, and kept reporting it after
    it went to sleep. So the current decides: at 100 % with no current the
    charge is done. Below 100 % one read without current can be a blip, so a
    car that was charging with current stays "Charging" until the next read
    agrees. Only acts when the report carries a charging current.
    """
    charge = condition.get("charge")
    if not isinstance(charge, dict) or charge.get("chargeStatus") != 6:
        return condition
    current = charge.get("chargeCurrent")
    if not isinstance(current, int | float) or current >= MIN_CHARGE_CURRENT_A:
        return condition
    soc = (condition.get("vehicleStatus") or {}).get("soc")
    if not (isinstance(soc, int | float) and soc >= 100):
        before = (previous or {}).get("charge") or {}
        before_current = before.get("chargeCurrent")
        if (
            before.get("chargeStatus") == 6
            and isinstance(before_current, int | float)
            and before_current >= MIN_CHARGE_CURRENT_A
        ):
            return condition
    return {**condition, "charge": {**charge, "chargeStatus": 1, "remainChargeTime": 0}}


def _gun_code_connected(value: Any) -> bool | None:
    """A raw gun field: 0 not connected, 2+ connected, 1 ambiguous (returns None).

    Forks disagree about 1. One saw a live S05 report 1 with the cable in; another
    documents 1 as unplugged, and a PHEV can keep a stale 1 after unplugging. When
    the charging state does not identify the gun, treat 1 as unknown rather than
    guess either way.
    """
    code = _as_int(value)
    if code is None or code == 1:
        return None
    return code != 0


def _mqtt_gun_flags(state: int | None, ac_raw: Any, dc_raw: Any) -> tuple[bool | None, bool | None]:
    """Return (AC gun connected, DC gun connected).

    States 1-4 identify the gun and are authoritative. State 5 (charge stopped)
    means a cable is connected: DC if the raw DC field says so, otherwise AC. State
    0 means no cable. An unknown state doesn't say which gun, so the raw fields
    decide (see _gun_code_connected for the ambiguous 1).
    """
    if state in _AC_GUN_STATES | _DC_GUN_STATES:
        return state in _AC_GUN_STATES, state in _DC_GUN_STATES
    if state == 0:
        # Not charging and no cable, whatever the raw gun fields say: the S05
        # keeps acChargeGunConnectionState at a stale 1 after unplugging (the
        # BEV for 25+ minutes of driving, the PHEV for hours) until the next
        # plug/unplug (Sunek0/ha-deepal-alternative).
        return False, False
    if state == 5:
        dc = _gun_code_connected(dc_raw)
        return (False, True) if dc else (True, False)
    return _gun_code_connected(ac_raw), _gun_code_connected(dc_raw)


def _gun_value(connected: bool | None) -> int | None:
    """Shared plug code the entities expect: 3 means connected."""
    return None if connected is None else (3 if connected else 0)


def _clean_charge_current(value: Any, max_amps: float = _MAX_CHARGE_CURRENT_A) -> float | None:
    """Return a believable current as a positive magnitude in amps, or None for a glitch.

    The car uses the battery sign convention, so charging can read negative
    (e.g. -60.5 A on DC). The 2538 glitch is dropped whichever sign it has.
    """
    current = _as_float(value)
    if current is None or abs(current) > max_amps:
        return None
    return abs(current)


def _mqtt_charge_currents(
    ac_raw: Any, dc_raw: Any, state: int | None, max_amps: float = _MAX_CHARGE_CURRENT_A
) -> tuple[float | None, float | None, float | None]:
    """Return (AC, DC, active) charging current for one S05 report.

    The car keeps reporting the current of the charger it is not using, and
    publishes a glitch value after a DC session, so both fields are resolved
    against the charging state: the active mode's field is the charge current,
    the other is zeroed, and plugged-but-not-charging or unplugged report 0.
    Without a recognised state, the cleaned readings are kept and a non-zero one wins.
    """
    ac_reported = _as_float(ac_raw) is not None
    dc_reported = _as_float(dc_raw) is not None
    ac = _clean_charge_current(ac_raw, max_amps)
    dc = _clean_charge_current(dc_raw, max_amps)
    if state == 4:
        return (0.0 if ac_reported else None), dc, dc
    if state == 3:
        return ac, (0.0 if dc_reported else None), ac
    if state is not None:
        zero = 0.0 if (ac_reported or dc_reported) else None
        return (0.0 if ac_reported else None), (0.0 if dc_reported else None), zero
    active = ac if ac not in (None, 0) else dc
    if active is None and ac is not None:
        active = 0.0
    return ac, dc, active


def _humidity_percent(value: Any) -> float | None:
    """Cabin humidity in percent, for the S07 (the S05 sends absolute humidity).

    Zero is the car's "no reading" placeholder (Sunek0 saw it alternate with real
    values on a parked PHEV), and a cabin is never at 0%, so it is unknown.
    """
    humidity = _as_float(value)
    if humidity is None:
        return None
    if humidity > 100:
        humidity /= 10
    return humidity if 0 < humidity <= 100 else None


def absolute_humidity(value: Any) -> float | None:
    """S05 cabin humidity in g/m3. It is sent in tenths: 111 is 11.1 g/m3.

    Not a percentage: readings of 34-157 on real S05s at 23-28.5 C only make
    sense as g/m3 (Sunek0/ha-deepal-alternative and manuelem1984/dec_deepal).
    Zero is the "no reading" placeholder of a sleeping module.
    """
    raw = _as_float(value)
    return round(raw / 10, 1) if raw is not None and 0 < raw <= 1000 else None


def _relative_humidity(raw: Any, cabin_c: float | None) -> float | None:
    """Relative humidity (%) from the S05's raw reading and the cabin temperature (Magnus formula)."""
    absolute = absolute_humidity(raw)
    if absolute is None or cabin_c is None or not -45 <= cabin_c <= 85:
        return None
    saturation = 216.7 * 6.112 * math.exp(17.62 * cabin_c / (243.12 + cabin_c)) / (273.15 + cabin_c)
    return round(min(100.0, 100 * absolute / saturation), 1)


def _s05_seat_level(value: Any) -> int | None:
    """S05 seat gear over MQTT: 0-3, with 6 also meaning off. Anything else is no reading."""
    level = _as_int(value)
    if level == 6:
        return 0
    return level if level in (0, 1, 2, 3) else None


def _s05_steering_heat(value: Any) -> int | None:
    """S05 steering wheel heater over MQTT as 0/1: 2 is on, 1 and 0 are off (not a level)."""
    return {0: 0, 1: 0, 2: 1}.get(_as_int(value))


def clamp_ac_temperature(target_c: float) -> float:
    """Clamp an air-conditioning target to what the gateway accepts."""
    return min(AC_MAX_TEMP_C, max(AC_MIN_TEMP_C, float(target_c)))


def _mqtt_condition_from_params(
    params: dict[str, Any], drive_side: str | None = None, model_code: str | None = None
) -> dict[str, Any]:
    charge_state = _charge_state(params.get("ChrgSts"))
    ac_gun, dc_gun = _mqtt_gun_flags(
        charge_state,
        params.get("acChargeGunConnectionState"),
        _first(params, "dcDhargeGunConnectionState", "dcChargeGunConnectionState"),
    )
    ac_amps, dc_amps, active_amps = _mqtt_charge_currents(
        _first(params, "BattACChrgInCurr", "battACChrgInCurr"),
        _first(params, "BattDCChrgInCurr", "battDCChrgInCurr"),
        charge_state,
        _MAX_PHEV_CHARGE_CURRENT_A if is_phev_model_code(model_code) else _MAX_CHARGE_CURRENT_A,
    )
    door_left, door_right = _front_pair(
        _as_int(params.get("driverDoor")),
        _as_int(params.get("passengerDoor")),
        drive_side,
        legacy_driver_left=True,
    )
    window_left, window_right = _front_pair(
        _as_int(params.get("diverWindow")),
        _as_int(params.get("passengerWindow")),
        drive_side,
        legacy_driver_left=True,
    )
    seat_left, seat_right = _front_pair(
        {
            "level": _s05_seat_level(params.get("driverSeatHeatStatus")),
            "heatStatus": _s05_seat_level(params.get("driverSeatHeatStatus")),
            "ventStatus": _s05_seat_level(params.get("driverSeatAirStatus")),
        },
        {
            "level": _s05_seat_level(params.get("passengerSeatHeatStatus")),
            "heatStatus": _s05_seat_level(params.get("passengerSeatHeatStatus")),
            "ventStatus": _s05_seat_level(params.get("passengerSeatAirStatus")),
        },
        drive_side,
        legacy_driver_left=False,
    )
    latest = _first(params, "lastUpdatedTime", "lastUpdatedAt", "latestDate")
    condition: dict[str, Any] = {
        "lastUpdatedAt": _iso_to_millis(latest) or int(time.time() * 1000),
        "vehicleStatus": {
            "soc": _percent_or_none(_as_int(_first(params, "soc", "socDsp", "remainPower"))),
            "drvMileage": _as_int(_first(params, "remainedPowerMile", "totalResidualMileage")),
            "totalMileage": _as_float(params.get("totalOdometer")),
            # Unverified: field names from RaiAnsar/my-deepal (MIT), read there on
            # a PK S05. An AU S07 lists all three but sends "" (2026-12-16), so
            # they parse to None and gating never creates the sensors.
            "mileageYesterday": _as_float(params.get("totalMeterYesterday")),
            "tripMileage": _as_float(params.get("igniteCumulativeMileage")),
            "keyLowPower": _as_int(params.get("keyLowPower")),
            "engineSts": _as_int(params.get("engineStatus")),
            "connectStatus": 1,
            "powerStatus": _as_int(params.get("powerStatusFeedBack")),
            "epbSts": _as_int(params.get("electronichandbrakeStatus")),
            "steeringWheelHeater": _s05_steering_heat(params.get("steeringWheelHeating")),
            # HV battery insulation resistance (diagnostic). The unit is a guess
            # (the raw value is in the thousands, consistent with kOhm); reported
            # read-only, nothing acts on it.
            "insulateResistance": _as_int(params.get("insulateResistance")),
        },
        "hvac": {
            "insideTemp": _as_float(params.get("vehicleTemperature")) * 10
            if _as_float(params.get("vehicleTemperature")) is not None
            else None,
            "insideHumidity": _relative_humidity(
                params.get("innerHumidity"), _as_float(params.get("vehicleTemperature"))
            ),
            # Tenths of g/m3, for the sensor's attributes.
            "insideHumidityRaw": _as_float(params.get("innerHumidity")),
            "outsideTemp": _tenths(_first(params, "outsideTemperature", "externalTemperature")),
            "remoteTemp": _as_float(params.get("airConditioningSetTemperature")) * 10
            if _as_float(params.get("airConditioningSetTemperature")) is not None
            else None,
            "acStatus": _as_int(params.get("airStatus")),
            "defrostStatus": _as_int(params.get("frontDefrostStatus")),
            "insideAirQualityLevel": _as_int(params.get("airPurifierStatus")),
            "airRecycleStatus": _as_int(params.get("airRecycleStatus")),
            "fanLevel": _as_int(params.get("airConditioningHairRatings")),
        },
        "charge": {
            "chargeStatus": _mqtt_charge_status(charge_state),
            "chargeConStatus": _gun_value(ac_gun),
            "acChargeCurrent": ac_amps,
            "dcChargeCurrent": dc_amps,
            "chargeCurrent": active_amps,
            "remainChargeTime": _charge_minutes(params.get("chargDeltMins")),
            # The real payload misspells the DC gun key as "dcDharge...".
            "dcChargeGunConnectStatus": _gun_value(dc_gun),
            "chargeCoverStatus": _as_int(params.get("chargeCoverStatus")),
        },
        "door": {
            "doors": [
                door_left,
                door_right,
                _as_int(params.get("leftRearDoor")),
                _as_int(params.get("rightRearDoor")),
            ],
            "trunk": _as_int(params.get("trunk")),
            "hood": _as_int(_first(params, "hood", "hoodStatus")),
            "driverLock": _as_int(params.get("driverDoorLock")),
            "passengerLock": _as_int(params.get("passengerDoorLock")),
        },
        "window": {
            "windows": [
                window_left,
                window_right,
                _as_int(params.get("leftRearWindow")),
                _as_int(params.get("rightRearWindow")),
            ],
            "degrees": [
                _as_int(params.get("leftAnteriorWindowDegree")),
                _as_int(params.get("rightAnteriorWindowDegree")),
                _as_int(params.get("leftRearWindowDegree")),
                _as_int(params.get("rightRearWindowDegree")),
            ],
            "sunroofDegree": _percent_or_none(_as_int(params.get("skyWindowDegree"))),
        },
        "lamp": {
            "highBeam": _as_int(params.get("highBeam")),
            "lowBeam": _as_int(params.get("lowBeam")),
            "positionLamp": _as_int(params.get("positionLamp")),
            "frontFoglamp": _as_int(params.get("frontFoglamp")),
            "rearFoglamp": _as_int(params.get("rearFoglamp")),
            "leftTurn": _as_int(params.get("turnLndicatorLeft")),
            "rightTurn": _as_int(params.get("turnLndicatorRight")),
        },
        "tire": {
            "leftFront": {"pressure": _as_float(params.get("lfTyrePressure")), "warning": _as_int(params.get("lfPressureWarning"))},
            "rightFront": {"pressure": _as_float(params.get("rfTyrePressure")), "warning": _as_int(params.get("rfPressureWarning"))},
            "leftBack": {"pressure": _as_float(params.get("lrTyrePressure")), "warning": _as_int(params.get("lrPressureWarning"))},
            "rightBack": {"pressure": _as_float(params.get("rrTyrePressure")), "warning": _as_int(params.get("rrPressureWarning"))},
        },
        # S05 dashboard warning lights, 1 = lit (names and behaviour from
        # Sunek0/ha-deepal-alternative, MIT). The car raises them for a few
        # seconds while it wakes, so the binary sensors only trust a light that
        # stays on while the car is ready. Airbag, ABS and power steering are
        # left out: their bits glitch to 1 on a healthy car, so those sensors
        # read the REST vehicleStatus registers instead.
        "warningLights": {
            "battery12v": _as_int(params.get("batt12VLightStatus")),
            "tpms": _as_int(params.get("tpmsLightStatus")),
            "brakeFluid": _as_int(params.get("brakeFluidLightStatus")),
            "brake": _as_int(params.get("brakeLightStatus")),
            "powerLimit": _as_int(params.get("powerLimitLightStatus")),
            "powerSystem": _as_int(params.get("powerSystemLightStatus")),
            "tractionBatteryLow": _as_int(params.get("bcuBattSocLightStatus")),
            "coolantTemperature": _as_int(params.get("coolanTemperatureLightStatus")),
        },
        # S05 PHEV only; absent entirely on a BEV, so these stay unknown/hidden
        # there and on every other model. No tank-capacity field is known to
        # exist (Sunek0/ha-deepal-alternative, MIT, removed their own attempt
        # at one as always-unknown), so it isn't mapped here either.
        "fuel": {
            "levelPercent": _percent_or_none(_as_int(params.get("remainingFuel"))),
            "volumeL": _as_float(params.get("fuelLeftover")),
            "remainingRangeKm": _as_int(params.get("remainedOilMile")),
        },
        "seat": {
            "leftFront": seat_left,
            "rightFront": seat_right,
        },
        "rawMqtt": params,
    }
    if any(
        key in params
        for key in (
            "lat",
            "lng",
            "carLocationLatitude",
            "carLocationLongitude",
            "locationSwitch",
            "gpsTime",
        )
    ):
        condition["locationGeo"] = {
            "lat": _first(params, "lat", "carLocationLatitude"),
            "lng": _first(params, "lng", "carLocationLongitude"),
            "alti": params.get("alti"),
            "heading": params.get("heading"),
            "satNum": params.get("satNum"),
            "gpsTime": params.get("gpsTime"),
            "locationSwitch": params.get("locationSwitch"),
        }
    return condition


#: The vota firmware reads, by the name they are kept under.
VOTA_READS = {
    "current_version": "current-version",
    "latest_version": "latest-version",
    "upgrade_status": "get-upgrade-status",
}


#: S05 warning registers only REST has: airbag, ABS and power steering, 0 healthy.
S05_WARNING_REGISTERS = ("airBagSysStatus", "absAntiLockBrakingSysStatus", "powerSteeringSysStatus")


def s05_warning_registers(rest_condition: dict[str, Any]) -> dict[str, Any]:
    """Return the warning registers in an S05 REST condition.

    None are returned from a power state of 0: that is an old copy of a sleeping
    car (Sunek0/ha-deepal-alternative).
    """
    status = rest_condition.get("vehicleStatus")
    if not isinstance(status, dict) or _as_int(status.get("powerStatus")) == 0:
        return {}
    return {key: status[key] for key in S05_WARNING_REGISTERS if status.get(key) is not None}


def _drop_none(value: Any) -> Any:
    """Return a copy of a nested dict without None leaves or emptied dicts."""
    if not isinstance(value, dict):
        return value
    out = {}
    for key, item in value.items():
        item = _drop_none(item)
        if item is None or item == {}:
            continue
        out[key] = item
    return out


#: A live report holding nothing but these is a keep-alive: a parked AU S07 sent
#: one about every 4 minutes (2026-12-11). Not seen from an S05, but skipped
#: there too, where a push replaces the whole condition.
_KEEPALIVE_KEYS = frozenset({"latestDate", "connectStatus"})


#: Raw S07 (TLV) signals _tlv_condition_overlay maps. Listed explicitly: the
#: AST scan used for the other mappers misses keys looked up in loops.
_TLV_MAPPED_KEYS = frozenset(
    {
        "driverDoor",
        "passengerDoor",
        "leftRearDoor",
        "rightRearDoor",
        "driverDoorLock",
        "passengerDoorLock",
        "leftAnteriorWindowDegree",
        "rightAnteriorWindowDegree",
        "leftRearWindowDegree",
        "rightRearWindowDegree",
        "highBeam",
        "lowBeam",
        "positionLamp",
        "turnLndicatorLeft",
        "turnLndicatorRight",
        "lfTyrePressure",
        "rfTyrePressure",
        "lrTyrePressure",
        "rrTyrePressure",
        "remainedPowerMile",
        "totalOdometer",
        "vehicleSpeed",
        "soc",
        "socDsp",
        "chargeSoc",
        "chargDeltMins",
        "obcChrgInpAcI",
        "totalCurrent",
        "vehicleTemperature",
        "innerHumidity",
        "airConditioningSetTemperature",
        "lfPressureWarning",
        "rfPressureWarning",
        "lrPressureWarning",
        "rrPressureWarning",
        "hood",
        "energytrunk",
        "frontFoglamp",
        "rearFoglamp",
        "lat",
        "lng",
        "alti",
        "heading",
        "satNum",
        "gpsTime",
        "powerStatusFeedBack",
        "insulateResistance",
        "carStatus",
        "acChargeGunConnectionState",
        "dcDhargeGunConnectionState",
        "dcChargeGunConnectionState",
        # Read straight from the raw signals by Charging power, Battery power,
        # Cabin fan level and the climate mode.
        "totalVoltage",
        "frontReqWindLevel",
        "steeringWheelHeating",
    }
)


def _lit(value: Any) -> int | None:
    """1 for a lit S07 light, 0 for off, None for anything else (such as 3)."""
    number = _as_int(value)
    return number if number in (0, 1) else None


def _open_or_closed(value: Any) -> int | None:
    """1 for open, 0 for closed, None for anything else (such as 3)."""
    number = _as_int(value)
    return number if number in (0, 1) else None


def _live_charge_minutes(value: Any) -> int | None:
    """Minutes to full, or None for 0 and the 8191 "no estimate" placeholder."""
    minutes = _as_int(value)
    return minutes if minutes is not None and 0 < minutes < 8191 else None


def _live_car_status(value: Any) -> int | None:
    """Return the live carStatus when it is a Vehicle status code (1 or 2), else None."""
    status = _as_int(value)
    return status if status in (1, 2) else None


#: The S07's live ``batteryChargeStatus`` values; only 1 is charging.
LIVE_CHARGE_STATES = {0: "Not Charging", 1: "Charging", 2: "Charge Complete", 3: "Paused", 4: "Waiting"}


def _live_plug_state(params: dict[str, Any]) -> dict[str, Any]:
    """Translate the S07's live gun states onto the REST charge fields.

    Live gun states use 1 for connected where REST uses 3. Both 0 means
    nothing is plugged in: not charging, no time left, whatever REST still
    says. A gun at 1 marks only that gun connected; the charging status stays
    REST's. Anything else (missing, or another value) changes nothing.
    """
    ac = _as_int(params.get("acChargeGunConnectionState"))
    dc = _as_int(_first(params, "dcDhargeGunConnectionState", "dcChargeGunConnectionState"))
    if ac == 0 and dc == 0:
        return {"chargeConStatus": 0, "dcChargeGunConnectStatus": 0, "chargeStatus": 1, "remainChargeTime": 0}
    state: dict[str, Any] = {}
    if ac == 1:
        state["chargeConStatus"] = 3
    if dc == 1:
        state["dcChargeGunConnectStatus"] = 3
    # batteryChargeStatus is the live charging flag. On an AU S07 (2026-12-17,
    # 11 kW AC) it went 0 -> 1 with the 44 A current, while REST kept saying
    # chargeStatus 1 (not charging) for another 15 minutes. Only used with a gun
    # connected, so regenerative braking never reads as charging. The values
    # follow the Deepal-platform enum Sunek0/ha-mazda-6e-cx6e (MIT) labels:
    # 0 not charging, 1 charging, 2 completed, 3 paused, 4 waiting. 3 was
    # seen on an AU S07 (2026-12-17) at each solar pause of an AC charge and
    # at unplugging, then 0 once the charger gave up; 2 and 4 not yet seen.
    charging = _as_int(params.get("batteryChargeStatus"))
    if state and charging in LIVE_CHARGE_STATES:
        state["chargeStatus"] = 6 if charging == 1 else 1
    return state


def _tlv_condition_overlay(params: dict[str, Any], drive_side: str | None = None) -> dict[str, Any]:
    """Map S07 (TLV) live MQTT signals onto the REST condition shape.

    Only fields whose MQTT value was checked against the REST condition on a
    real AU S07 (2026-12) are mapped; everything else keeps coming from the
    REST poll. Deliberately left out because the encodings differ from REST:
    ``trunk`` (MQTT 3 while REST said 0), the seat heat/vent levels (6 vs 0),
    the rear door locks (3) and
    ``chargeStatus`` (1 while REST said 6). The gun states are translated (see
    ``_live_plug_state``): on an AU S07 (2026-12-11) REST still said charging,
    gun connected and 89 minutes left after unplugging and driving off, while
    both live gun states said 0.
    Signals missing from a report are left out, so a partial delta never
    blanks a REST value. Every raw signal is also passed on as ``rawMqtt``, so
    the "MQTT data" sensor and diagnostics show the ones not mapped yet.
    """
    door_left, door_right = _front_pair(
        _as_int(params.get("driverDoor")),
        _as_int(params.get("passengerDoor")),
        drive_side,
        legacy_driver_left=True,
    )
    # "left" is the driver's window and "right" the passenger's, whatever the
    # drive side: on an AU (RHD) S07 leftAnterior moved with driverDoor and
    # rightAnterior with passengerDoor every time (2026-12-14 to 23).
    window_left, window_right = _front_pair(
        _as_int(params.get("leftAnteriorWindowDegree")),
        _as_int(params.get("rightAnteriorWindowDegree")),
        drive_side,
        legacy_driver_left=True,
    )
    degrees = [
        window_left,
        window_right,
        _as_int(params.get("leftRearWindowDegree")),
        _as_int(params.get("rightRearWindowDegree")),
    ]
    # The window sensors and buttons read ``windows`` (0 closed), which has the
    # same order as the degrees. Without this they waited for the REST poll.
    window: dict[str, Any] = {}
    if all(degree is not None and 0 <= degree <= 100 for degree in degrees):
        window = {"openDegree": degrees, "windows": [1 if degree else 0 for degree in degrees]}
    doors = [door_left, door_right, _as_int(params.get("leftRearDoor")), _as_int(params.get("rightRearDoor"))]
    # A push with no GPS fix carries lat/lng 0 and satNum 0 (seen on the AU S07
    # since 2026-12-14). Omit locationGeo entirely in that case so the deep
    # merge keeps the last good position instead of overwriting it with 0,0,
    # which _gps_coordinates would then read as unknown.
    push_lat = _as_float(params.get("lat"))
    push_lng = _as_float(params.get("lng"))
    location_geo: dict[str, Any] | None = {
        "lat": push_lat,
        "lng": push_lng,
        "alti": _as_float(params.get("alti")),
        "heading": _as_float(params.get("heading")),
        "satNum": _as_int(params.get("satNum")),
        "gpsTime": params.get("gpsTime"),
    }
    if (push_lat in (None, 0.0)) and (push_lng in (None, 0.0)):
        location_geo = None
    overlay = {
        "vehicleStatus": {
            "drvMileage": _as_int(params.get("remainedPowerMile")),
            "totalMileage": _as_float(params.get("totalOdometer")),
            "powerStatus": _as_int(params.get("powerStatusFeedBack")),
            # Live 1 is off and 2 is on (REST: 0 and 1). Seen on an AU S07
            # (2026-12-11): it went to 2 two seconds after the heater command.
            "steeringWheelHeater": {1: 0, 2: 1}.get(_as_int(params.get("steeringWheelHeating"))),
            # Beta: carStatus uses REST's Vehicle status codes (1 = in use,
            # 2 = parked). On an AU S07 (2026-12-11) it read 1 at the end of a
            # drive while the poll still said 2, and 2 when parked or only
            # just switched on. Anything else is left to the poll.
            "status": _live_car_status(params.get("carStatus")),
            # Beta, unconfirmed: only ever seen as 0.0 on a parked car. REST
            # has no speed at all, so this is the S07's only source.
            "speed": _as_float(params.get("vehicleSpeed")),
            # Checked while AC charging (2026-12-11): soc and socDsp both 67
            # while the slower REST poll still said 66.
            "soc": _percent_or_none(_as_int(_first(params, "socDsp", "soc"))),
        },
        # Checked against REST while AC charging on a 10.4 kW wallbox and again
        # at about 4.7 kW (2026-12-11). Each live value tracked its REST field.
        "charge": {
            "soc": _percent_or_none(_as_int(_first(params, "socDsp", "soc"))),
            # chargeSoc 90 = REST maxSocPercent 90 (the charge limit).
            "maxSocPercent": _percent_or_none(_as_int(params.get("chargeSoc"))),
            # chargDeltMins 141 / 98 vs REST remainChargeTime 144 / 100.
            "remainChargeTime": _live_charge_minutes(params.get("chargDeltMins")),
            # obcChrgInpAcI 43.6 / 20.7 vs REST acChargeCurrent 43.7 / 22.5.
            "acChargeCurrent": _as_float(params.get("obcChrgInpAcI")),
            # totalCurrent -27.4 / -12.5 vs REST dcChargeCurrent -27.4 / -13.5:
            # the pack current behind the Battery current sensor.
            "dcChargeCurrent": _as_float(params.get("totalCurrent")),
            **_live_plug_state(params),
        },
        "door": {
            "doors": doors if None not in doors else None,
            "driverLock": _as_int(params.get("driverDoorLock")),
            "passengerLock": _as_int(params.get("passengerDoorLock")),
            # Beta: 0 while closed on a parked AU S07; REST has neither.
            # "hood" is the key the S05 mapping already uses.
            "hood": _as_int(params.get("hood")),
            # The powered rear boot (its Chinese name says so): on an AU S07 it
            # opened with REST's trunk 9 times out of 9 (2026-12-18 and 24), up
            # to a minute sooner. The live "trunk" itself is always 3. Anything
            # but 0 or 1, like the 3 sent for a few seconds after closing,
            # keeps the last reading.
            "trunk": _open_or_closed(params.get("energytrunk")),
        },
        "window": window,
        "lamp": {
            "highBeam": _as_int(params.get("highBeam")),
            "lowBeam": _as_int(params.get("lowBeam")),
            "positionLamp": _as_int(params.get("positionLamp")),
            "leftTurn": _as_int(params.get("turnLndicatorLeft")),
            "rightTurn": _as_int(params.get("turnLndicatorRight")),
            # Same keys as the S05 mapping, so one sensor serves both.
            "frontFoglamp": _as_int(params.get("frontFoglamp")),
            "rearFoglamp": _as_int(params.get("rearFoglamp")),
        },
        "tire": {
            position: {"pressure": _as_float(params.get(key)), "warning": _as_int(params.get(warning))}
            for position, key, warning in (
                ("leftFront", "lfTyrePressure", "lfPressureWarning"),
                ("rightFront", "rfTyrePressure", "rfPressureWarning"),
                ("leftBack", "lrTyrePressure", "lrPressureWarning"),
                ("rightBack", "rrTyrePressure", "rrPressureWarning"),
            )
        },
        # environmentalTemp is not mapped: it read 155 in every report while a
        # weather station at the same place went from 16 to 35 C (2026-12-11),
        # so it isn't the outside temperature. It stays on the MQTT data sensor.
        "hvac": {
            # vehicleTemperature 22 / 27 = REST insideTemp 220 / 270 (tenths);
            # innerHumidity 22 = REST insideHumidity 22; the set temperature
            # 18 = REST remoteTemp 180.
            "insideTemp": _tenths(params.get("vehicleTemperature")),
            "insideHumidity": _humidity_percent(params.get("innerHumidity")),
            "remoteTemp": _tenths(params.get("airConditioningSetTemperature")),
        },
        # Beta: the S05's dashboard light names. The S07 hasn't been seen to
        # send them; if it does, only 1 counts as lit (it uses 3 for "no
        # reading" elsewhere). Kept off the mapped list so the raw values stay
        # on the MQTT data sensor.
        "warningLights": {
            "battery12v": _lit(params.get("batt12VLightStatus")),
            "tpms": _lit(params.get("tpmsLightStatus")),
            "brakeFluid": _lit(params.get("brakeFluidLightStatus")),
            "brake": _lit(params.get("brakeLightStatus")),
            "powerLimit": _lit(params.get("powerLimitLightStatus")),
            "powerSystem": _lit(params.get("powerSystemLightStatus")),
            "tractionBatteryLow": _lit(params.get("bcuBattSocLightStatus")),
            "coolantTemperature": _lit(params.get("coolanTemperatureLightStatus")),
        },
        # Checked 2026-12-11: the pushed position matches REST locationGeo to
        # within 4 m, as plain degrees. REST keeps locationSwitch. A no-fix push
        # (location_geo None) drops the key so the last position is kept.
        "locationGeo": location_geo,
        "rawMqtt": dict(params),
    }
    return _drop_none(overlay)


def merge_condition(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Return ``base`` with ``overlay`` deep-merged on top (dicts merge, other values replace)."""
    merged = dict(base)
    for key, value in overlay.items():
        current = merged.get(key)
        merged[key] = merge_condition(current, value) if isinstance(current, dict) and isinstance(value, dict) else value
    return merged


class DeepalApiError(Exception):
    """Base API error."""


class DeepalAuthError(DeepalApiError):
    """Authentication failed or token expired."""


class DeepalCommandAuthError(DeepalAuthError):
    """Remote command key/session authentication failed."""


class DeepalCommandNotReady(DeepalApiError):
    """Remote command prerequisites are missing."""


#: Changan codes meaning "slow down". 033: code requested too often. 051: too
#: many attempts, seen after repeated email-code requests; the account is
#: blocked from new codes for a while.
RATE_LIMIT_CODES = frozenset({"CAC_1_1_01_033", "CAC_1_1_01_051"})


class DeepalRateLimitError(DeepalApiError):
    """The API rate-limited the request."""

    def __init__(self, message: str = "", *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds the gateway asked us to wait, if it said


class DeepalSessionInvalidated(DeepalApiError):
    """The gateway says the session token is invalid or expired (recognised by its message).

    Deliberately not a DeepalAuthError: raised from the CA bootstrap, where an
    account the gateway always rejects would otherwise be pushed into a re-login
    loop (and the rate limits that come with repeated logins). The coordinator
    refreshes the session once and otherwise falls back.
    """


def parse_retry_after(value: Any, now: datetime | None = None) -> float | None:
    """Parse an HTTP Retry-After header: delta-seconds or an HTTP date.

    Returns the positive seconds to wait, or None if missing, unparseable, not
    finite, or already in the past.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            return None
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - (now or datetime.now(UTC))).total_seconds()
    return seconds if math.isfinite(seconds) and seconds > 0 else None


def _exception_for_http_error(status: int, headers: Any, path: str) -> DeepalApiError:
    """Map an HTTP error status to the exception to raise."""
    if status in (401, 403):
        return DeepalAuthError(f"Deepal auth failed: HTTP {status}")
    if status == 429:
        retry_after = parse_retry_after(headers.get("Retry-After") if headers is not None else None)
        return DeepalRateLimitError(f"Deepal rate limit: HTTP 429 for {path}", retry_after=retry_after)
    return DeepalApiError(f"Deepal HTTP error {status} for {path}")


def is_transient_error(err: Exception) -> bool:
    """Whether a failed request was a network, server or rate-limit hiccup.

    Not a gateway answer about the request itself (a wrong PIN, a rejected
    command, an expired session), which retrying would not change.
    """
    if isinstance(err, DeepalRateLimitError):
        return True
    if isinstance(err, DeepalAuthError | DeepalSessionInvalidated):
        return False
    if isinstance(err.__cause__, ClientError | TimeoutError):
        return True
    return str(err).startswith(("Deepal HTTP error", "Deepal request failed", "Unexpected Deepal response"))


def _session_invalid_message(message: Any) -> bool:
    """Whether a gateway message says the session token is invalid/expired.

    Matches the live "invalided token" wording. The command rcToken is excluded:
    the command flow handles that on its own.
    """
    lowered = str(message or "").lower()
    if "rctoken" in lowered:
        return False
    return "token" in lowered and any(marker in lowered for marker in ("invalid", "expired"))


@dataclass(slots=True)
class DeepalTokens:
    """Token bundle returned by the app login flow."""

    access_token: str
    refresh_token: str | None = None


class DeepalClient:
    """Minimal client for captured Deepal cloud endpoints."""

    #: Whether the car's humidity is absolute (S05) rather than a percentage.
    #: Set by the coordinator, like drive_side, once the car is known.
    absolute_humidity: bool = False
    #: How many polls and commands hold or want the one MQTT connection.
    _mqtt_exclusive_users: int = 0
    #: The broker's TLS settings, once loaded (see _mqtt_tls_context).
    _tls_context: ssl.SSLContext | None = None
    #: Set to end the current live connection early (see end_live_session).
    _mqtt_live_stop: bool = False

    def __init__(
        self,
        session: ClientSession,
        *,
        access_token: str,
        refresh_token: str | None,
        country: str,
        language: str,
        app_version: str,
        device_id: str,
        private_key_pem: str | None = None,
        enable_commands: bool = False,
        enable_api_logging: bool = False,
        rc_token: str | None = None,
        control_pin: str | None = None,
        cac_token: str | None = None,
        ca_token_kind: str | None = None,
        user_id: str | None = None,
        app_id: str = APP_ID_DEEPAL,
    ) -> None:
        self._session = session
        self.app_id = app_id or APP_ID_DEEPAL
        self.tokens = DeepalTokens(access_token, refresh_token)
        self.country = country
        # Route requests to the cluster that homes this account. Non-default
        # regions (e.g. AU -> Singapore) also use a different gateway prefix.
        region = region_for_country(country)
        self.base_url = region["base_url"]
        self.sda_base_url = region["sda_base_url"]
        self.ca_base_url = region.get("ca_base_url", CA_BASE_URL)
        self.gateway_prefix = region["gateway"]
        self.language = language
        self.app_version = app_version
        self.device_id = device_id
        self.enable_commands = enable_commands
        self.enable_api_logging = enable_api_logging
        # Redacted copies of recent REST/MQTT exchanges, kept only while API
        # logging is on, so a user can send one Download diagnostics file
        # instead of digging through the Home Assistant log.
        self.api_capture: deque[dict[str, Any]] = deque(maxlen=API_CAPTURE_MAX)
        self.rc_token = rc_token
        self.control_pin = control_pin
        self.cac_token = cac_token
        self.user_id = user_id
        self.last_mqtt_topics: list[dict[str, Any]] | None = None
        self.last_mqtt_request_test: dict[str, Any] | None = None
        self.last_sda_mqtt_probe: dict[str, Any] | None = None
        self.last_mqtt_model_code: str | None = None
        # The broker only accepts one connection per client id (the device's
        # own did), and every MQTT path - the periodic poll, a command, and
        # the live session - connects with the same one. This lock makes that
        # exclusive; the live session alone also watches the Event below so a
        # waiting poll or command isn't stuck behind its full ~4-minute cycle.
        self._mqtt_connection_lock = asyncio.Lock()
        self._mqtt_exclusive_requested = asyncio.Event()
        # Which login token the CA gateway accepted last (see _ca_tsp_tokens).
        self.ca_token_kind = ca_token_kind
        self.on_ca_token_kind: Callable[[str], None] | None = None
        # Called after _post refreshes an expired bearer token outside the poll
        # (on APP_1_1_02_004/005), so the coordinator can persist the new tokens
        # to the config entry. The lock coalesces concurrent refreshes so a burst
        # of expired-token answers triggers one refresh, not one per request.
        self.on_tokens_refreshed: Callable[[], None] | None = None
        self._token_refresh_lock = asyncio.Lock()
        # CA bootstrap results reused across MQTT sessions (see MQTT_*_TTL).
        self._mqtt_config_cache: dict[str, tuple[dict[str, Any], float]] = {}
        self._mqtt_token_cache: tuple[str, float] | None = None
        # "RHD"/"LHD" from the vehicle list; set by the coordinator.
        self.drive_side: str | None = None
        self._private_key = self._load_private_key(private_key_pem) if private_key_pem else None

    def _capture(self, event: str, *, signals: Any = None, **fields: Any) -> None:
        """Keep a redacted record of one exchange while API logging is on.

        ``fields`` go through the same redaction as the debug log; raw vehicle
        ``signals`` use the exact-key rules so legitimate signal names survive.
        """
        if not getattr(self, "enable_api_logging", False):
            return
        if getattr(self, "api_capture", None) is None:
            self.api_capture = deque(maxlen=API_CAPTURE_MAX)
        record: dict[str, Any] = {"at": datetime.now(UTC).isoformat(timespec="milliseconds"), "event": event}
        record.update(_redact_for_log(fields))
        if signals is not None:
            record["signals"] = _redact_signals(signals)
        self.api_capture.append(record)

    @property
    def commands_available(self) -> bool:
        """Return whether this client has enough material to call control endpoints."""
        return bool(self.enable_commands and self._private_key and (self.rc_token or self.control_pin))

    @property
    def commands_enabled(self) -> bool:
        """Return whether signed non-PIN remote commands can be sent."""
        return bool(self.enable_commands and self._private_key)

    @staticmethod
    def generate_login_keypair() -> tuple[str, str]:
        """Generate the RSA keypair used by the app login/signing flow."""
        key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        private_pem = key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode()
        public_pem = key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
        pub_body = "\n".join(
            line for line in public_pem.splitlines() if "BEGIN" not in line and "END" not in line
        ) + "\n"
        return private_pem, pub_body

    @staticmethod
    def _load_private_key(private_key_pem: str):
        return serialization.load_pem_private_key(private_key_pem.encode(), password=None)

    @staticmethod
    def encrypt_request_value(value: str) -> str:
        """Encrypt mobile/password/control-PIN values like the Android app."""
        public_key = serialization.load_der_public_key(base64.b64decode(REQUEST_ENCRYPTION_PUBLIC_KEY))
        ciphertext = public_key.encrypt(value.encode(), padding.PKCS1v15())
        return base64.b64encode(ciphertext).decode()

    def _headers(self, *, include_auth: bool = True) -> dict[str, str]:
        headers = {
            "authorization": "",
            "appid": self.app_id,
            "language": self.language,
            "appversion": self.app_version,
            "apptype": "Android",
            "devicetype": "samsung",
            "deviceid": self.device_id,
            "selectcountry": self.country,
            "x-os-version": "9",
            "accept-language": self.language,
            "content-type": "application/json; charset=UTF-8",
            "user-agent": "okhttp/4.12.0",
        }
        if include_auth and self.tokens.access_token:
            headers["authorization"] = (
                f"{self.tokens.access_token}|{self.cac_token}"
                if self.cac_token and "|" not in self.tokens.access_token
                else self.tokens.access_token
            )
            if self.cac_token:
                # Newer app builds also echo the cacToken in these two
                # headers on car-control/security-code requests. Confirmed
                # from a live capture of the current iOS app (2026-09) - not
                # present when this integration was first reverse-engineered.
                headers["X-Tsp-User-Token"] = self.cac_token
                headers["X-VCS-User-Token"] = self.cac_token
        return headers

    async def _post(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        include_auth: bool = True,
        base_url: str | None = None,
        method: str = "POST",
        query: dict[str, Any] | None = None,
        header_overrides: dict[str, str] | None = None,
        return_body: bool = False,
        retry: bool = True,
        allow_token_refresh: bool = True,
    ) -> Any:
        if base_url is None:
            base_url = self.base_url
        # Endpoint paths embed the default European gateway prefix; rewrite the
        # leading segment for regions that front the same services elsewhere.
        if self.gateway_prefix != DEFAULT_GATEWAY and path.startswith(DEFAULT_GATEWAY + "/"):
            path = self.gateway_prefix + path[len(DEFAULT_GATEWAY):]
        url = f"{base_url}{path}"
        headers = self._headers(include_auth=include_auth)
        if header_overrides:
            headers.update(header_overrides)
        token_before = getattr(getattr(self, "tokens", None), "access_token", None)
        started_at = time.monotonic()
        request_payload = payload or {}
        if self.enable_api_logging:
            _LOGGER.debug(
                "Deepal API debug request path=%s headers=%s payload=%s",
                path,
                _safe_log_headers(headers),
                _redact_for_log(request_payload),
            )
            self._capture("rest_request", method=method, path=path, payload=request_payload)
        request_body = json.dumps(request_payload, separators=(",", ":"), ensure_ascii=False)

        # Retry only on transient, network-level failures (timeouts, connection
        # resets, brief cloud-gateway blips) - ported from the original repo's
        # fix for periodic "unavailable" entities caused by single-shot request
        # failures. HTTP-level errors (auth, 4xx/5xx) are not retried here since
        # they're not transient and retrying serves no purpose.
        attempts = 3 if retry else 1
        last_transient_err: Exception | None = None
        for attempt in range(attempts):
            try:
                async with self._session.request(
                    method,
                    url,
                    data=request_body if method == "POST" else None,
                    params=query,
                    headers=headers,
                    timeout=30,
                ) as resp:
                    status = resp.status
                    resp.raise_for_status()
                    try:
                        body = await resp.json(content_type=None)
                    except ValueError as err:
                        # Not JSON, such as a maintenance web page.
                        self._capture("rest_bad_response", path=path, status=status)
                        raise DeepalApiError(f"Unexpected Deepal response for {path}: not JSON") from err
                break
            except ClientResponseError as err:
                if self.enable_api_logging:
                    _LOGGER.debug(
                        "Deepal API debug HTTP error path=%s status=%s elapsed=%.3fs error=%s",
                        path,
                        err.status,
                        time.monotonic() - started_at,
                        type(err).__name__,
                    )
                    self._capture("rest_http_error", path=path, status=err.status)
                raise _exception_for_http_error(err.status, getattr(err, "headers", None), path) from err
            except (ClientError, TimeoutError) as err:
                last_transient_err = err
                if self.enable_api_logging:
                    _LOGGER.debug(
                        "Deepal API debug request error path=%s attempt=%d elapsed=%.3fs error=%s",
                        path,
                        attempt + 1,
                        time.monotonic() - started_at,
                        type(err).__name__,
                    )
                    self._capture("rest_request_error", path=path, attempt=attempt + 1, error=type(err).__name__)
                if attempt < attempts - 1:
                    _LOGGER.debug(
                        "Deepal: request to %s failed (attempt %d/%d): %s - retrying",
                        path,
                        attempt + 1,
                        attempts,
                        err,
                    )
                    await asyncio.sleep(2)
                    continue
                raise DeepalApiError(f"Deepal request failed for {path} after {attempts} attempt(s): {err}") from err
        else:
            # Should be unreachable (the loop either breaks or raises), but keep
            # this as a safety net so a logic slip here fails loudly, not silently.
            raise DeepalApiError(f"Deepal request failed for {path}: {last_transient_err}")

        if self.enable_api_logging:
            _LOGGER.debug(
                "Deepal API debug response path=%s status=%s elapsed=%.3fs body=%s",
                path,
                status,
                time.monotonic() - started_at,
                _redact_for_log(_without_serial(path, body)),
            )
            self._capture(
                "rest_response",
                path=path,
                status=status,
                elapsed_ms=round((time.monotonic() - started_at) * 1000),
                body=_without_serial(path, body),
            )

        if not isinstance(body, dict):
            raise DeepalApiError(f"Unexpected Deepal response for {path}: {type(body).__name__}")
        if body.get("success") is False:
            code = body.get("code")
            msg = body.get("msg")
            if str(code) in RATE_LIMIT_CODES:
                raise DeepalRateLimitError(f"Deepal rate limit: {code} {msg}")
            if path.endswith("/serial-no/get") and str(code) == "COMMON_1_1_01_001":
                raise DeepalCommandAuthError(
                    "Deepal remote command signing was rejected. Reauthenticate the integration to register a new command key."
                )
            if code and (
                "AUTH" in str(code).upper()
                or str(code).startswith("401")
                or str(code) == "APP_1_1_02_004"
                or str(code) == "APP_1_1_02_005"
            ):
                # APP_1_1_02_004/005 mean the bearer token has expired. Outside
                # the poll (commands, the PIN check, the test services and the
                # diagnostics probes) nothing else refreshes it, so refresh once
                # and retry here. Other auth codes are not token-expiry, so a
                # refresh would not help: raise straight away.
                expired = str(code) in ("APP_1_1_02_004", "APP_1_1_02_005")
                if expired and allow_token_refresh and self.tokens.refresh_token and await self._refresh_bearer_token(token_before):
                    return await self._post(
                        path,
                        payload,
                        include_auth=include_auth,
                        base_url=base_url,
                        method=method,
                        query=query,
                        header_overrides=header_overrides,
                        return_body=return_body,
                        retry=retry,
                        allow_token_refresh=False,
                    )
                raise DeepalAuthError(f"Deepal auth failed: {code} {msg}")
            if _session_invalid_message(msg):
                raise DeepalSessionInvalidated(f"Deepal API error for {path}: {code} {msg}")
            raise DeepalApiError(f"Deepal API error for {path}: {code} {msg}")
        return body if return_body else body.get("data")

    def _ca_tsp_tokens(self) -> dict[str, str]:
        """Tokens that may be accepted as the CA gateway's X-Tsp-User-Token.

        Accounts differ: for some the gateway wants the cacToken, for others the
        access-token half of the login token, and for an AU (ASEAN) account only
        the full login token exactly as stored (``Bearer <access>|<cac>``) was
        accepted. The cacToken (what this client has always sent) comes first.
        """
        full = (self.tokens.access_token or "").strip()
        access = full.removeprefix("Bearer ").partition("|")[0].strip()
        tokens: dict[str, str] = {}
        for kind, token in (("cac", self.cac_token), ("access", access), ("full", full)):
            if token and token not in tokens.values():
                tokens[kind] = token
        return tokens

    async def _post_ca(self, path: str, payload: dict[str, Any] | None = None) -> Any:
        """POST to the CA gateway used by MQTT setup endpoints.

        If the gateway rejects the user token (``APIGW_`` errors such as
        "invalided token"), try the other candidate tokens once each and remember
        which kind works. The kind is saved, not the token, so it still applies
        after a restart or a token refresh. Idea from danperks/ha-deepal.
        """
        tokens = self._ca_tsp_tokens()
        ordered = sorted(tokens.items(), key=lambda item: item[0] != self.ca_token_kind)
        if not ordered:
            return await self._post(path, payload, base_url=self.ca_base_url)
        for index, (kind, token) in enumerate(ordered):
            try:
                data = await self._post(
                    path,
                    payload,
                    base_url=self.ca_base_url,
                    header_overrides={"X-Tsp-User-Token": token, "X-VCS-User-Token": token},
                )
            except DeepalAuthError:
                raise
            except DeepalApiError as err:
                if "APIGW_" not in str(err) or index == len(ordered) - 1:
                    raise
                continue
            if kind != self.ca_token_kind:
                self.ca_token_kind = kind
                if self.on_ca_token_kind is not None:
                    self.on_ca_token_kind(kind)
            return data
        raise DeepalApiError("No token is available for the CA gateway")  # pragma: no cover

    async def _refresh_bearer_token(self, stale_access_token: str | None) -> bool:
        """Refresh the bearer token for the _post expired-token retry.

        If another task has already refreshed (the stored token no longer matches
        the one the failed request used), skip the refresh and let the caller
        retry with the fresh token. Returns whether a usable token is now in place; a
        failed refresh returns False so the caller raises the original auth error.
        """
        if (self.tokens.access_token or "") != (stale_access_token or ""):
            return True
        try:
            await self.refresh_tokens()
        except DeepalApiError:
            return False
        if self.on_tokens_refreshed is not None:
            self.on_tokens_refreshed()
        return True

    async def refresh_tokens(self) -> DeepalTokens:
        """Refresh the bearer token using the captured app endpoint.

        One at a time: the poll, a command and the live session can all find
        the token expired at once, and a second refresh would send a refresh
        token the first one has already used. A caller that waited while
        another one refreshed uses that result.
        """
        before = self.tokens.access_token
        async with self._token_refresh_lock:
            if self.tokens.access_token != before:
                return self.tokens
            return await self._refresh_tokens_locked()

    async def _refresh_tokens_locked(self) -> DeepalTokens:
        if not self.tokens.refresh_token:
            raise DeepalAuthError("No refresh token is available")
        data = await self._post(
            "/intl-app-gw/intl-app-auth/api/auth/refresh-token",
            {"refreshToken": self.tokens.refresh_token},
            allow_token_refresh=False,
        )
        if not isinstance(data, dict) or not data.get("token"):
            raise DeepalAuthError("Refresh response did not include a token")
        self.tokens = DeepalTokens(str(data["token"]), data.get("refreshToken") or self.tokens.refresh_token)
        if data.get("cacToken"):
            self.cac_token = data.get("cacToken")
        return self.tokens

    async def authorize_qr_code(self, qr_code_or_url: str) -> dict[str, Any]:
        """Authorise a head-unit location-permission QR code.

        The car shows a QR from Privacy -> Location permission. Scanning it in
        the official app is two signed posts and does not use the control
        PIN. ``_post`` rewrites ``/intl-app-gw/`` for regional accounts such
        as AU. Ported from danperks/ha-deepal.
        """
        try:
            qr_code = extract_qr_code(qr_code_or_url)
        except ValueError as err:
            raise DeepalApiError(str(err)) from err
        scan_data = await self._post(
            "/intl-app-gw/intl-app-user/api/qr-code/tmp-auth/scan",
            {"qrCode": qr_code},
            retry=False,
        )
        confirm_data = await self._post(
            "/intl-app-gw/intl-app-user/api/qr-code/tmp-auth/confirm",
            {"qrCode": qr_code},
            retry=False,
        )
        return {"qr_code": qr_code, "scan": scan_data, "confirm": confirm_data}

    async def send_auth_code(self, *, country_code: str, mobile: str) -> None:
        """Request an SMS login code."""
        await self._post(
            "/intl-app-gw/intl-app-auth/api/login/send-auth-code",
            {
                "countryCode": country_code,
                "mobile": self.encrypt_request_value(mobile),
            },
            include_auth=False,
        )

    async def send_email_auth_code(self, *, email: str) -> None:
        """Request an email login code."""
        await self._post(
            "/intl-app-gw/intl-app-auth/api/login/email-send-auth-code",
            {
                "type": "0",
                "email": self.encrypt_request_value(email),
            },
            include_auth=False,
        )

    async def login_by_mobile_code(
        self,
        *,
        country_code: str,
        mobile: str,
        auth_code: str,
        sales_country: str,
        pub_key: str,
    ) -> dict[str, Any]:
        """Login using SMS code and a generated command-signing public key."""
        data = await self._post(
            "/intl-app-gw/intl-app-auth/api/login/login-by-mobile-code",
            {
                "authCode": auth_code,
                "countryCode": country_code,
                "mobile": self.encrypt_request_value(mobile),
                "salesCountry": sales_country,
                "pubKey": pub_key,
            },
            include_auth=False,
        )
        if not isinstance(data, dict) or not data.get("token"):
            raise DeepalAuthError("Login response did not include a token")
        self.tokens = DeepalTokens(str(data["token"]), data.get("refreshToken"))
        self.cac_token = data.get("cacToken")
        return data

    async def login_by_email_code(
        self,
        *,
        email: str,
        auth_code: str,
        sales_country: str,
        pub_key: str,
    ) -> dict[str, Any]:
        """Login using an email verification code and a generated command-signing public key."""
        data = await self._post(
            "/intl-app-gw/intl-app-auth/api/login/email-code-in",
            {
                "authCode": auth_code,
                "salesCountry": sales_country,
                "email": self.encrypt_request_value(email),
                "pubKey": pub_key,
            },
            include_auth=False,
        )
        if not isinstance(data, dict) or not data.get("token"):
            raise DeepalAuthError("Login response did not include a token")
        self.tokens = DeepalTokens(str(data["token"]), data.get("refreshToken"))
        self.cac_token = data.get("cacToken")
        return data

    async def login_by_password(
        self,
        *,
        account: str,
        password: str,
        sales_country: str,
        pub_key: str,
        country_code: str | None = None,
    ) -> dict[str, Any]:
        """Experimental: log in with a password, by email or mobile number.

        The app has both routes (``email-pass-in`` and ``login-by-pwd``), but the
        request body is not known for sure. The fields follow the code logins
        next to them, as in Sunek0/ha-deepal-alternative (MIT), where this is
        also unverified. The account and password are RSA-encrypted like the
        app does, and the password is never stored.
        """
        if "@" in account:
            path = "/intl-app-gw/intl-app-auth/api/login/email-pass-in"
            body: dict[str, Any] = {"email": self.encrypt_request_value(account)}
        else:
            path = "/intl-app-gw/intl-app-auth/api/login/login-by-pwd"
            body = {"countryCode": country_code, "mobile": self.encrypt_request_value(account)}
        body.update(
            {
                "password": self.encrypt_request_value(password),
                "salesCountry": sales_country,
                "pubKey": pub_key,
            }
        )
        data = await self._post(path, body, include_auth=False)
        if not isinstance(data, dict) or not data.get("token"):
            raise DeepalAuthError("Login response did not include a token")
        self.tokens = DeepalTokens(str(data["token"]), data.get("refreshToken"))
        self.cac_token = data.get("cacToken")
        return data

    async def vehicles(self) -> list[dict[str, Any]]:
        data = await self._post("/intl-app-gw/intl-app-user/api/car/vehicles")
        return data if isinstance(data, list) else []

    async def condition(self, vehicle_id: str) -> dict[str, Any]:
        payload = {
            "vechileCriteria": {
                "seat": "1",
                "door": "1",
                "hvac": "1",
                "charge": "1",
                "lamp": "1",
                "window": "1",
                "tire": "1",
                "vehicleStatus": "1",
                # Fuel for a PHEV or range extender (EREV). Asked of every car,
                # as Sunek0/ha-deepal-alternative does: a BEV sends none back,
                # and the fuel entities only appear once real readings arrive.
                "fuel": "1",
            },
            "vehicleId": vehicle_id,
        }
        data = await self._post("/intl-app-gw/intl-app-car-condition/api/vehicle/condition", payload)
        data = data if isinstance(data, dict) else {}
        fuel = _rest_fuel(data.get("fuel"))
        if fuel:
            data["fuel"] = fuel
        else:
            data.pop("fuel", None)
        hvac = data.get("hvac")
        if isinstance(hvac, dict) and "insideHumidity" in hvac:
            if self.absolute_humidity:
                raw, inside = _as_float(hvac["insideHumidity"]), _as_float(hvac.get("insideTemp"))
                hvac["insideHumidityRaw"] = raw
                hvac["insideHumidity"] = _relative_humidity(raw, inside / 10 if inside is not None else None)
            else:
                hvac["insideHumidity"] = _humidity_percent(hvac["insideHumidity"])
        return data

    async def probe_function_config(self, vehicle_id: str, *, v2: bool = False) -> Any:
        """Read-only probe of the app's per-vehicle feature list (diagnostics only).

        The official app (v1.12.0) calls ``vehicle/function-config`` and a ``/v2``
        variant, which list the functions a car supports. Confirmed on an S07:
        v1 takes ``{"vehicleId"}`` and returns the feature codes under ``confList``;
        v2 is a 404. The result is reported in the diagnostics download, and the
        front defrost switch (``switch.py``) is only created when a ``confList``
        code contains "defrost". Code names differ between cars (``FrontDefrostSW``,
        ``#frontDefrost``), so match loosely.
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

    async def _probe_app_apigw(
        self,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        method: str = "POST",
        query: dict[str, Any] | None = None,
    ) -> Any:
        """Call an ``/app-apigw`` user-service on the SDA host (diagnostics only).

        The overseas 2.0 app serves the OTA (vota), health-check, smart-trip,
        cloud-setting and vot-api-server endpoints under ``/app-apigw``. On an AU
        S07 the CA host rejected both the TSP and the app token for these with
        ``APIGW_-1_7_01_004 invalided token``, while the SDA host already answers
        the other ``/app-apigw`` calls with the composite login token. So these
        are tried the same way ``sda_condition`` and ``probe_sda`` are: the SDA
        host, with the composite token in ``X-Tsp-User-Token``.
        """
        base = getattr(self, "sda_base_url", None)
        if not base:
            raise DeepalApiError("No SDA host configured for the app-apigw user services")
        token = (self._headers().get("authorization") or "").removeprefix("Bearer ").strip()
        overrides = {"Accept-Encoding": "identity"}
        if token:
            overrides["X-Tsp-User-Token"] = token
        return await self._post(
            path,
            payload,
            base_url=base,
            method=method,
            query=query,
            header_overrides=overrides,
        )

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

    async def ota_current_version(self, vehicle_id: str) -> str | None:
        """Fetch the car's currently installed firmware version string.

        The official app (v1.12.0) calls ``ota/current-version`` next to
        ``ota/get-upgrade-status``, which this integration already uses for
        the OTA sensor block. Confirmed on a real S07: returns
        ``{"prettyVersion": "Deepal OS 2.5.2.1"}``. Used for the device's
        ``sw_version`` - closes the gap noted since 0.4.5 that the OTA sensor
        has no explicit version number.
        """
        path = "/intl-app-gw/intl-app-user/api/ota/current-version"
        data = await self._post(path, {"vehicleId": int(vehicle_id)})
        return data.get("prettyVersion") if isinstance(data, dict) else None

    async def ota_status(self, vehicle_id: str) -> dict[str, Any]:
        """Fetch OTA (over-the-air) firmware update status. Ported from the
        original BeauGiles/ha-deepal repo's get_ota_status."""
        data = await self._post(
            "/intl-app-gw/intl-app-user/api/ota/get-upgrade-status",
            {"vehicleId": int(vehicle_id)},
        )
        return data if isinstance(data, dict) else {}

    async def ota_vota(self, vin: str | None) -> dict[str, Any]:
        """Fetch the 2.0 vota OTA firmware info by VIN (SDA host, ``/app-apigw``).

        The overseas 2.0 app serves a richer OTA backend than
        ``ota/get-upgrade-status``: installed and latest version strings,
        install / issue dates, estimated install time, upgrade state and
        progress, and multi-language release notes. Confirmed on the AU S07
        (beta29). This reads the three GETs the firmware ``update`` entity
        needs; the ``upgrade`` / ``upgrade-cancel`` writes are never sent.

        Returns ``{current_version, latest_version, upgrade_status}`` with
        whatever succeeded: a read that failed has no key. Raises :class:`DeepalApiError` only if every read
        fails, so the coordinator can keep showing the last good values.
        """
        if not vin:
            raise DeepalApiError("No VIN available for the vota OTA service")
        base = "/app-apigw/ota-service/api/vota/v1/firmware/changan"
        out: dict[str, Any] = {}
        failures = 0
        answers = await asyncio.gather(
            *(self._probe_app_apigw(f"{base}/{leaf}", method="GET", query={"vin": vin}) for leaf in VOTA_READS.values()),
            return_exceptions=True,
        )
        for name, answer in zip(VOTA_READS, answers, strict=True):
            if isinstance(answer, DeepalApiError):
                failures += 1
            elif isinstance(answer, BaseException):
                raise answer
            else:
                out[name] = answer
        if failures == len(VOTA_READS):
            raise DeepalApiError("vota OTA service returned no data")
        return out

    async def sda_condition(self, vehicle_id: str) -> dict[str, Any]:
        """Fetch the condition of an SDA-MQTT vehicle (Deepal E07) over REST.

        The official app reads it with a GET on the SDA gateway, passing the
        login token without the "Bearer " prefix. The flat SDA signal object is
        mapped into the shared condition shape. Request shape and signal
        mapping follow Sunek0/ha-deepal-alternative (MIT).
        """
        # The SDA host takes the same composite login token the intl hosts get
        # in the Authorization header (access|cac), minus the "Bearer " prefix.
        token = (self._headers().get("authorization") or "").removeprefix("Bearer ").strip()
        overrides = {"Accept-Encoding": "identity"}
        if token:
            overrides["X-Tsp-User-Token"] = token
        last_error: DeepalApiError | None = None
        for key in ("car_id", "carId", "vehicleId"):
            try:
                body = await self._post(
                    SDA_CONDITION_PATH,
                    base_url=self.sda_base_url,
                    method="GET",
                    query={key: vehicle_id},
                    header_overrides=overrides,
                    return_body=True,
                )
            except DeepalAuthError:
                raise
            except DeepalApiError as err:
                last_error = err
                continue
            params = _sda_params_from_body(body)
            if params:
                condition = _sda_condition_from_params(params, self.drive_side)
                # No car timestamp is known in this response, so keep the time
                # the data last changed rather than the time of this poll.
                last = getattr(self, "_sda_last_change", None)
                if last is not None and last[0] == params:
                    condition["lastUpdatedAt"] = last[1]
                else:
                    self._sda_last_change = (params, condition["lastUpdatedAt"])
                return condition
            last_error = DeepalApiError(
                "SDA condition response had no recognised signals; "
                f"top-level keys: {sorted(body) if isinstance(body, dict) else type(body).__name__}"
            )
        raise last_error or DeepalApiError("SDA condition did not return vehicle condition")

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

    def end_live_session(self) -> None:
        """End the current live connection within a few seconds; the caller's loop reconnects."""
        self._mqtt_live_stop = True

    async def mqtt_live_condition_stream(
        self,
        vehicle_id: str,
        on_condition: Callable[[dict[str, Any]], None],
        *,
        duration: float = MQTT_LIVE_SESSION_DURATION,
        tlv: bool = False,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        """Keep one MQTT connection open and push every condition update.

        Runs for approximately ``duration`` seconds then returns normally, so
        the caller can simply call this again in a loop for a continuous live
        session (see coordinator's live MQTT session). ``on_condition`` is
        called with a merged condition dict each time the car reports enough
        new data to be worth a push.

        Literal ``MQTT`` vehicles (S05), and with ``tlv`` the S07: then it only
        listens (no condition request is published) and ``on_condition`` gets
        a partial overlay for the REST condition (see _tlv_condition_overlay)
        rather than a full condition. Not meant for an SDA-MQTT (E07) vehicle,
        which this integration has no evidence supports it.
        """
        self._mqtt_live_stop = False
        if not self.user_id:
            raise DeepalApiError("MQTT telemetry requires user id; reauthenticate the integration")
        try:
            config = await self._mqtt_config(vehicle_id)
            token = await self._mqtt_token()
            await self._mqtt_read_condition_stream(
                config, token, on_condition, duration, tlv=tlv, on_event=on_event
            )
        except DeepalApiError:
            self._invalidate_mqtt_caches()
            raise

    async def mqtt_condition(self, vehicle_id: str) -> dict[str, Any]:
        """Fetch and decrypt condition data from the MQTT telemetry path."""
        if not self.user_id:
            raise DeepalApiError("MQTT telemetry requires user id; reauthenticate the integration")

        try:
            config = await self._mqtt_config(vehicle_id)
            token = await self._mqtt_token()
            condition = await self._mqtt_read_condition(config, token)
            if not condition:
                raise DeepalApiError("MQTT telemetry did not return vehicle condition")
        except DeepalApiError:
            # Whatever failed, do not keep reusing a bootstrap that may be stale.
            self._invalidate_mqtt_caches()
            raise
        except (OSError, EOFError) as err:
            # A timeout (an OSError too), a refused or a dropped connection.
            # As a DeepalApiError the coordinator falls back to REST.
            self._invalidate_mqtt_caches()
            raise DeepalApiError(f"MQTT telemetry got no answer: {type(err).__name__}: {err}") from err
        return condition

    async def probe_mqtt_condition_request(self, vehicle_id: str) -> dict[str, Any]:
        """Ask the car for its condition once over MQTT and report what happened.

        Diagnostics only, started by a button, never on a schedule. Sends the same
        ``properties/get/req`` the S05 poll uses, which the S07 path otherwise
        never sends, then listens for up to about 18 seconds. Takes the one MQTT
        connection, so a live session cycle pauses meanwhile. Reports timings,
        topics without device IDs and signal names only, no values. Never raises.
        """
        trace: dict[str, Any] = {"started_at": datetime.now(UTC).isoformat(timespec="seconds")}
        try:
            if not self.user_id:
                raise DeepalApiError("MQTT requires user id; reauthenticate the integration")
            config = await self._mqtt_config(vehicle_id)
            token = await self._mqtt_token()
            condition = await self._mqtt_read_condition(config, token, trace=trace)
            if "get_res_after_s" in trace:
                trace["result"] = "reply"
            else:
                trace["result"] = "pushes only" if condition else "no data"
        except TimeoutError as err:
            if "request_sent_after_s" in trace:
                # The listen window ran out with nothing more to read: that is
                # the end of the test, not a failure. Only a timeout before the
                # request went out (connecting or logging in) is an error.
                if "get_res_after_s" in trace:
                    trace["result"] = "reply" if trace.get("get_res_signals") else "empty reply, no report"
                else:
                    trace["result"] = "no reply"
            else:
                self._invalidate_mqtt_caches()
                trace["result"] = "error"
                trace["error"] = f"{type(err).__name__}: {err}"
        except Exception as err:  # noqa: BLE001 - diagnostics must never fail
            self._invalidate_mqtt_caches()
            trace["result"] = "error"
            trace["error"] = f"{type(err).__name__}: {err}"
        if "messages" in trace:
            trace["messages"] = trace["messages"][:20]
        self.last_mqtt_request_test = trace
        return trace

    async def mqtt_wake(self, vehicle_id: str) -> str:
        """Wake an MQTT vehicle so it publishes a fresh report.

        Uses the same TxWakeup request that precedes MQTT commands (validated on
        an S05). It moves nothing on the car but can drain the 12 V battery if
        overused, so callers must throttle it.
        """
        return await self._mqtt_command(
            vehicle_id,
            service_code="TxWakeup",
            method="Cnr_ReWakeup",
            params={},
            wake_only=True,
        )

    async def mqtt_control_doors(self, *, vehicle_id: str, open_value: bool) -> str:
        """Lock or unlock an MQTT-backed vehicle."""
        return await self._mqtt_command(
            vehicle_id,
            service_code="Door_Lock",
            method="Cnr_RR_ObjDrv",
            params={"MotCtrl": _S05_UNLOCK if open_value else _S05_LOCK},
        )

    async def mqtt_control_windows(self, *, vehicle_id: str, open_value: bool) -> str:
        """Open or close all windows on an MQTT-backed vehicle."""
        return await self._mqtt_command(
            vehicle_id,
            service_code="CarWin",
            method="Cnr_WinAllCtrl",
            params={
                "MotCtrlPos": _S05_POSITION_OPEN if open_value else _S05_POSITION_CLOSED
            },
        )

    async def mqtt_control_trunk(self, *, vehicle_id: str, open_value: bool) -> str:
        """Open or close the boot on an MQTT-backed vehicle."""
        return await self._mqtt_command(
            vehicle_id,
            service_code="TailGateDrv",
            method="Cnr_TailGateDrv_ReqSt",
            params={
                "ReqTypeDoor": _S05_OPEN if open_value else _S05_CLOSE,
                "TarPosnPerc": _S05_POSITION_OPEN
                if open_value
                else _S05_POSITION_CLOSED,
            },
        )

    async def mqtt_control_air_conditioner(
        self, *, vehicle_id: str, enabled: bool, target_temp_c: float
    ) -> str:
        """Start or stop cabin climate on an MQTT-backed vehicle.

        Turning it on sends the driver-zone setpoint plus the remote run
        timer; turning it off sends ``Cnr_AllAcOff`` with no parameters.
        Ported from danperks/ha-deepal; "limited live use" there, not
        verified on a car here.
        """
        if enabled:
            return await self._mqtt_command(
                vehicle_id,
                service_code="AC",
                method="Cnr_DrACTemp",
                params={"ACTempSet": float(target_temp_c), "SetTime": _S05_REMOTE_RUN_MINUTES},
            )
        return await self._mqtt_command(
            vehicle_id, service_code="AC", method="Cnr_AllAcOff", params={}
        )

    async def mqtt_control_seat_heat(self, *, vehicle_id: str, driver: bool, level: int) -> str:
        """Set a front seat heater on an MQTT-backed vehicle. Level 0 is off.

        Ported from danperks/ha-deepal; not verified on a car here.
        """
        return await self._mqtt_command(
            vehicle_id,
            service_code="Seat",
            method="Cnr_DrSeatHeat" if driver else "Cnr_PsgSeatHeat",
            params={"SeatHeat": int(level), "SetTime": _S05_REMOTE_RUN_MINUTES},
        )

    async def mqtt_control_seat_vent(self, *, vehicle_id: str, driver: bool, level: int) -> str:
        """Set front seat ventilation on an MQTT-backed vehicle. Level 0 is off.

        Ported from danperks/ha-deepal; not verified on a car here.
        """
        return await self._mqtt_command(
            vehicle_id,
            service_code="Seat",
            method="Cnr_DrSeatVent" if driver else "Cnr_PsgSeatVent",
            params={"SeatVent": int(level), "SetTime": _S05_REMOTE_RUN_MINUTES},
        )

    async def mqtt_control_steering_wheel_heat(self, *, vehicle_id: str, open_value: bool) -> str:
        """Turn steering-wheel heat on or off on an MQTT-backed vehicle.

        Ported from danperks/ha-deepal; not verified on a car here.
        """
        return await self._mqtt_command(
            vehicle_id,
            service_code="TxSteering",
            method="Cnr_TxSteeringHeat",
            params={"SteeringHeat": _S05_STEERING_ON if open_value else _S05_STEERING_OFF},
        )

    def _invalidate_mqtt_caches(self) -> None:
        """Drop the cached CA bootstrap (after a failure, or when the session changes)."""
        self._mqtt_config_cache.clear()
        self._mqtt_token_cache = None

    @asynccontextmanager
    async def _mqtt_exclusive_connection(self) -> AsyncIterator[None]:
        """Hold the one allowed MQTT connection for the periodic poll or a command.

        Sets _mqtt_exclusive_requested first, so a live session cycle already
        in progress notices it (within MQTT_LIVE_YIELD_CHECK seconds, see
        _mqtt_read_condition_stream) and ends that cycle early instead of
        holding the connection lock for its full ~4-minute budget. Cleared once
        the last user is done, so the live session's next cycle is free to
        proceed; a poll finishing must not cancel a waiting command's request.
        """
        self._mqtt_exclusive_users += 1
        self._mqtt_exclusive_requested.set()
        try:
            async with self._mqtt_connection_lock:
                yield
        finally:
            self._mqtt_exclusive_users -= 1
            if not self._mqtt_exclusive_users:
                self._mqtt_exclusive_requested.clear()

    async def _mqtt_config(self, vehicle_id: str, *, force: bool = False) -> dict[str, Any]:
        """Return the CA connection configuration, reused for MQTT_CONFIG_TTL seconds.

        If the legacy route is rejected, the app's alternate route
        (appGetCarConfFunc) is tried once; it is only used if it carries the
        connection info. Routes recovered from the app by
        Sunek0/ha-deepal-alternative (MIT).
        """
        cached = self._mqtt_config_cache.get(vehicle_id)
        if not force and cached is not None and time.monotonic() < cached[1]:
            return cached[0]
        self._mqtt_config_cache.pop(vehicle_id, None)
        payload = {
            "deviceId": self.device_id,
            "carId": vehicle_id,
            "deviceType": 1,
            "confTimestamp": 0,
            "deviceTimestamp": str(int(time.time() * 1000)),
        }
        try:
            data = await self._post_ca("/user-apigw/vot-connect-conf-center/api/device/getConnConf", payload)
        except (DeepalRateLimitError, DeepalAuthError):
            raise
        except DeepalApiError as err:
            data = await self._mqtt_config_alternate(payload, err)
        if not isinstance(data, dict):
            raise DeepalApiError("Unexpected MQTT config response")
        self._mqtt_config_cache[vehicle_id] = (data, time.monotonic() + MQTT_CONFIG_TTL)
        return data

    async def _mqtt_config_alternate(self, payload: dict[str, Any], original: DeepalApiError) -> Any:
        """Try the app's alternate connection-config route; re-raise the original error if it fails."""
        try:
            data = await self._post_ca("/user-apigw/vot-connect-conf-center/api/device/appGetCarConfFunc", payload)
        except (DeepalRateLimitError, DeepalAuthError):
            raise
        except DeepalApiError:
            raise original from None
        if not isinstance(data, dict) or "mqttConnectionInfos" not in data:
            raise original
        _LOGGER.warning("getConnConf failed (%s); using the app's alternate configuration route", original)
        return data

    async def _mqtt_token(self, *, force: bool = False) -> str:
        """Return the MQTT auth token, reused for MQTT_TOKEN_TTL seconds (account level)."""
        cached = self._mqtt_token_cache
        if not force and cached is not None and time.monotonic() < cached[1]:
            return cached[0]
        self._mqtt_token_cache = None
        payload = {"userId": self.user_id}
        try:
            data = await self._post_ca("/user-apigw/vot-connect-auth-center/api/auth/getAuthTokenByUserId", payload)
        except (DeepalRateLimitError, DeepalAuthError):
            raise
        except DeepalApiError as err:
            data = await self._mqtt_token_alternate(payload, err)
        if not isinstance(data, dict) or not data.get("authToken"):
            raise DeepalApiError("MQTT auth response did not include authToken")
        token = str(data["authToken"])
        self._mqtt_token_cache = (token, time.monotonic() + MQTT_TOKEN_TTL)
        return token

    async def _mqtt_token_alternate(self, payload: dict[str, Any], original: DeepalApiError) -> Any:
        """Try the app's alternate token route; re-raise the original error if it fails."""
        try:
            data = await self._post_ca("/app-apigw/vot-auth/api/token/getAuthTokenByUserId", payload)
        except (DeepalRateLimitError, DeepalAuthError):
            raise
        except DeepalApiError:
            raise original from None
        if not isinstance(data, dict) or not data.get("authToken"):
            raise original
        _LOGGER.warning("getAuthTokenByUserId failed (%s); using the app's alternate token route", original)
        return data

    async def _mqtt_command(
        self,
        vehicle_id: str,
        *,
        service_code: str,
        method: str,
        params: dict[str, Any],
        wake_only: bool = False,
        encrypted: bool = True,
        skip_pin: bool = False,
    ) -> str:
        """Run one MQTT command exchange, dropping the cached CA bootstrap if it fails."""
        try:
            return await self._mqtt_command_exchange(
                vehicle_id,
                service_code=service_code,
                method=method,
                params=params,
                wake_only=wake_only,
                encrypted=encrypted,
                skip_pin=skip_pin,
            )
        except DeepalApiError:
            self._invalidate_mqtt_caches()
            raise
        except (OSError, EOFError) as err:
            self._invalidate_mqtt_caches()
            raise DeepalApiError(
                f"The MQTT connection failed, so the command may or may not have run: {type(err).__name__}: {err}"
            ) from err

    async def _mqtt_command_exchange(
        self,
        vehicle_id: str,
        *,
        service_code: str,
        method: str,
        params: dict[str, Any],
        wake_only: bool = False,
        encrypted: bool = True,
        skip_pin: bool = False,
    ) -> str:
        """Wake the vehicle, publish one command, and wait for its broker response.

        The wake-up request does not move any vehicle component. The requested
        physical command is deliberately published exactly once: a lost
        acknowledgement must not cause a second physical action. With
        ``wake_only`` the exchange stops after the wake request is answered and
        no command (and no control PIN) is involved. With ``encrypted`` off the
        wake and command go out in the plain envelope (``e=0``) the S07 pushes in.

        The published command is signed with the per-session ``secret_key`` from
        the broker handshake, not the control PIN or an rcToken, so ``skip_pin``
        fires one without the ``check_control_code`` precondition. It is only for
        the test harness, to learn whether the S07 acts on MQTT when the control
        PIN gate (``security-code/get-status``) refuses; the car may still want
        an unlocked session before it acts.
        """
        if not wake_only:
            if not self.commands_available:
                raise DeepalCommandNotReady(
                    "Remote commands require explicit enablement and a control PIN"
                )
            if self.control_pin and not skip_pin:
                await self.check_control_code(self.control_pin)

        config = await self._mqtt_config(vehicle_id)
        token = await self._mqtt_token()
        route = self._mqtt_command_route(config)
        if not all(
            (route.host, route.login_topic, route.login_did, route.request_topic, route.response_topic, route.device_did)
        ):
            raise DeepalApiError("MQTT config did not include command topics")
        login_did, device_did = route.login_did, route.device_did
        command_pub_topic, command_res_topic = route.request_topic, route.response_topic

        async with self._mqtt_exclusive_connection():
            try:
                async with self._mqtt_session(route, token) as (reader, writer):
                    wake_req_id: str | None = None
                    command_req_id: str | None = None
                    secret_key: str | None = None
                    deadline = time.monotonic() + 45
                    while time.monotonic() < deadline:
                        first, body = await asyncio.wait_for(
                            _mqtt_read_packet(reader),
                            timeout=max(1, deadline - time.monotonic()),
                        )
                        message = await _mqtt_receive(writer, first, body)
                        if message is None:
                            continue
                        topic, payload = message

                        if secret_key is None:
                            secret_key = self._mqtt_secret_from_payload(payload)
                            if secret_key:
                                wake_req_id = self._mqtt_req_id(device_did)
                                wake_request = self._mqtt_command_request_payload(
                                    device_did,
                                    login_did,
                                    secret_key,
                                    wake_req_id,
                                    service_code="TxWakeup",
                                    method="Cnr_ReWakeup",
                                    params={},
                                    encrypted=encrypted,
                                )
                                writer.write(
                                    _mqtt_publish_packet(command_pub_topic, wake_request)
                                )
                                await writer.drain()
                            continue

                        if topic != command_res_topic:
                            continue

                        response_req_id = _mqtt_payload_req_id(payload)
                        if response_req_id == wake_req_id and command_req_id is None:
                            if self.enable_api_logging:
                                _LOGGER.debug(
                                    "Deepal MQTT debug response phase=wake body=%s",
                                    _redact_for_log(
                                        _mqtt_command_response_log_view(
                                            payload, secret_key, wake_req_id
                                        )
                                    ),
                                )
                            # A car that is already awake may reject the redundant wake
                            # request. Either response proves the wake request was
                            # processed, so proceed with the user's command once.
                            if wake_only:
                                return wake_req_id
                            await asyncio.sleep(_MQTT_WAKE_SETTLE_SECONDS)
                            command_req_id = self._mqtt_req_id(device_did)
                            request = self._mqtt_command_request_payload(
                                device_did,
                                login_did,
                                secret_key,
                                command_req_id,
                                service_code=service_code,
                                method=method,
                                params=params,
                                encrypted=encrypted,
                            )
                            writer.write(_mqtt_publish_packet(command_pub_topic, request))
                            await writer.drain()
                            continue

                        if command_req_id is None or response_req_id != command_req_id:
                            continue
                        if self.enable_api_logging:
                            _LOGGER.debug(
                                "Deepal MQTT debug request phase=command service=%s method=%s params=%s",
                                service_code,
                                method,
                                _redact_for_log(params),
                            )
                            _LOGGER.debug(
                                "Deepal MQTT debug response phase=command body=%s",
                                _redact_for_log(
                                    _mqtt_command_response_log_view(
                                        payload, secret_key, command_req_id
                                    )
                                ),
                            )
                        error = _mqtt_command_result_error(payload, secret_key, command_req_id)
                        if error:
                            raise DeepalApiError(f"MQTT command failed: {error}")
                        return command_req_id

                    raise DeepalApiError(
                        "MQTT command timed out without a correlated response"
                    )
            except TimeoutError as err:
                raise DeepalApiError(
                    "MQTT command timed out without a correlated response"
                ) from err

    async def _mqtt_read_condition(
        self, config: dict[str, Any], token: str, *, trace: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        route = self._mqtt_condition_route(config)
        login_did, device_did, properties_get_topic = route.login_did, route.device_did, route.request_topic
        complete = all((route.host, route.login_topic, login_did, properties_get_topic, device_did))
        if self.enable_api_logging or not complete:
            _LOGGER.debug(
                "Deepal MQTT debug config port=%s topics=%s",
                route.port,
                self.last_mqtt_topics,
            )
        if not complete:
            raise DeepalApiError("MQTT config did not include required topics")

        async with (
            self._mqtt_exclusive_connection(),
            self._mqtt_session(route, token, trace=trace) as (reader, writer),
        ):
            started = time.monotonic()
            secret_key: str | None = None
            partial_params: dict[str, Any] = {}
            deadline = time.monotonic() + 18
            requested_condition = False

            while time.monotonic() < deadline:
                try:
                    first, body = await asyncio.wait_for(
                        _mqtt_read_packet(reader),
                        timeout=max(1, deadline - time.monotonic()),
                    )
                except TimeoutError:
                    if partial_params and trace is None:
                        break  # the car sent part of its data: use it
                    raise
                message = await _mqtt_receive(writer, first, body)
                if message is None:
                    continue
                topic, payload = message

                self.last_mqtt_model_code = _mqtt_model_code(payload) or self.last_mqtt_model_code

                if not secret_key:
                    secret_key = self._mqtt_secret_from_payload(payload)
                    if secret_key:
                        condition_req_id = self._mqtt_req_id(device_did)
                        writer.write(
                            _mqtt_publish_packet(
                                properties_get_topic,
                                self._mqtt_condition_request_payload(
                                    device_did, login_did, secret_key, condition_req_id
                                ),
                            )
                        )
                        await writer.drain()
                        requested_condition = True
                        if trace is not None:
                            trace["request_sent_after_s"] = round(time.monotonic() - started, 2)
                    continue

                params = self._mqtt_condition_params_from_payload(payload, secret_key)
                if trace is not None:
                    trace.setdefault("messages", []).append(
                        {
                            "topic": "/".join(topic.split("/")[2:]),
                            "after_s": round(time.monotonic() - started, 2),
                            "param_count": len(params),
                        }
                    )
                    if topic.endswith("/properties/get/res") and "get_res_after_s" not in trace:
                        trace["get_res_after_s"] = round(time.monotonic() - started, 2)
                        trace["get_res_signals"] = sorted(params)
                if self.enable_api_logging:
                    _LOGGER.debug(
                        "Deepal MQTT debug topic=%s payload_keys=%s decoded_params=%s",
                        topic,
                        sorted(payload),
                        _redact_for_log(params),
                    )
                if not params:
                    continue
                if topic.endswith("/properties/get/res") and len(params) > 10:
                    return _mqtt_condition_from_params(params, self.drive_side, self.last_mqtt_model_code)
                partial_params.update(params)
                if requested_condition and len(partial_params) > 30:
                    return _mqtt_condition_from_params(partial_params, self.drive_side, self.last_mqtt_model_code)

            return _mqtt_condition_from_params(partial_params, self.drive_side, self.last_mqtt_model_code) if partial_params else {}

    async def _mqtt_read_condition_stream(
        self,
        config: dict[str, Any],
        token: str,
        on_condition: Callable[[dict[str, Any]], None],
        duration: float,
        *,
        tlv: bool = False,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        """Connect/login/subscribe once (same flow as _mqtt_read_condition),
        then keep reading for ``duration`` seconds, pushing a merged condition
        on every report the car sends, instead of returning after the first
        one. Deltas accumulate for the life of this one connection cycle;
        the caller starts a fresh cycle (and so a fresh accumulator) after
        this returns, which also naturally clears out anything stale.
        """
        route = self._mqtt_condition_route(config)
        login_did, device_did, properties_get_topic = route.login_did, route.device_did, route.request_topic
        # A TLV (S07) session only listens, so it needs no condition-request topic.
        needed = [route.host, route.login_topic, login_did]
        if not tlv:
            needed += [properties_get_topic, device_did]
        if not all(needed):
            raise DeepalApiError("MQTT config did not include required topics")
        event_did = device_did or login_did
        if on_event is not None and event_did:
            # S05 confirmed (homey-deepal); on the S07 a trial: if the
            # broker refuses it, the SUBACK says so and the session
            # carries on with the other topics.
            route.subscribe.append(_MQTT_EVENT_TOPIC.format(did=event_did))
        long = duration > MQTT_LIVE_SESSION_DURATION

        async with (
            self._mqtt_connection_lock,
            self._mqtt_session(route, token) as (reader, writer),
        ):
            packets = _MqttPacketReader(reader)
            try:
                secret_key: str | None = None
                accumulated: dict[str, Any] = {}
                deadline = time.monotonic() + duration
                last_ping = last_heard = time.monotonic()

                while time.monotonic() < deadline:
                    if time.monotonic() - last_ping >= _MQTT_PING_INTERVAL_SECONDS:
                        # Without this the broker drops the session after about
                        # 90 s of client silence, long before the cycle ends.
                        writer.write(_MQTT_PINGREQ)
                        await writer.drain()
                        last_ping = time.monotonic()
                    if long and time.monotonic() - last_heard >= MQTT_LIVE_SILENCE_LIMIT:
                        raise DeepalApiError("The live MQTT connection stopped answering")
                    if self._mqtt_live_stop or self._mqtt_exclusive_requested.is_set():
                        # The periodic poll or a command needs the one
                        # connection the broker allows right now: end this
                        # cycle so the lock is free quickly, rather than
                        # holding it for the rest of this cycle's budget. A
                        # normal, healthy end (not a failure), same as the
                        # deadline case below. Also when the user changes how
                        # long connections last.
                        break
                    try:
                        first, body = await packets.read(
                            # Capped well under the full remaining budget so
                            # the check above runs often, not just once at
                            # the start of a multi-minute cycle.
                            timeout=min(MQTT_LIVE_YIELD_CHECK_SECONDS, max(1, deadline - time.monotonic())),
                        )
                    except TimeoutError:
                        if time.monotonic() >= deadline:
                            # Nothing arrived before the deadline: a normal,
                            # healthy end to this cycle (not a failure), so
                            # the caller reconnects quickly rather than
                            # backing off.
                            break
                        continue
                    last_heard = time.monotonic()  # ping answers count
                    message = await _mqtt_receive(writer, first, body)
                    if message is None:
                        continue
                    topic, payload = message

                    try:
                        self.last_mqtt_model_code = _mqtt_model_code(payload) or self.last_mqtt_model_code

                        if on_event is not None and (tlv or secret_key):
                            for _field, item in self._mqtt_service_items(payload, secret_key or ""):
                                if item.get("event_code"):
                                    on_event(item)

                        if tlv:
                            # Plain JSON reports; the car pushes them on its own
                            # (about every 30 s while awake), so nothing is requested.
                            params = self._mqtt_condition_params_from_payload(payload, secret_key or "")
                            params.pop("secretKey", None)  # the login reply, not telemetry
                            if not params:
                                secret_key = secret_key or self._mqtt_secret_from_payload(payload)
                                continue
                            self._capture("mqtt_push", protocol="tlv", topic=_redact_topic(topic), signals=params)
                            if params.keys() <= _KEEPALIVE_KEYS:
                                # No telemetry: passing it on would restamp the
                                # last values as live, so they'd never expire.
                                continue
                            drop_stale_warning_lights(accumulated, params)
                            accumulated.update(params)
                            overlay = _tlv_condition_overlay(accumulated, self.drive_side)
                            if overlay:
                                on_condition(overlay)
                            continue

                        if not secret_key:
                            secret_key = self._mqtt_secret_from_payload(payload)
                            if secret_key:
                                condition_req_id = self._mqtt_req_id(device_did)
                                writer.write(
                                    _mqtt_publish_packet(
                                        properties_get_topic,
                                        self._mqtt_condition_request_payload(
                                            device_did, login_did, secret_key, condition_req_id
                                        ),
                                    )
                                )
                                await writer.drain()
                            continue

                        params = self._mqtt_condition_params_from_payload(payload, secret_key)
                        if not params:
                            continue
                        self._capture("mqtt_push", protocol="mqtt", topic=_redact_topic(topic), signals=params)
                        if params.keys() <= _KEEPALIVE_KEYS:
                            continue
                        drop_stale_warning_lights(accumulated, params)
                        accumulated.update(params)
                        condition = _mqtt_condition_from_params(accumulated, self.drive_side, self.last_mqtt_model_code)
                        if condition:
                            on_condition(condition)
                    except (ConnectionError, OSError, DeepalApiError):
                        raise
                    except Exception as err:  # noqa: BLE001 - one bad report must not end the session
                        # A report that can't be decoded or mapped is skipped; the
                        # next one (about every 30 s while awake) carries on.
                        _LOGGER.debug("Deepal live MQTT: skipped a report that failed to process: %s", type(err).__name__)
                        self._capture("mqtt_push_error", topic=_redact_topic(topic), error=type(err).__name__)
            finally:
                packets.close()

    def _mqtt_route(self, config: dict[str, Any]) -> tuple[_MqttRoute, list[tuple[str, str, bool]]]:
        """Return the broker and login topic, plus every (message type, topic, is publish) listed."""
        info = ((config.get("mqttConnectionInfos") or [None])[0]) or {}
        cluster = ((info.get("clusterInfos") or [None])[0]) or {}
        route = _MqttRoute(
            host=str(cluster.get("brokerUrl", "")).replace("ssl://", ""),
            port=int(cluster.get("brokerPort") or 8883),
            subscribe=[],
        )
        topics: list[tuple[str, str, bool]] = []
        for topic_info in info.get("topicInfos") or []:
            msg_type = topic_info.get("msgType")
            topics += [(msg_type, topic, True) for topic in topic_info.get("pubTopics") or []]
            topics += [(msg_type, topic, False) for topic in topic_info.get("subTopics") or []]
        for msg_type, topic, publish in topics:
            if publish and msg_type == "loginout" and "/loginout/req" in topic:
                route.login_topic = topic
                route.login_did = self._mqtt_topic_did(topic)
        return route, topics

    def _mqtt_command_route(self, config: dict[str, Any]) -> _MqttRoute:
        """Return the topics for sending a command and reading its answer."""
        route, topics = self._mqtt_route(config)
        for msg_type, topic, publish in topics:
            if publish:
                if msg_type == "commands" and "/commands/req" in topic:
                    route.request_topic = topic
                    route.device_did = self._mqtt_topic_did(topic)
                continue
            if msg_type in ("loginout", "commands"):
                route.subscribe.append(topic)
            if msg_type == "commands" and "/commands/res" in topic:
                route.response_topic = topic
                if route.device_did is None:
                    route.device_did = self._mqtt_topic_did(topic)
        return route

    def _mqtt_condition_route(self, config: dict[str, Any]) -> _MqttRoute:
        """Return the topics for asking for and listening to the car's condition."""
        route, topics = self._mqtt_route(config)
        for msg_type, topic, publish in topics:
            if publish:
                if msg_type == "properties" and "/properties/get/req" in topic:
                    route.request_topic = topic
                    route.device_did = self._mqtt_topic_did(topic)
                continue
            if "/commands/" not in topic and "/set/" not in topic:
                route.subscribe.append(topic)
            if route.device_did is None and "/properties/" in topic:
                route.device_did = self._mqtt_topic_did(topic)
        self.last_mqtt_topics = self._mqtt_topic_summary(((config.get("mqttConnectionInfos") or [None])[0]) or {})
        return route

    async def _mqtt_tls_context(self) -> ssl.SSLContext:
        """The TLS settings for the broker, loaded once: the live session reconnects every few minutes."""
        if self._tls_context is None:
            # Loading the system trust store is blocking I/O; keep it off the event loop.
            self._tls_context = await asyncio.to_thread(ssl.create_default_context)
        return self._tls_context

    @asynccontextmanager
    async def _mqtt_session(
        self, route: _MqttRoute, token: str, *, trace: dict[str, Any] | None = None
    ) -> AsyncIterator[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
        """Connect to the broker, subscribe and log in; close the connection on exit.

        The broker allows one connection per account, so hold the connection
        lock around this.
        """
        context = await self._mqtt_tls_context()
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(route.host, route.port, ssl=context, server_hostname=route.host),
            timeout=15,
        )
        try:
            writer.write(_mqtt_connect_packet(route.login_did, route.login_did, token))
            await writer.drain()
            first, body = await asyncio.wait_for(_mqtt_read_packet(reader), timeout=15)
            rc = body[1] if first == 0x20 and len(body) >= 2 else None
            if rc != 0:
                raise DeepalApiError(f"MQTT broker rejected connection: rc={rc}")
            if trace is not None:
                trace["connected"] = True

            writer.write(_mqtt_subscribe_packet(1, sorted(set(route.subscribe))))
            await writer.drain()
            await asyncio.wait_for(_mqtt_read_packet(reader), timeout=15)

            login_req_id = self._mqtt_req_id(route.login_did)
            writer.write(_mqtt_publish_packet(route.login_topic, self._mqtt_login_payload(route.login_did, login_req_id)))
            await writer.drain()
            yield reader, writer
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, TimeoutError, ssl.SSLError):
                pass

    @staticmethod
    def _mqtt_topic_did(topic: str) -> str | None:
        parts = topic.split("/")
        return parts[1] if len(parts) > 2 and parts[0] == "$vdp" else None

    @staticmethod
    def _mqtt_topic_summary(info: dict[str, Any]) -> list[dict[str, Any]]:
        """Summarise MQTT topics by message type, hiding device identifiers."""
        summary = []
        for topic_info in info.get("topicInfos") or []:
            summary.append(
                {
                    "msgType": topic_info.get("msgType"),
                    "pub": [_redact_topic(t) for t in topic_info.get("pubTopics") or []],
                    "sub": [_redact_topic(t) for t in topic_info.get("subTopics") or []],
                }
            )
        return summary

    @staticmethod
    def _mqtt_req_id(device_id: str) -> str:
        return f"{device_id}_{int(time.time() * 1000000)}"

    @staticmethod
    def _mqtt_secret_from_payload(payload: dict[str, Any]) -> str | None:
        for item in payload.get("rs") or []:
            if not isinstance(item, dict):
                continue
            for key in ("params", "data"):
                value = item.get(key)
                if isinstance(value, dict) and value.get("secretKey"):
                    return str(value["secretKey"])
        return None

    @staticmethod
    def _mqtt_condition_request_payload(device_did: str, login_did: str, secret_key: str, req_id: str) -> dict[str, Any]:
        sers = [
            {
                "service_code": "car_condition",
                "params": {"fetchPropertyType": 0},
            }
        ]
        return {
            "did": device_did,
            "r": req_id,
            "v": "v1.0.0",
            "mt": "properties",
            "e": 1,
            "z": "gzip",
            "tf": 0,
            "dt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "b": {"ruid": login_did},
            "sers": _mqtt_aes_encrypt(sers, secret_key, req_id),
            "rt": "",
        }

    @staticmethod
    def _mqtt_login_payload(login_did: str, req_id: str) -> dict[str, Any]:
        return {
            "did": login_did,
            "r": req_id,
            "v": "v1.0.0",
            "mt": "loginout",
            "z": "unzip",
            "a": 0,
            "e": 0,
            "tf": 0,
            "dt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "pl": True,
            "sers": [
                {
                    "service_code": "login",
                    "params": {
                        "encryptEnable": 1,
                        "zipType": "gzip",
                        "ts": int(time.time() * 1000),
                    },
                }
            ],
        }

    @staticmethod
    def _mqtt_command_request_payload(
        device_did: str,
        login_did: str,
        secret_key: str,
        req_id: str,
        *,
        service_code: str,
        method: str,
        params: dict[str, Any],
        encrypted: bool = True,
    ) -> dict[str, Any]:
        """Build the VDP command envelope used by MQTT vehicles.

        Encrypted (``e=1``, gzip, AES) as the S05 expects by default; with
        ``encrypted`` off, the plain ``e=0`` / ``unzip`` form the S07 pushes in.
        """
        sers = [{"service_code": service_code, "command_code": method, "params": params}]
        return {
            "did": device_did,
            "r": req_id,
            "v": "v1.0.0",
            "mt": "commands",
            "e": 1 if encrypted else 0,
            "z": "gzip" if encrypted else "unzip",
            "tf": 0,
            "dt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "b": {"ruid": login_did},
            "sers": _mqtt_aes_encrypt(sers, secret_key, req_id) if encrypted else sers,
            "rt": "",
        }

    def _mqtt_condition_params_from_payload(self, payload: dict[str, Any], secret_key: str) -> dict[str, Any]:
        params: dict[str, Any] = {}
        for field, item in self._mqtt_service_items(payload, secret_key):
            service_code = item.get("service_code")
            item_params = item.get("params")
            if self.enable_api_logging:
                _LOGGER.debug(
                    "Deepal MQTT debug field=%s service_code=%s accepted=%s param_count=%s",
                    field,
                    service_code,
                    service_code in _MQTT_SERVICE_CODES,
                    len(item_params) if isinstance(item_params, dict) else None,
                )
            if service_code in _MQTT_SERVICE_CODES and isinstance(item_params, dict):
                params.update(item_params)
        return params

    def _mqtt_service_items(self, payload: dict[str, Any], secret_key: str) -> list[tuple[str, dict[str, Any]]]:
        """Decrypt a VDP payload's ``rs``/``sers`` into (field, service item) pairs."""
        req_id = payload.get("r")
        if not isinstance(req_id, str):
            return []
        result: list[tuple[str, dict[str, Any]]] = []
        for field in ("rs", "sers"):
            encrypted = payload.get(field)
            if isinstance(encrypted, list):
                # Unencrypted envelope ("e": 0, "z": "unzip"), as sent to the
                # S07 (TLV): the service items are already plain JSON.
                items = encrypted
            elif not isinstance(encrypted, str) or not encrypted:
                continue
            else:
                try:
                    items = _mqtt_aes_decrypt(encrypted, secret_key, req_id)
                except _MQTT_DECODE_ERRORS as err:
                    _LOGGER.debug("Failed to decrypt MQTT %s payload: %s", field, err)
                    continue
            result.extend((field, item) for item in items if isinstance(item, dict))
        return result

    def decrypt_seriral_no(self, serial_data: str) -> str:
        """Decrypt /serial-no/get response into the misspelled seriralNo field."""
        if self._private_key is None:
            raise DeepalCommandNotReady("Private key is required to decrypt serial number")
        ciphertext = base64.b64decode("".join(serial_data.split()))
        plaintext = self._private_key.decrypt(ciphertext, padding.PKCS1v15())
        return plaintext.decode().strip()

    def sign_payload(self, payload: dict[str, Any], *, omit_keys: set[str] | None = None) -> str:
        """Create the app-compatible RSA signature for a signed command payload."""
        if self._private_key is None:
            raise DeepalCommandNotReady("Private key is required to sign command request")
        omit_keys = omit_keys or set()
        parts = []
        for key in sorted(payload):
            if key == "sign" or key in omit_keys:
                continue
            value = payload[key]
            if isinstance(value, bool):
                value = str(value).lower()
            parts.append(f"{key}={value}")
        canonical = "&".join(parts)
        signature = self._private_key.sign(canonical.encode(), padding.PKCS1v15(), hashes.SHA256())
        return base64.encodebytes(signature).decode()

    async def get_serial_data(self, serial_type: str = "1") -> str:
        data = await self._post("/intl-app-gw/intl-app-car-control/api/serial-no/get", {"type": serial_type})
        if not isinstance(data, str):
            raise DeepalApiError("Unexpected serial-no response")
        return data

    async def get_security_code_status(self) -> dict[str, Any]:
        """Check the control PIN's status (retry count, lockout) before entering it.

        Confirmed from a live capture of the current app: it always calls
        this immediately before check-code. Unknown whether the server
        depends on this call happening first or the app just uses it for its
        own "N attempts remaining" UI, but it's cheap and matches the real
        flow exactly, so it's called unconditionally here too.
        """
        data = await self._post("/intl-app-gw/intl-app-car-control/api/security-code/get-status", {})
        return data if isinstance(data, dict) else {}

    async def check_control_code(self, safe_code: str) -> str:
        """Exchange the remote-control PIN for an rcToken."""
        await self.get_security_code_status()
        data = await self._post(
            "/intl-app-gw/intl-app-car-control/api/security-code/check-code",
            {"safeCode": self.encrypt_request_value(safe_code)},
        )
        if not isinstance(data, dict) or not data.get("rcToken"):
            raise DeepalAuthError("Control-code check did not return rcToken")
        self.rc_token = str(data["rcToken"])
        return self.rc_token

    async def _signed_command(
        self,
        *,
        path: str,
        vehicle_id: str,
        payload: dict[str, Any],
        serial_type: str = "1",
        require_rc_token: bool = False,
        sign_omit_keys: set[str] | None = None,
    ) -> str:
        """Send one app-style signed command and return its command id."""
        if not self.commands_enabled:
            raise DeepalCommandNotReady("Remote commands are not enabled or command signing is incomplete")
        reused_rc_token = False
        if require_rc_token:
            if self.rc_token:
                reused_rc_token = True
            elif self.control_pin:
                await self.check_control_code(self.control_pin)
            else:
                raise DeepalCommandNotReady("Control PIN or rcToken is required")
        serial_data = await self.get_serial_data(serial_type)
        seriral_no = self.decrypt_seriral_no(serial_data)
        signed_payload = {
            **payload,
            "rcToken": self.rc_token or "",
            "seriralNo": seriral_no,
            "vehicleId": vehicle_id,
        }
        signed_payload["sign"] = self.sign_payload(signed_payload, omit_keys=sign_omit_keys)
        # Never resent by itself: a timeout or a dropped connection can come
        # after the car already got the command, and a second copy would honk
        # twice or undo a toggle (Sunek0/ha-mazda-6e-cx6e v0.4.0 fixed the same).
        # The command's result check says whether it ran.
        try:
            data = await self._post(path, signed_payload, retry=False)
        except DeepalRateLimitError:
            raise
        except DeepalApiError as err:
            if is_transient_error(err):
                raise DeepalApiError(
                    f"No answer from Deepal for the command, so it may or may not have run: {err}"
                ) from err
            # A cached rcToken is a session, and sessions expire (the official
            # app itself asks for the control PIN again roughly weekly). We
            # only find out it's gone stale when the server rejects a command
            # that used it. If this request reused a cached token rather than
            # one we just freshly exchanged, clear it and retry once with a
            # newly exchanged token before giving up - this only re-prompts
            # the *server* (via the stored PIN), never the user.
            if not (require_rc_token and reused_rc_token and self.control_pin):
                raise
            self.rc_token = None
            await self.check_control_code(self.control_pin)
            signed_payload["rcToken"] = self.rc_token or ""
            signed_payload["sign"] = self.sign_payload(signed_payload, omit_keys=sign_omit_keys)
            data = await self._post(path, signed_payload, retry=False)
        if not isinstance(data, dict) or not data.get("commandId"):
            raise DeepalApiError("Control command did not return commandId")
        return str(data["commandId"])

    async def control_doors(self, *, vehicle_id: str, open_value: bool) -> str:
        """Send a lock/unlock command; never available unless explicitly enabled."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/doors",
            vehicle_id=vehicle_id,
            payload={"open": open_value},
            require_rc_token=True,
        )

    async def control_seats_heat(self, *, vehicle_id: str, driver: bool, level: int) -> str:
        """Set the driver or front-passenger seat heating level (0 turns it off)."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/seats/heat",
            vehicle_id=vehicle_id,
            payload=self._seat_payload("seats_heat", driver=driver, level=level),
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_seats_wind(self, *, vehicle_id: str, driver: bool, level: int) -> str:
        """Set the driver or front-passenger seat ventilation level (0 turns it off)."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/seats/wind",
            vehicle_id=vehicle_id,
            payload=self._seat_payload("seats_wind", driver=driver, level=level),
            sign_omit_keys={"command", "rcToken"},
        )

    @staticmethod
    def _seat_payload(command: str, *, driver: bool, level: int) -> dict[str, Any]:
        # The endpoint rejects explicit nulls and a zero level, so only the
        # requested seat is sent and "off" is a zero switch without a level.
        prefix = "master" if driver else "copilot"
        payload: dict[str, Any] = {"command": command, f"{prefix}Switch": 1 if level > 0 else 0}
        if level > 0:
            payload[f"{prefix}Level"] = level
        return payload

    async def control_steering_wheel_heat(self, *, vehicle_id: str, open_value: bool) -> str:
        """Turn the steering wheel heating on or off."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/steering-wheel/heat",
            vehicle_id=vehicle_id,
            payload={"command": "steering_wheel_heating", "open": open_value},
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_air_conditioner(
        self,
        *,
        vehicle_id: str,
        enabled: bool,
        target_temp_c: float,
        run_time: int = 30,
        wind_mode: int = 1,
        command: str = "air",
    ) -> str:
        """Send the captured car-wide HVAC command.

        ``command`` defaults to the only value this integration has confirmed
        working ("air"). The ``send_test_ac_command`` service overrides it to try
        other raw command strings found in the official app's code (e.g. rapid
        cooling/warming, pre-defrost) - unconfirmed, and never used automatically.
        """
        # The gateway validates the temperature and run time even when turning
        # off (RaiAnsar/my-deepal, MIT), so an off never copies a fractional or
        # sentinel reading: a whole degree in range, else 22.
        if not enabled:
            target = _as_float(target_temp_c)
            target_temp_c = round(clamp_ac_temperature(target)) if target is not None else 22
            run_time = run_time if isinstance(run_time, int) and 5 <= run_time <= 60 else 30
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/air-conditioner",
            vehicle_id=vehicle_id,
            payload={
                "command": command,
                "enabled": enabled,
                "runTime": run_time,
                "targetTemp": int(round(clamp_ac_temperature(target_temp_c) * 10)),
                "windMode": wind_mode,
            },
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_charge_limit(self, *, vehicle_id: str, percentage: int) -> str:
        """Set the maximum charge percentage."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/charge/percentage",
            vehicle_id=vehicle_id,
            payload={"chargePercentageMax": int(percentage), "command": "charge_max"},
            serial_type="2",
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_charge_schedule(
        self,
        *,
        vehicle_id: str,
        plan_id: str,
        start_time: str,
        end_time: str,
        enabled: bool | None = None,
        start_enabled: bool | None = None,
        end_enabled: bool | None = None,
        plan_type: int = 1,
        time_format: int = 1,
        time_zone: str = "GMT+08:00",
    ) -> str:
        """Update the captured charging schedule plan.

        ``enabled`` still sets both switches, which is what the schedule switch
        and time entities pass. ``start_enabled`` and ``end_enabled`` override
        that default when a caller (the ``set_charge_window`` service) needs to
        change the times without disturbing the existing on/off state.
        """
        if start_enabled is None:
            start_enabled = bool(enabled)
        if end_enabled is None:
            end_enabled = bool(enabled)
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/charge/modify-plan",
            vehicle_id=vehicle_id,
            payload={
                "command": "modify-plan",
                "endSwitch": 1 if end_enabled else 0,
                "endTime": end_time,
                "planId": str(plan_id),
                "planType": plan_type,
                "startSwitch": 1 if start_enabled else 0,
                "startTime": start_time,
                "timeFormat": time_format,
                "timeZone": time_zone,
            },
            serial_type="2",
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_charge_plan_add(
        self, *, vehicle_id: str, start_time: str, end_time: str | None, time_zone: str
    ) -> str:
        """Add a charging plan, which the S05 hybrid switches on straight away.

        With no end time it charges until full. Request shape from
        Sunek0/ha-deepal-alternative (MIT).
        """
        payload: dict[str, Any] = {
            "command": "add_charge_plan",
            "endSwitch": 0 if end_time is None else 1,
            "planType": 1,
            "startTime": start_time,
            "timeFormat": 1,
            "timeZone": time_zone,
        }
        if end_time is not None:
            payload["endTime"] = end_time
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/charge/add-plan",
            vehicle_id=vehicle_id,
            payload=payload,
            serial_type="2",
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_charge_plan_delete(self, *, vehicle_id: str, plan_id: str) -> str:
        """Delete a charging plan (request shape from Sunek0/ha-deepal-alternative, MIT)."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/charge/delete-plan",
            vehicle_id=vehicle_id,
            payload={"command": "delete_charge_plan", "planId": plan_id},
            serial_type="2",
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_windows(self, *, vehicle_id: str, open_value: bool, open_type: int = 10) -> str:
        """Open or close the windows using the captured all-window command."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/windows",
            vehicle_id=vehicle_id,
            payload={"command": "window", "open": open_value, "openType": open_type},
            require_rc_token=True,
            sign_omit_keys={"command"},
        )

    async def control_trunk(self, *, vehicle_id: str, open_value: bool) -> str:
        """Open or close the boot/trunk using the captured command."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/trunk",
            vehicle_id=vehicle_id,
            payload={"command": "trunk", "open": open_value},
            require_rc_token=True,
            sign_omit_keys={"command"},
        )

    async def control_flashing_honking(self, *, vehicle_id: str, action_type: int) -> str:
        """Trigger the captured flash/honk command.

        Captured action types: 1 flashes lights, 3 sounds the horn.
        """
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/flashing-honking",
            vehicle_id=vehicle_id,
            payload={"command": "flash_bee", "type": action_type},
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_defrost(self, *, vehicle_id: str, enabled: bool) -> str:
        """Turn the front defrost on or off.

        Request shape ported from [Sunek0/ha-deepal-alternative](MIT), which
        defines it but has not confirmed it end-to-end on a real car either -
        same signed-command pattern already proven for doors/windows/trunk,
        with only the ``command``/field names being a guess. ``control/defrost``
        itself is a real path in the official app (v1.12.0)'s API, next to a
        real ``frontDefrostWithIsOn:`` toggle method in its UI layer - not
        confirmed dormant the way ``control/fota-plan`` was.
        """
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/defrost",
            vehicle_id=vehicle_id,
            payload={"command": "defrost", "enabled": enabled},
            sign_omit_keys={"command", "rcToken"},
        )

    async def send_test_command(
        self,
        *,
        vehicle_id: str,
        path: str,
        payload: dict[str, Any] | None = None,
        serial_type: str = "1",
        sign_omit_keys: set[str] | None = None,
    ) -> str:
        """Experimental: send one raw signed command to any control endpoint.

        For probing undocumented REST commands (e.g. the corrected
        ``control/defrost`` with ``{"command": "FRONT_DEFROST"}``) from Home
        Assistant, without a proxy. Unconfirmed, never sent by the integration on
        its own, and the car may reject or ignore it. REST (S07) only; the MQTT
        (S05) and SDA (E07) command shapes are unrelated.

        ``path`` may be a full gateway path (starting with ``/``) or a suffix
        relative to the car-control API base, e.g. ``control/defrost`` or
        ``charge/percentage``. ``sign_omit_keys`` defaults to the usual
        ``{"command", "rcToken"}``.
        """
        if not path or not path.strip():
            raise DeepalApiError("send_test_command needs a control path")
        path = path.strip()
        if not path.startswith("/"):
            path = "/intl-app-gw/intl-app-car-control/api/" + path.lstrip("/")
        if sign_omit_keys is None:
            sign_omit_keys = {"command", "rcToken"}
        return await self._signed_command(
            path=path,
            vehicle_id=vehicle_id,
            payload=dict(payload or {}),
            serial_type=serial_type,
            sign_omit_keys=sign_omit_keys,
        )

    async def send_test_mqtt_command(
        self,
        *,
        vehicle_id: str,
        method: str,
        service_code: str,
        params: dict[str, Any] | None = None,
        encrypted: bool = True,
        skip_pin: bool = False,
    ) -> str:
        """Experimental: send one raw MQTT command (any ``Cnr_*`` method) to an S05 or S07.

        For probing undocumented MQTT command codes and, above all, their
        parameter shapes (for example ``Cnr_SocChrgTarSet`` for the charge
        target, ``Cnr_DchaSocLimitSet`` for the discharge limit,
        ``Cnr_RemPwrUpSet`` for power saving, ``Cnr_ActCampSwotSet`` for camp
        mode) from Home Assistant, without a proxy. The app exposes the method
        names but not the ``params`` each expects, so this fires a candidate so
        the car's response can be read. Unconfirmed, never sent by the
        integration on its own, and the car may reject or ignore it. Works on the
        S05 and, untested, the S07, whose broker config also lists the command
        topics; ``encrypted`` off sends the plain envelope the S07 pushes in. The
        E07 (SDA) is not reachable this way.

        Goes through the same wake/sign/publish/await path as the real MQTT
        commands, so remote commands must be enabled and a control PIN set. With
        ``skip_pin`` the control-PIN check (``security-code/get-status``) is
        skipped: the publish is signed with the session ``secret_key``, not the
        PIN, so this probes whether the car acts on MQTT when the PIN gate fails.
        """
        if not method or not method.strip():
            raise DeepalApiError("send_test_mqtt_command needs a method")
        if not service_code or not service_code.strip():
            raise DeepalApiError("send_test_mqtt_command needs a service_code")
        return await self._mqtt_command(
            vehicle_id,
            service_code=service_code.strip(),
            method=method.strip(),
            params=dict(params or {}),
            encrypted=encrypted,
            skip_pin=skip_pin,
        )

    async def control_condition_inquiry(self, *, vehicle_id: str) -> str:
        """Ask the vehicle/cloud to fetch fresh condition data."""
        return await self._signed_command(
            path="/intl-app-gw/intl-app-car-control/api/control/condition-inquiry",
            vehicle_id=vehicle_id,
            payload={"command": "COMMAND_GET_NEW_CONDITION"},
            sign_omit_keys={"command", "rcToken"},
        )

    async def control_result(self, *, vehicle_id: str, command_id: str) -> dict[str, Any]:
        data = await self._post(
            "/intl-app-gw/intl-app-car-control/api/control/control-result",
            {"vehicleId": vehicle_id, "commandId": command_id},
        )
        return data if isinstance(data, dict) else {}
