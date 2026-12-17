"""Changan Deepal Cloud integration."""

from __future__ import annotations

import logging
import time as _time
from datetime import date, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .api import DeepalApiError, DeepalClient
from .capabilities import async_load_feature_codes, async_refresh_feature_codes
from .const import (
    APP_ID_DEEPAL,
    CONF_ACCESS_TOKEN,
    CONF_APP_ID,
    CONF_APP_VERSION,
    CONF_CA_TOKEN_KIND,
    CONF_CA_USER_ID,
    CONF_CAC_TOKEN,
    CONF_CAC_USER_ID,
    CONF_CONTROL_PIN,
    CONF_COUNTRY,
    CONF_DEVICE_ID,
    CONF_ENABLE_API_LOGGING,
    CONF_ENABLE_COMMANDS,
    CONF_ENABLE_LIVE_MQTT,
    CONF_LANGUAGE,
    CONF_PRIVATE_KEY,
    CONF_RC_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLE_ID,
    DEFAULT_APP_VERSION,
    DEFAULT_COUNTRY,
    DEFAULT_LANGUAGE,
    DOMAIN,
    PLATFORMS,
    SERVICE_AUTHORIZE_QR,
    SERVICE_GET_ENGINEERING_CODE,
    SERVICE_SEND_TEST_COMMAND,
    SERVICE_SEND_TEST_MQTT_COMMAND,
    live_mqtt_enabled,
    vehicle_uses_mqtt,
    vehicle_uses_sda,
    vehicle_uses_tlv,
)
from .coordinator import DeepalDataUpdateCoordinator
from .engineering_code import engineering_codes
from .gating import async_remove_seen

_LOGGER = logging.getLogger(__name__)

_AUTHORIZE_QR_SCHEMA = vol.Schema(
    {
        vol.Required("qr_code"): str,
        vol.Optional("entry_id"): str,
    }
)

_GET_ENGINEERING_CODE_SCHEMA = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Optional("date"): str,
    }
)

_SEND_TEST_COMMAND_SCHEMA = vol.Schema(
    {
        vol.Required("path"): str,
        vol.Optional("payload", default=dict): dict,
        vol.Optional("serial_type", default="1"): str,
        vol.Optional("entry_id"): str,
    }
)

