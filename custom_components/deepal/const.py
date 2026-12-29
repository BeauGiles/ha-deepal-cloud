"""Constants for the Changan Deepal Cloud integration."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from homeassistant.const import Platform

from .countries import (
    COUNTRIES,
    REGION_APAC,
    REGION_CIS,
    REGION_EUROPE,
    REGION_LATAM,
    REGION_MIDEAST,
    REGION_SAUDI,
)

DOMAIN = "deepal"
PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.LOCK,
    Platform.COVER,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.TIME,
    Platform.IMAGE,
    Platform.DEVICE_TRACKER,
    Platform.UPDATE,
]


def short_firmware_version(value: str | None) -> str | None:
    """Trim the ``Deepal OS`` prefix so a version reads as ``2.5.2.1``.

    The cloud returns the installed firmware as ``Deepal OS 2.5.2.1`` (both the
    ``ota/current-version`` call and the 2.0 vota backend). Only the numeric
    part is useful on the device's Firmware line and the update entity, so a
    leading ``Deepal OS`` is stripped. Anything without that prefix is left as
    it is.
    """
    if not value:
        return value
    trimmed = re.sub(r"^\s*deepal\s*os\s*", "", value, flags=re.IGNORECASE).strip()
    return trimmed or value


def vehicle_uses_mqtt(vehicle: dict[str, Any]) -> bool:
    """Return whether the cloud declares this vehicle as MQTT-backed.

    Matches variants such as the E07's "SDA-MQTT" as well as plain "MQTT".
    """
    return "MQTT" in str(vehicle.get("protocolType") or "").upper()


def vehicle_uses_sda(vehicle: dict[str, Any]) -> bool:
    """Return whether telemetry comes from the SDA REST condition (Deepal E07)."""
    return str(vehicle.get("protocolType") or "").upper() == "SDA-MQTT"


def vehicle_uses_tlv(vehicle: dict[str, Any]) -> bool:
    """Return whether the cloud declares this vehicle as "TLV" (the S07).

    Its telemetry comes from the REST condition, but on the ASEAN cluster the
    CA broker also pushes S05-style JSON reports (confirmed on an AU S07), which
    the opt-in live MQTT session overlays onto the REST data.
    """
    return str(vehicle.get("protocolType") or "").upper() == "TLV"


def vehicle_supports_mqtt_commands(vehicle: dict[str, Any]) -> bool:
    """Return whether MQTT remote commands are available for this vehicle.

    The command mappings are only validated on vehicles reporting exactly
    "MQTT" (the S05). Variants such as "SDA-MQTT" are telemetry-only until
    their command protocol has been confirmed.
    """
    return str(vehicle.get("protocolType") or "").upper() == "MQTT"


def vehicle_supports_live_mqtt(vehicle: dict[str, Any]) -> bool:
    """Return whether the opt-in live MQTT session works for this vehicle (S05 or S07)."""
    return vehicle_supports_mqtt_commands(vehicle) or vehicle_uses_tlv(vehicle)


def live_mqtt_enabled(settings: Mapping[str, Any], vehicle: dict[str, Any] | None) -> bool:
    """Whether the live MQTT session is on: the user's choice, else the default.

    On by default for every S07 (TLV), new or existing, unless the user unticked
    it. The S05 stays opt-in until its live session is confirmed on a real car.
    """
    if CONF_ENABLE_LIVE_MQTT in settings:
        return bool(settings[CONF_ENABLE_LIVE_MQTT])
    return bool(vehicle) and vehicle_uses_tlv(vehicle)


def vehicle_reports_location(vehicle: dict[str, Any]) -> bool:
    """Return whether the vehicle reports GPS location: S05 (MQTT) or S07 (TLV REST).

    The E07 (SDA-MQTT) condition has no location block.
    """
    return vehicle_supports_mqtt_commands(vehicle) or vehicle_uses_tlv(vehicle)


def location_enabled(settings: Any) -> bool:
    """Return whether the Vehicle location option is on for an entry's data | options.

    New entries store it off. Entries from before the option existed have no
    value and keep their tracker, so an upgrade never removes it silently.
    """
    return bool(settings.get(CONF_ENABLE_LOCATION, True))


def parked_address_enabled(settings: Any, vehicle: dict[str, Any]) -> bool:
    """Return whether to look up the parked address: opt-in, and only with Vehicle location on."""
    return (
        bool(settings.get(CONF_PARKED_ADDRESS, False)) and location_enabled(settings) and vehicle_reports_location(vehicle)
    )


def vehicle_needs_location_qr(vehicle: dict[str, Any]) -> bool:
    """Return whether location sharing is switched on with a head-unit QR code.

    Only the S05 (literal MQTT) flow is known; an S07 shares its position once
    sharing is on in the car, with no QR step. The E07 reports no location.
    """
    return vehicle_reports_location(vehicle) and not vehicle_uses_tlv(vehicle)


def vehicle_supports_commands(vehicle: dict[str, Any]) -> bool:
    """Return whether any remote command path exists for this vehicle.

    REST vehicles (S07) and literal MQTT (S05) do; SDA-MQTT (E07) does not yet.
    """
    return not vehicle_uses_mqtt(vehicle) or vehicle_supports_mqtt_commands(vehicle)


CONF_ACCESS_TOKEN = "access_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_VEHICLE_ID = "vehicle_id"
CONF_COUNTRY = "country"
CONF_LANGUAGE = "language"
CONF_APP_VERSION = "app_version"
# Which official app the account belongs to, sent as the "appid" header. The
# Deepal app sends "ca"; the Changan-branded "Changan Connect" app on the ASEAN
# cluster sends "changan" (RaiAnsar/my-deepal, MIT; not confirmed here).
CONF_APP_ID = "app_id"
APP_ID_DEEPAL = "ca"
APP_ID_CHANGAN_CONNECT = "changan"
APP_ID_OPTIONS = (APP_ID_DEEPAL, APP_ID_CHANGAN_CONNECT)
CONF_DEVICE_ID = "device_id"
CONF_EMAIL = "email"
CONF_PRIVATE_KEY = "private_key_pem"
CONF_LOGIN_METHOD = "login_method"
CONF_ENABLE_COMMANDS = "enable_commands"
CONF_ENABLE_API_LOGGING = "enable_api_logging"
CONF_ENABLE_LIVE_MQTT = "enable_live_mqtt"
CONF_ACTIVE_REFRESH_INTERVAL = "active_refresh_interval"
CONF_PARKED_REFRESH_MINUTES = "parked_refresh_minutes"
CONF_LONG_LIVE_SESSION = "long_live_session"
CONF_RC_TOKEN = "rc_token"
CONF_CONTROL_PIN = "control_pin"
CONF_CAC_TOKEN = "cac_token"
CONF_CA_TOKEN_KIND = "ca_token_kind"  # which token the CA gateway accepts
CONF_USER_ID = "user_id"
CONF_CA_USER_ID = "ca_user_id"
CONF_CAC_USER_ID = "cac_user_id"
CONF_LOW_TYRE_PRESSURE_KPA = "low_tyre_pressure_kpa"
CONF_QR_AUTH_URL = "qr_auth_url"
CONF_ENABLE_LOCATION = "enable_location"
CONF_PARKED_ADDRESS = "look_up_parked_address"

SERVICE_AUTHORIZE_QR = "authorize_qr"
SERVICE_GET_ENGINEERING_CODE = "get_engineering_code"
SERVICE_SEND_TEST_COMMAND = "send_test_command"
SERVICE_SEND_TEST_MQTT_COMMAND = "send_test_mqtt_command"

DEFAULT_COUNTRY = "GB"
#: Pre-selected country on the login form. Separate from DEFAULT_COUNTRY,
#: which is also the fallback for older entries that never stored a country
#: (changing that would move those entries to another cluster).
LOGIN_DEFAULT_COUNTRY = "AU"
DEFAULT_LANGUAGE = "en_US"
DEFAULT_APP_VERSION = "V1.12.0"
DEFAULT_SCAN_INTERVAL = 60
DEFAULT_ACTIVE_REFRESH_INTERVAL = 300
# S07 with live MQTT: while the car is parked, off and unplugged, refresh at
# most this often (minutes, 0 is never). Each refresh wakes the car, which then pushes for about four
# minutes, so the 5-minute interval kept it awake most of the time. Switching
# the car on or plugging it in starts pushes without a refresh.
DEFAULT_PARKED_REFRESH_MINUTES = 30
# S07 with live MQTT: how often to poll REST while the car sleeps parked. About
# 60% of a night's 60-second polls brought nothing new (2026-12-23). The first
# live push, or a failed live connection, brings the normal interval back.
# In a night's recording none of the 140 polls made more than 2 minutes after
# the last push had anything new (2026-12-29).
PARKED_SCAN_INTERVAL = 900
# Comfortably under a typical placard minimum (~230 kPa / 33 psi). Configurable
# per vehicle under Configure, since the right cutoff depends on the car/tyres.
DEFAULT_LOW_TYRE_PRESSURE_KPA = 230

# MQTT vehicle wake (manual refresh only; the periodic poll never wakes the
# car). Waking drains the 12 V battery, so it is throttled. Values follow
# Sunek0/ha-deepal-alternative (MIT).
# Command handling. Commands are queued (one runs at a time); a command whose
# cloud result says "success" stops waiting for the vehicle data after a short
# grace period, because the cloud snapshot can lag behind or omit the change.
# Running + waiting. Room for a scene that sets the climate, both seats' heating
# and ventilation, the steering wheel, the charge limit and the lock.
MAX_QUEUED_COMMANDS = 8
COMMAND_SUCCESS_GRACE = 8  # seconds to wait for the data after a success result
COMMAND_INQUIRY_WAIT = 6  # seconds to wait after the final condition inquiry

# The gateway rejects an air-conditioning target outside this range
# (COMMON_1_1_01_005); the app offers the same limits.
AC_MIN_TEMP_C = 18.0
AC_MAX_TEMP_C = 32.0

# When MQTT telemetry fails (for example the CA gateway rejects the token for an
# account), fall back to the REST condition and retry MQTT with a growing delay
# instead of hammering the gateway every poll.
MQTT_BACKOFF_BASE = 60  # seconds after the first failure; doubles each time
MQTT_BACKOFF_MAX = 600  # seconds

# Fired for each notice the car pushes on its MQTT event topic (S05/S07 live session).
EVENT_CAR = "deepal_car_event"
CAR_EVENT_REPEAT_WINDOW = 60  # seconds a repeat of the same event is ignored

# Live MQTT session (S05, literal "MQTT" only - see vehicle_uses_mqtt/_uses_sda).
# Each connection cycle is bounded rather than kept open indefinitely: the
# connect/login/subscribe sequence is the same proven one-shot flow used
# elsewhere, just kept reading and pushing updates (with a PINGREQ every 30 s)
# until the duration elapses, then reconnected fresh.
MQTT_LIVE_SESSION_DURATION = 240  # seconds per connection cycle
# S07 trial, behind the "Longer live connection" switch: fewer sign-in calls and
# fewer gaps between connections. How long the broker allows is not known yet.
MQTT_LONG_LIVE_SESSION_DURATION = 1800  # seconds per connection cycle
# The broker must answer every ping (sent every 30 s), so this much silence means
# the connection is dead even if the network hasn't said so.
MQTT_LIVE_SILENCE_LIMIT = 100  # seconds
# A reconnected S07 session with no push counts as working again after this long;
# an awake car would have pushed within 30 s.
MQTT_LIVE_STEADY_SECONDS = 60
# Speed, pack power and fan readings are dropped once pushes have stopped for this long.
LIVE_VALUES_STALE_SECONDS = 300
MQTT_LIVE_RECONNECT_DELAY = 2  # seconds before starting the next cycle after a clean one
# The broker only accepts one connection per client id, shared with the
# periodic poll and with commands (see DeepalClient._mqtt_exclusive_connection).
# This caps how long a single read inside a live cycle blocks, so the cycle
# notices a pending exclusive request and yields promptly instead of only at
# the next multi-minute deadline.
MQTT_LIVE_YIELD_CHECK_SECONDS = 5
MQTT_LIVE_ERROR_BACKOFF_BASE = 5  # seconds after a failed cycle; doubles each time
MQTT_LIVE_ERROR_BACKOFF_MAX = 120  # seconds

# The CA bootstrap is per vehicle and practically static, and the auth token is
# account level, so both are reused instead of fetched on every MQTT session.
MQTT_CONFIG_TTL = 660  # seconds (about two default poll cycles)
MQTT_TOKEN_TTL = 300  # seconds (0.5.1-beta1 experiment: reuse the token across ~4-minute live reconnects)

# After an HTTP 429 the integration stops calling the API for the gateway's
# Retry-After (at least the minimum, at most the maximum) instead of retrying.
RATE_LIMIT_MIN_BACKOFF = 60  # seconds
RATE_LIMIT_MAX_BACKOFF = 3600  # seconds
# A session-invalid answer from the CA gateway refreshes the session at most this often.
SESSION_REFRESH_MIN_INTERVAL = 3600  # seconds

WAKE_STALE_AFTER = 120  # seconds since the last report before a refresh wakes the car
WAKE_COOLDOWN = 300  # minimum seconds between wakes
WAKE_REPORT_TIMEOUT = 60  # seconds to wait for a fresh report after a wake
WAKE_POLL_INTERVAL = 5  # seconds between report reads while waiting

# Call budget (see docs/polling-and-data-sources.md). These change rarely, so
# they are re-read on a slower schedule than the status poll (and at startup).
OTA_REFRESH_INTERVAL = 6 * 3600  # seconds between OTA status / firmware version checks
VEHICLE_LIST_REFRESH_INTERVAL = 3600  # seconds between vehicle list reads
OTA_PARTIAL_RETRY = 600  # seconds before asking again for firmware details that partly failed
WARNING_REGISTER_INTERVAL = 300  # seconds between S05 warning register reads (REST only) while it is on
CHARGE_PLAN_REFRESH_INTERVAL = 3600  # seconds between S05 charging plan reads (REST only)
CHARGE_PLAN_SETTLE_TIME = 180  # seconds after a command that the plan is read at every poll
# The S07's vehicle refresh is skipped while live pushes are this recent: the
# data is already fresh, and each refresh costs up to about 30 calls.
LIVE_PUSH_FRESH_SECONDS = 120

BASE_URL = "https://m.iov.changanauto.com.de"
CA_BASE_URL = "https://ca-m.iov.changanauto.com.de"
SDA_BASE_URL = "https://sda-m.iov.changanauto.com.de"

# Default (European) cluster gateway prefix baked into the endpoint paths.
DEFAULT_GATEWAY = "/intl-app-gw"

# Region-specific gateways. Accounts are homed on regional clusters: the default
# European cluster serves GB/IL/PT, while Australia and the rest of APAC are
# homed on the Singapore cluster, which fronts the same services behind an
# "/appgw" gateway prefix instead of "/intl-app-gw". Authenticating an APAC-homed
# account against the European cluster returns CAC_1_1_01_024 "Account not
# registered", so these requests must be routed here instead.
#
# NOTE: only AU has been confirmed working. The remaining entries assume the
# original BeauGiles/ha-deepal integration's APAC countries all share the same
# Singapore cluster/gateway as AU, since that integration worked for them
# against a single shared endpoint. This is UNTESTED for anything other than
# AU. Flag issues per-country if login fails.
# Hosts are the ASEAN ("release_ase") environment of the app. The SDA host is
# taken from the app's environment table as documented by
# Sunek0/ha-deepal-alternative (MIT); only the main host is confirmed for AU.
# The CA (MQTT bootstrap) host is the ASEAN one from the same table. Confirmed
# on an AU S07 (2026-12): the European CA host rejects an AU account's tokens
# with APIGW_-1_7_01_004, the Singapore one accepts them.
_APAC_REGION = {
    "base_url": "https://m.iov.changanauto.sg",
    "sda_base_url": "https://prod-m.sda.changanauto.sg",
    "ca_base_url": "https://ca-m.iov.changanauto.sg",
    "gateway": "/appgw",
}

_EUROPE_REGION = {
    "base_url": BASE_URL,
    "sda_base_url": SDA_BASE_URL,
    "ca_base_url": CA_BASE_URL,
    "gateway": DEFAULT_GATEWAY,
}

# The following four clusters (LatAm, Middle East, Saudi Arabia, CIS) were
# confirmed by calling each cluster's own
# "intl-app-auth/api/country/register-list/v2" endpoint directly - it needs
# no authentication and returns exactly the countries that cluster serves.
# The host strings themselves are also present in the official app binary
# (v1.12.0, 2026-11). None of them have a dedicated "ca-*" host in the
# binary. LatAm serves the CA/MQTT gateway from its main host, per
# Sunek0/ha-deepal-alternative v1.10.0 (not checked here); for the other
# three it is deliberately left on the European default rather than guessed.
#
# NOTE: no country on any of these four clusters has been confirmed working
# end-to-end (login, vehicle linking) through this integration - only that
# the cluster lists the country and the gateway path responds. The LatAm
# country list and gateway prefix were first ported from
# Sunek0/ha-deepal-alternative (MIT); the register-list call above confirmed
# that list independently and added the missing country, Ecuador.
_LATAM_REGION = {
    "base_url": "https://m.mx.changanauto.link",
    "sda_base_url": "https://sda-m.mx.changanauto.link",
    "ca_base_url": "https://m.mx.changanauto.link",
    "gateway": DEFAULT_GATEWAY,
}

_MIDEAST_REGION = {
    "base_url": "https://m.ae.changanauto.link",
    "sda_base_url": "https://sda-m.ae.changanauto.link",
    "ca_base_url": CA_BASE_URL,
    "gateway": DEFAULT_GATEWAY,
}

_SAUDI_REGION = {
    "base_url": "https://m.sa.changanauto.link",
    "sda_base_url": "https://sda-m.sa.changanauto.link",
    "ca_base_url": CA_BASE_URL,
    "gateway": DEFAULT_GATEWAY,
}

_CIS_REGION = {
    "base_url": "https://m.iov.changanauto.ru",
    "sda_base_url": "https://sda-m.iov.changanauto.ru",
    "ca_base_url": CA_BASE_URL,
    "gateway": DEFAULT_GATEWAY,
}

#: Hosts and gateway prefix of each cluster, keyed by ``Country.region``.
REGIONS = {
    REGION_EUROPE: _EUROPE_REGION,
    REGION_APAC: _APAC_REGION,
    REGION_LATAM: _LATAM_REGION,
    REGION_MIDEAST: _MIDEAST_REGION,
    REGION_SAUDI: _SAUDI_REGION,
    REGION_CIS: _CIS_REGION,
}


def region_for_country(country: str | None) -> dict[str, str]:
    """Return the cluster that homes ``country`` (the European default if unknown)."""
    entry = COUNTRIES.get((country or "").upper())
    return REGIONS[entry.region] if entry else _EUROPE_REGION

# 2048-bit RSA public key used by the app to encrypt mobile/password/control PIN fields.
# Extracted from the live app's Dalvik heap and validated against send-auth-code:
# RSA/ECB/PKCS1Padding succeeds; OAEP variants fail.
REQUEST_ENCRYPTION_PUBLIC_KEY = (
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAkyhr43cBPTJ3jLiYsmbUwUp74cMJIOju5vqVzgtuK63Q99qV6iVT8wN5cXlyMtWI2mfOmhIao/fUN821im69MfOHsWXdqQEo5e9v654GPw+bju0pCphEPtD1I0VcyS34QkAu04urSun2U1q3Dr2OICLVWSnLa+01ioKxkaB0D209zXcls2eFQpvRAWm7xxVsoqzSwqp+neu5quOpn+eO/bW0TxcSQ8VZcDEUvadRTLSR0eOWgRuHIBiD2RGqPIPzKCm5A14q1qhxUZ8U0pmYe0Sx7eMy4RVe2iW7fnjc6pxTUMBkercSL26mevYouuCKqyie+LVQAtGa29RMl/lyiwIDAQAB"
)

#: Shown in logs and diagnostics in place of private values.
REDACTED = "[redacted]"

#: The vota firmware reads, by the name they are kept under.
VOTA_READS = {
    "current_version": "current-version",
    "latest_version": "latest-version",
    "upgrade_status": "get-upgrade-status",
}