_SEND_TEST_MQTT_COMMAND_SCHEMA = vol.Schema(
    {
        vol.Required("method"): str,
        vol.Required("service_code"): str,
        vol.Optional("params", default=dict): dict,
        vol.Optional("encrypted", default=True): bool,
        vol.Optional("skip_pin", default=False): bool,
        vol.Optional("entry_id"): str,
    }
)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate an older config entry."""
    if entry.version > 1:
        return False  # a downgrade from a newer, unknown version
    if entry.minor_version < 2:
        # Live MQTT is now on by default for the S07. Keep it off on entries
        # that never chose, so updating doesn't change what they do.
        options = dict(entry.options)
        if CONF_ENABLE_LIVE_MQTT not in options and CONF_ENABLE_LIVE_MQTT not in entry.data:
            options[CONF_ENABLE_LIVE_MQTT] = False
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Deepal from a config entry."""
    _async_clear_legacy_token_invalid_issue(hass)
    session = async_get_clientsession(hass)
    data = entry.data | entry.options
    client = DeepalClient(
        session,
        access_token=data[CONF_ACCESS_TOKEN],
        refresh_token=data.get(CONF_REFRESH_TOKEN),
        country=data.get(CONF_COUNTRY, DEFAULT_COUNTRY),
        language=data.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
        app_version=data.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
        app_id=data.get(CONF_APP_ID, APP_ID_DEEPAL),
        device_id=data[CONF_DEVICE_ID],
        private_key_pem=data.get(CONF_PRIVATE_KEY),
        enable_commands=data.get(CONF_ENABLE_COMMANDS, False),
        enable_api_logging=data.get(CONF_ENABLE_API_LOGGING, False),
        rc_token=data.get(CONF_RC_TOKEN),
        control_pin=data.get(CONF_CONTROL_PIN),
        cac_token=data.get(CONF_CAC_TOKEN),
        ca_token_kind=data.get(CONF_CA_TOKEN_KIND),
        user_id=data.get(CONF_USER_ID) or data.get(CONF_CA_USER_ID) or data.get(CONF_CAC_USER_ID),
    )
    coordinator = DeepalDataUpdateCoordinator(hass, entry, client, str(data[CONF_VEHICLE_ID]))
    client.on_ca_token_kind = coordinator.save_ca_token_kind
    client.on_tokens_refreshed = coordinator.save_refreshed_tokens
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.feature_codes = await async_load_feature_codes(coordinator)
    coordinator.feature_codes_read_at = _time.time()

    async def _async_refresh_features(_now: Any) -> None:
        await async_refresh_feature_codes(coordinator, _time.time())

    entry.async_on_unload(async_track_time_interval(hass, _async_refresh_features, timedelta(hours=1)))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Live MQTT session (on by default for the S07, opt-in otherwise): literal "MQTT" vehicles (S05) and "TLV" ones
    # (S07, which overlay the pushed fields onto their REST data). The E07
    # also satisfies vehicle_uses_mqtt (its protocolType is "SDA-MQTT"), so
    # vehicle_uses_sda is checked too, to keep this off it until it's known
    # to work there.
    vehicle = (coordinator.data or {}).get("vehicle") or {}
    if live_mqtt_enabled(data, vehicle) and (
        (vehicle_uses_mqtt(vehicle) and not vehicle_uses_sda(vehicle)) or vehicle_uses_tlv(vehicle)
    ):
        coordinator.start_live_mqtt_session()
        entry.async_on_unload(coordinator.stop_live_mqtt_session)

    # Reload only when the user's actual *options* (set via the options flow)
    # change - not on every entry.data save. Refreshing the access token also
    # persists the new token via async_update_entry(data=...), which fires
    # this same "update listener" mechanism; reloading on every one of those
    # would tear down and recreate every entity each time the token expires
    # (commonly hourly), causing brief periodic "Unavailable" flickers across
    # every entity even though nothing actually failed.
    known_options = dict(entry.options)

    async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Reload the integration only on a genuine options-flow change."""
        if dict(entry.options) == known_options:
            return
        await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _async_register_authorize_qr_service(hass)
    _async_register_get_engineering_code_service(hass)
    _async_register_send_test_command_service(hass)
    _async_register_send_test_mqtt_command_service(hass)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete what the entry saved on disk when it is removed."""
    await async_remove_seen(hass, entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        _async_remove_authorize_qr_service_if_unused(hass, entry)
        _async_remove_get_engineering_code_service_if_unused(hass, entry)
        _async_remove_send_test_command_service_if_unused(hass, entry)
        _async_remove_send_test_mqtt_command_service_if_unused(hass, entry)
    return unload_ok


def _async_clear_legacy_token_invalid_issue(hass: HomeAssistant) -> None:
    """Delete the "token_invalid" repair issue left behind by the old BeauGiles/ha-deepal.

    That integration (a different, earlier repo than this one, sharing the
    same "deepal" domain) created this issue on a token failure but never
    deleted it again on success, so it could linger forever for anyone
    migrating from it. This integration never creates that issue itself;
    deleting it is a no-op if it isn't there.
    """
    ir.async_delete_issue(hass, DOMAIN, "token_invalid")


def _async_register_authorize_qr_service(hass: HomeAssistant) -> None:
    """Register deepal.authorize_qr once, shared by every loaded entry.

    Ported from danperks/ha-deepal.
    """
    if hass.services.has_service(DOMAIN, SERVICE_AUTHORIZE_QR):
        return

    async def _async_handle_authorize_qr(call: ServiceCall) -> None:
        await async_handle_authorize_qr(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_AUTHORIZE_QR,
        _async_handle_authorize_qr,
        schema=_AUTHORIZE_QR_SCHEMA,
    )


async def async_handle_authorize_qr(hass: HomeAssistant, call: ServiceCall) -> None:
    """Authorise a head-unit location QR code for one loaded Deepal entry."""
    entry_id = call.data.get("entry_id")
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise HomeAssistantError("Deepal config entry was not found or is not loaded")
    else:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if len(entries) != 1:
            if entries:
                raise HomeAssistantError("Multiple Deepal entries are loaded; pass entry_id to deepal.authorize_qr")
            raise HomeAssistantError("No loaded Deepal entry is available for deepal.authorize_qr")
        entry = entries[0]
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        raise HomeAssistantError("Deepal entry is not loaded")
    try:
        await coordinator.async_authorize_qr_code(call.data["qr_code"])
    except DeepalApiError as err:
        raise HomeAssistantError(f"Deepal QR authorisation failed: {err}") from err


def _async_remove_authorize_qr_service_if_unused(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the shared QR service when the last Deepal entry unloads."""
    if any(item.entry_id != entry.entry_id for item in hass.config_entries.async_loaded_entries(DOMAIN)):
        return
    if hass.services.has_service(DOMAIN, SERVICE_AUTHORIZE_QR):
        hass.services.async_remove(DOMAIN, SERVICE_AUTHORIZE_QR)


def _async_register_get_engineering_code_service(hass: HomeAssistant) -> None:
    """Register deepal.get_engineering_code once, shared by every loaded entry."""
    if hass.services.has_service(DOMAIN, SERVICE_GET_ENGINEERING_CODE):
        return

    async def _async_handle(call: ServiceCall) -> ServiceResponse:
        return async_handle_get_engineering_code(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_ENGINEERING_CODE,
        _async_handle,
        schema=_GET_ENGINEERING_CODE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


def async_handle_get_engineering_code(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Return the head-unit engineering-menu codes for one Deepal vehicle.

    Computed locally from the VIN and date; nothing is sent to the car or cloud.
    """
    entry_id = call.data.get("entry_id")
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise HomeAssistantError("Deepal config entry was not found or is not loaded")
    else:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if len(entries) != 1:
            if entries:
                raise HomeAssistantError(
                    "Multiple Deepal entries are loaded; pass entry_id to deepal.get_engineering_code"
                )
            raise HomeAssistantError("No loaded Deepal entry is available for deepal.get_engineering_code")
        entry = entries[0]
    coordinator = getattr(entry, "runtime_data", None)
    data = getattr(coordinator, "data", None) or {}
    vin = (data.get("vehicle") or {}).get("vin")
    if not vin:
        raise HomeAssistantError("The vehicle's VIN is not known yet; try again after the next update")
    day = None
    if raw_date := call.data.get("date"):
        try:
            day = date.fromisoformat(raw_date)
        except ValueError as err:
            raise HomeAssistantError(f"Invalid date {raw_date!r}; use YYYY-MM-DD") from err
    try:
        return engineering_codes(vin, day)
    except ValueError as err:
        raise HomeAssistantError(str(err)) from err


def _async_remove_get_engineering_code_service_if_unused(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the shared engineering-code service when the last Deepal entry unloads."""
    if any(item.entry_id != entry.entry_id for item in hass.config_entries.async_loaded_entries(DOMAIN)):
        return
    if hass.services.has_service(DOMAIN, SERVICE_GET_ENGINEERING_CODE):
        hass.services.async_remove(DOMAIN, SERVICE_GET_ENGINEERING_CODE)


def _async_register_send_test_command_service(hass: HomeAssistant) -> None:
    """Register deepal.send_test_command once, shared by every loaded entry."""
    if hass.services.has_service(DOMAIN, SERVICE_SEND_TEST_COMMAND):
        return

    async def _async_handle_send_test_command(call: ServiceCall) -> None:
        await async_handle_send_test_command(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_TEST_COMMAND,
        _async_handle_send_test_command,
        schema=_SEND_TEST_COMMAND_SCHEMA,
    )


async def async_handle_send_test_command(hass: HomeAssistant, call: ServiceCall) -> None:
    """Experimental: send one raw signed command to a control endpoint (REST S07)."""
    entry_id = call.data.get("entry_id")
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise HomeAssistantError("Deepal config entry was not found or is not loaded")
    else:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if len(entries) != 1:
            if entries:
                raise HomeAssistantError("Multiple Deepal entries are loaded; pass entry_id to deepal.send_test_command")
            raise HomeAssistantError("No loaded Deepal entry is available for deepal.send_test_command")
        entry = entries[0]
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        raise HomeAssistantError("Deepal entry is not loaded")
    vehicle = (getattr(coordinator, "data", None) or {}).get("vehicle") or {}
    if coordinator.vehicle_uses_mqtt or vehicle_uses_sda(vehicle):
        raise HomeAssistantError("send_test_command only supports REST (S07) vehicles")
    try:
        command_id = await coordinator.client.send_test_command(
            vehicle_id=coordinator.vehicle_id,
            path=call.data["path"],
            payload=call.data.get("payload") or {},
            serial_type=call.data.get("serial_type", "1"),
        )
    except DeepalApiError as err:
        raise HomeAssistantError(f"Deepal test command failed: {err}") from err
    _LOGGER.warning("deepal.send_test_command sent (commandId=%s) to %s", command_id, call.data["path"])


def _async_remove_send_test_command_service_if_unused(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the shared test-command service when the last Deepal entry unloads."""
    if any(item.entry_id != entry.entry_id for item in hass.config_entries.async_loaded_entries(DOMAIN)):
        return
    if hass.services.has_service(DOMAIN, SERVICE_SEND_TEST_COMMAND):
        hass.services.async_remove(DOMAIN, SERVICE_SEND_TEST_COMMAND)


def _async_register_send_test_mqtt_command_service(hass: HomeAssistant) -> None:
    """Register deepal.send_test_mqtt_command once, shared by every loaded entry."""
    if hass.services.has_service(DOMAIN, SERVICE_SEND_TEST_MQTT_COMMAND):
        return

    async def _async_handle_send_test_mqtt_command(call: ServiceCall) -> None:
        await async_handle_send_test_mqtt_command(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_TEST_MQTT_COMMAND,
        _async_handle_send_test_mqtt_command,
        schema=_SEND_TEST_MQTT_COMMAND_SCHEMA,
    )


async def async_handle_send_test_mqtt_command(hass: HomeAssistant, call: ServiceCall) -> None:
    """Experimental: send one raw MQTT command (any Cnr_* method) to an S05 or S07."""
    entry_id = call.data.get("entry_id")
    if entry_id:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            raise HomeAssistantError("Deepal config entry was not found or is not loaded")
    else:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if len(entries) != 1:
            if entries:
                raise HomeAssistantError(
                    "Multiple Deepal entries are loaded; pass entry_id to deepal.send_test_mqtt_command"
                )
            raise HomeAssistantError("No loaded Deepal entry is available for deepal.send_test_mqtt_command")
        entry = entries[0]
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None:
        raise HomeAssistantError("Deepal entry is not loaded")
    vehicle = (getattr(coordinator, "data", None) or {}).get("vehicle") or {}
    if vehicle_uses_sda(vehicle) or not (coordinator.vehicle_uses_mqtt or vehicle_uses_tlv(vehicle)):
        raise HomeAssistantError("send_test_mqtt_command only supports S05 (MQTT) and S07 (TLV) vehicles")
    try:
        command_id = await coordinator.client.send_test_mqtt_command(
            vehicle_id=coordinator.vehicle_id,
            method=call.data["method"],
            service_code=call.data["service_code"],
            params=call.data.get("params") or {},
            encrypted=call.data.get("encrypted", True),
            skip_pin=call.data.get("skip_pin", False),
        )
    except DeepalApiError as err:
        raise HomeAssistantError(f"Deepal test MQTT command failed: {err}") from err
    _LOGGER.warning(
        "deepal.send_test_mqtt_command sent (commandId=%s) method=%s service_code=%s",
        command_id,
        call.data["method"],
        call.data["service_code"],
    )


def _async_remove_send_test_mqtt_command_service_if_unused(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the shared MQTT test-command service when the last Deepal entry unloads."""
    if any(item.entry_id != entry.entry_id for item in hass.config_entries.async_loaded_entries(DOMAIN)):
        return
    if hass.services.has_service(DOMAIN, SERVICE_SEND_TEST_MQTT_COMMAND):
        hass.services.async_remove(DOMAIN, SERVICE_SEND_TEST_MQTT_COMMAND)
