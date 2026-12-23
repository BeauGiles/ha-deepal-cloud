"""Config flow for Changan Deepal Cloud."""

from __future__ import annotations

import logging
import secrets
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DeepalApiError, DeepalClient, DeepalRateLimitError, _as_int, is_transient_error
from .const import (
    APP_ID_DEEPAL,
    APP_ID_OPTIONS,
    CONF_ACCESS_TOKEN,
    CONF_ACTIVE_REFRESH_INTERVAL,
    CONF_APP_ID,
    CONF_APP_VERSION,
    CONF_CA_USER_ID,
    CONF_CAC_TOKEN,
    CONF_CAC_USER_ID,
    CONF_CONTROL_PIN,
    CONF_COUNTRY,
    CONF_DEVICE_ID,
    CONF_EMAIL,
    CONF_ENABLE_API_LOGGING,
    CONF_ENABLE_COMMANDS,
    CONF_ENABLE_LIVE_MQTT,
    CONF_ENABLE_LOCATION,
    CONF_LANGUAGE,
    CONF_LOGIN_METHOD,
    CONF_LOW_TYRE_PRESSURE_KPA,
    CONF_PRIVATE_KEY,
    CONF_QR_AUTH_URL,
    CONF_RC_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLE_ID,
    DEFAULT_ACTIVE_REFRESH_INTERVAL,
    DEFAULT_APP_VERSION,
    DEFAULT_COUNTRY,
    DEFAULT_LANGUAGE,
    DEFAULT_LOW_TYRE_PRESSURE_KPA,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    LOGIN_DEFAULT_COUNTRY,
    live_mqtt_enabled,
    location_enabled,
    vehicle_needs_location_qr,
    vehicle_reports_location,
    vehicle_supports_commands,
    vehicle_supports_live_mqtt,
    vehicle_supports_mqtt_commands,
    vehicle_uses_mqtt,
)
from .countries import COUNTRIES

_LOGGER = logging.getLogger(__name__)

COUNTRY_OPTIONS = {code: country.label for code, country in COUNTRIES.items()}
COUNTRY_DIAL_CODES = {code: country.dial_code for code, country in COUNTRIES.items()}

LOGIN_METHOD_EMAIL = "email"
LOGIN_METHOD_PHONE = "phone"
LOGIN_METHOD_PASSWORD = "password"
LOGIN_METHOD_OPTIONS = {
    LOGIN_METHOD_EMAIL: "Email code",
    LOGIN_METHOD_PHONE: "Phone/SMS code",
    LOGIN_METHOD_PASSWORD: "Password (experimental)",
}


class DeepalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Deepal."""

    VERSION = 1
    _email_login: dict[str, Any]
    _phone_login: dict[str, Any]
    _login_result: dict[str, Any]
    _reauth_entry: config_entries.ConfigEntry | None = None
    _reconfiguring: bool = False
    _app_id: str = APP_ID_DEEPAL

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Choose the app-compatible login flow."""
        if user_input is not None:
            self._app_id = user_input.get(CONF_APP_ID, APP_ID_DEEPAL)
            if user_input[CONF_LOGIN_METHOD] == LOGIN_METHOD_EMAIL:
                return await self.async_step_email()
            if user_input[CONF_LOGIN_METHOD] == LOGIN_METHOD_PASSWORD:
                return await self.async_step_password()
            return await self.async_step_phone()

        schema = vol.Schema(
            {
                vol.Required(CONF_LOGIN_METHOD, default=LOGIN_METHOD_EMAIL): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(LOGIN_METHOD_OPTIONS),
                        translation_key="login_method",
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_APP_ID, default=self._default_app_id()): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(APP_ID_OPTIONS),
                        translation_key="app_id",
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_reauth(self, entry_data: dict[str, Any]):
        """Repair an existing entry whose app session has been invalidated."""
        if self._reconfiguring:
            self._reauth_entry = self._get_reconfigure_entry()
        else:
            entry_id = self.context.get("entry_id")
            self._reauth_entry = self.hass.config_entries.async_get_entry(entry_id) if entry_id else None
        for name in ("_email_login", "_phone_login", "_login_result"):
            if hasattr(self, name):
                delattr(self, name)
        return await self.async_step_user()

    def _default_app_id(self) -> str:
        """Pre-select the entry's own app when logging in again, else the Deepal app."""
        if self._reauth_entry is not None:
            app_id = self._reauth_entry.data.get(CONF_APP_ID)
            if app_id in APP_ID_OPTIONS:
                return app_id
        return APP_ID_DEEPAL

    def _default_country(self) -> str:
        """Pre-select the entry's own country when logging in again, else Australia."""
        if self._reauth_entry is not None:
            country = self._reauth_entry.data.get(CONF_COUNTRY)
            if country in COUNTRY_OPTIONS:
                return country
        return LOGIN_DEFAULT_COUNTRY

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None):
        """Log in again from the entry's Reconfigure menu item.

        Runs the same login as a reauth: a fresh session and command-signing
        key for the same vehicle, keeping the entry, its entities and options.
        """
        self._reconfiguring = True
        return await self.async_step_reauth(dict(self._get_reconfigure_entry().data))

    async def async_step_phone(self, user_input: dict[str, Any] | None = None):
        """Start the app-compatible phone/SMS login flow."""
        errors: dict[str, str] = {}
        if user_input is not None:
            selected_country = user_input.get(CONF_COUNTRY, DEFAULT_COUNTRY)
            country_code = COUNTRY_DIAL_CODES[selected_country]
            device_id = secrets.token_hex(16)
            private_key_pem, pub_key = DeepalClient.generate_login_keypair()
            client = DeepalClient(
                async_get_clientsession(self.hass),
                access_token="",
                refresh_token=None,
                country=selected_country,
                language=DEFAULT_LANGUAGE,
                app_version=DEFAULT_APP_VERSION,
                app_id=self._app_id,
                device_id=device_id,
                private_key_pem=private_key_pem,
            )
            try:
                await client.send_auth_code(
                    country_code=country_code,
                    mobile=user_input["mobile"],
                )
            except DeepalRateLimitError:
                errors["base"] = "too_many_codes"
            except DeepalApiError as err:
                _LOGGER.warning("Deepal SMS code request failed for country=%s: %s", selected_country, err)
                errors["base"] = (
                    "account_not_registered" if "CAC_1_1_01_024" in str(err) else "send_code_failed"
                )
            else:
                self._phone_login = {
                    **user_input,
                    "country_code": country_code,
                    CONF_COUNTRY: selected_country,
                    CONF_LANGUAGE: DEFAULT_LANGUAGE,
                    CONF_APP_VERSION: DEFAULT_APP_VERSION,
                    CONF_DEVICE_ID: device_id,
                    CONF_PRIVATE_KEY: private_key_pem,
                    "pub_key": pub_key,
                }
                return await self.async_step_sms_sent()

        schema = vol.Schema(
            {
                vol.Required(CONF_COUNTRY, default=self._previous("_phone_login", CONF_COUNTRY) or self._default_country()): vol.In(COUNTRY_OPTIONS),
                vol.Required("mobile", default=self._previous("_phone_login", "mobile") or ""): str,
            }
        )
        return self.async_show_form(
            step_id="phone",
            data_schema=schema,
            errors=errors,
        )

    def _password_schema(self, account: str = "", country: str | None = None) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_COUNTRY, default=country or self._default_country()): vol.In(COUNTRY_OPTIONS),
                vol.Required("account", default=account): str,
                vol.Required("password"): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
            }
        )

    async def async_step_password(self, user_input: dict[str, Any] | None = None):
        """Experimental: log in with the Deepal account password.

        The password is used once to get a session and is not stored, so a
        later re-login asks for it again.
        """
        errors: dict[str, str] = {}
        account = ""
        country: str | None = None
        if user_input is not None:
            account = str(user_input.get("account") or "").strip()
            country = user_input.get(CONF_COUNTRY, DEFAULT_COUNTRY)
            password = str(user_input.get("password") or "")
            if not account or not password:
                errors["base"] = "password_login_failed"
            else:
                device_id = secrets.token_hex(16)
                private_key_pem, pub_key = DeepalClient.generate_login_keypair()
                info = {
                    CONF_COUNTRY: country,
                    CONF_LANGUAGE: DEFAULT_LANGUAGE,
                    CONF_APP_VERSION: DEFAULT_APP_VERSION,
                    CONF_DEVICE_ID: device_id,
                    CONF_PRIVATE_KEY: private_key_pem,
                    "pub_key": pub_key,
                }
                if "@" in account:
                    info[CONF_EMAIL] = account
                client = self._code_client(info)
                try:
                    login = await client.login_by_password(
                        account=account,
                        password=password,
                        sales_country=country,
                        pub_key=pub_key,
                        country_code=COUNTRY_DIAL_CODES.get(country),
                    )
                    vehicles = await client.vehicles()
                except DeepalRateLimitError:
                    errors["base"] = "too_many_codes"
                except DeepalApiError as err:
                    # The error code helps work out the real request format.
                    _LOGGER.warning("Deepal password login failed for country=%s: %s", country, err)
                    errors["base"] = "password_login_failed"
                else:
                    if not vehicles:
                        errors["base"] = "no_vehicles"
                    else:
                        if self._reauth_entry is not None:
                            return await self._async_finish_reauth(login, vehicles, info, code_step="password")
                        self._login_result = {"login": login, "vehicles": vehicles, "info": info}
                        if vehicle_uses_mqtt(vehicles[0]) and not vehicle_supports_mqtt_commands(vehicles[0]):
                            return await self._async_create_login_entry(
                                login, vehicles, info, enable_commands=False, control_pin=""
                            )
                        return await self.async_step_commands()
        return self.async_show_form(
            step_id="password",
            data_schema=self._password_schema(account, country),
            errors=errors,
        )

    async def async_step_email(self, user_input: dict[str, Any] | None = None):
        """Start the app-compatible email-code login flow."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = str(user_input[CONF_EMAIL]).strip()
            selected_country = user_input.get(CONF_COUNTRY, DEFAULT_COUNTRY)
            device_id = secrets.token_hex(16)
            private_key_pem, pub_key = DeepalClient.generate_login_keypair()
            client = DeepalClient(
                async_get_clientsession(self.hass),
                access_token="",
                refresh_token=None,
                country=selected_country,
                language=DEFAULT_LANGUAGE,
                app_version=DEFAULT_APP_VERSION,
                app_id=self._app_id,
                device_id=device_id,
                private_key_pem=private_key_pem,
            )
            try:
                await client.send_email_auth_code(email=email)
            except DeepalRateLimitError:
                errors["base"] = "too_many_codes"
            except DeepalApiError as err:
                _LOGGER.warning("Deepal email code request failed for country=%s: %s", selected_country, err)
                errors["base"] = (
                    "account_not_registered" if "CAC_1_1_01_024" in str(err) else "send_email_code_failed"
                )
            else:
                self._email_login = {
                    **user_input,
                    CONF_EMAIL: email,
                    CONF_COUNTRY: selected_country,
                    CONF_LANGUAGE: DEFAULT_LANGUAGE,
                    CONF_APP_VERSION: DEFAULT_APP_VERSION,
                    CONF_DEVICE_ID: device_id,
                    CONF_PRIVATE_KEY: private_key_pem,
                    "pub_key": pub_key,
                }
                return await self.async_step_email_sent()

        schema = vol.Schema(
            {
                vol.Required(CONF_COUNTRY, default=self._previous("_email_login", CONF_COUNTRY) or self._default_country()): vol.In(COUNTRY_OPTIONS),
                vol.Required(CONF_EMAIL, default=self._previous("_email_login", CONF_EMAIL) or ""): str,
            }
        )
        return self.async_show_form(
            step_id="email",
            data_schema=schema,
            errors=errors,
        )

    def _previous(self, login_attr: str, key: str) -> Any:
        """Return a value typed earlier in this flow, to pre-fill "Change email/number"."""
        return (getattr(self, login_attr, None) or {}).get(key)

    def _code_client(self, info: dict[str, Any]) -> DeepalClient:
        """Return a login client with the same device id and key the code was sent for."""
        return DeepalClient(
            async_get_clientsession(self.hass),
            access_token="",
            refresh_token=None,
            country=info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
            language=info.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
            app_version=info.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
            app_id=self._app_id,
            device_id=info[CONF_DEVICE_ID],
            private_key_pem=info[CONF_PRIVATE_KEY],
        )

    async def async_step_email_sent(self, user_input: dict[str, Any] | None = None):
        """After the email code is requested: enter it, resend it or change the address."""
        if not hasattr(self, "_email_login"):
            return await self.async_step_email()
        return self.async_show_menu(
            step_id="email_sent",
            menu_options=["email_code", "email_resend", "email"],
            description_placeholders={"destination": str(self._email_login[CONF_EMAIL])},
        )

    async def async_step_email_resend(self, user_input: dict[str, Any] | None = None):
        """Request the email code again for the same address and device."""
        if not hasattr(self, "_email_login"):
            return await self.async_step_email()
        info = self._email_login
        try:
            await self._code_client(info).send_email_auth_code(email=info[CONF_EMAIL])
        except DeepalRateLimitError:
            return await self._async_code_form_error("email_code", "too_many_codes")
        except DeepalApiError as err:
            _LOGGER.warning("Deepal email code resend failed: %s", err)
            return await self._async_code_form_error("email_code", "send_email_code_failed")
        return await self.async_step_email_sent()

    async def async_step_sms_sent(self, user_input: dict[str, Any] | None = None):
        """After the SMS code is requested: enter it, resend it or change the number."""
        if not hasattr(self, "_phone_login"):
            return await self.async_step_phone()
        info = self._phone_login
        return self.async_show_menu(
            step_id="sms_sent",
            menu_options=["sms", "sms_resend", "phone"],
            description_placeholders={"destination": f"+{info['country_code']} {info['mobile']}"},
        )

    async def async_step_sms_resend(self, user_input: dict[str, Any] | None = None):
        """Request the SMS code again for the same number and device."""
        if not hasattr(self, "_phone_login"):
            return await self.async_step_phone()
        info = self._phone_login
        try:
            await self._code_client(info).send_auth_code(country_code=info["country_code"], mobile=info["mobile"])
        except DeepalRateLimitError:
            return await self._async_code_form_error("sms", "too_many_codes")
        except DeepalApiError as err:
            _LOGGER.warning("Deepal SMS code resend failed: %s", err)
            return await self._async_code_form_error("sms", "send_code_failed")
        return await self.async_step_sms_sent()

    async def _async_code_form_error(self, step_id: str, error: str):
        """Show a code form with an error, keeping the way back to the menu."""
        schema = vol.Schema(
            {
                vol.Optional("auth_code", default=""): str,
                vol.Optional("start_over", default=False): bool,
            }
        )
        return self.async_show_form(step_id=step_id, data_schema=schema, errors={"base": error})

    async def async_step_email_code(self, user_input: dict[str, Any] | None = None):
        """Complete email login with the verification code."""
        if not hasattr(self, "_email_login"):
            return await self.async_step_email()

        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("start_over"):
                return await self.async_step_email_sent()
            auth_code = str(user_input.get("auth_code") or "").strip()
            if not auth_code:
                errors["base"] = "bad_email_code"
            else:
                info = self._email_login
                client = DeepalClient(
                    async_get_clientsession(self.hass),
                    access_token="",
                    refresh_token=None,
                    country=info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
                    language=info.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
                    app_version=info.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
                    app_id=self._app_id,
                    device_id=info[CONF_DEVICE_ID],
                    private_key_pem=info[CONF_PRIVATE_KEY],
                )
                try:
                    login = await client.login_by_email_code(
                        email=info[CONF_EMAIL],
                        auth_code=auth_code,
                        sales_country=info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
                        pub_key=info["pub_key"],
                    )
                    vehicles = await client.vehicles()
                except DeepalRateLimitError:
                    errors["base"] = "too_many_codes"
                except DeepalApiError as err:
                    if "APP_1_1_07_002" in str(err):
                        errors["base"] = "bad_email_code"
                    else:
                        errors["base"] = "login_failed"
                else:
                    if not vehicles:
                        errors["base"] = "no_vehicles"
                    else:
                        if self._reauth_entry is not None:
                            return await self._async_finish_reauth(login, vehicles, info, code_step="email_code")
                        self._login_result = {"login": login, "vehicles": vehicles, "info": info}
                        if vehicle_uses_mqtt(vehicles[0]) and not vehicle_supports_mqtt_commands(vehicles[0]):
                            return await self._async_create_login_entry(
                                login,
                                vehicles,
                                info,
                                enable_commands=False,
                                control_pin="",
                            )
                        return await self.async_step_commands()

        schema = vol.Schema(
            {
                vol.Optional("auth_code", default=""): str,
                vol.Optional("start_over", default=False): bool,
            }
        )
        return self.async_show_form(step_id="email_code", data_schema=schema, errors=errors)

    async def async_step_sms(self, user_input: dict[str, Any] | None = None):
        """Complete phone login with the SMS code."""
        if not hasattr(self, "_phone_login"):
            return await self.async_step_phone()

        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("start_over"):
                return await self.async_step_sms_sent()
            auth_code = str(user_input.get("auth_code") or "").strip()
            if not auth_code:
                errors["base"] = "bad_sms_code"
            else:
                info = self._phone_login
                client = DeepalClient(
                    async_get_clientsession(self.hass),
                    access_token="",
                    refresh_token=None,
                    country=info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
                    language=info.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
                    app_version=info.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
                    app_id=self._app_id,
                    device_id=info[CONF_DEVICE_ID],
                    private_key_pem=info[CONF_PRIVATE_KEY],
                )
                try:
                    login = await client.login_by_mobile_code(
                        country_code=info["country_code"],
                        mobile=info["mobile"],
                        auth_code=auth_code,
                        sales_country=info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
                        pub_key=info["pub_key"],
                    )
                    vehicles = await client.vehicles()
                except DeepalRateLimitError:
                    errors["base"] = "too_many_codes"
                except DeepalApiError as err:
                    if "APP_1_1_07_002" in str(err):
                        errors["base"] = "bad_sms_code"
                    else:
                        errors["base"] = "login_failed"
                else:
                    if not vehicles:
                        errors["base"] = "no_vehicles"
                    else:
                        if self._reauth_entry is not None:
                            return await self._async_finish_reauth(login, vehicles, info)
                        self._login_result = {"login": login, "vehicles": vehicles, "info": info}
                        if vehicle_uses_mqtt(vehicles[0]) and not vehicle_supports_mqtt_commands(vehicles[0]):
                            return await self._async_create_login_entry(
                                login,
                                vehicles,
                                info,
                                enable_commands=False,
                                control_pin="",
                            )
                        return await self.async_step_commands()

        schema = vol.Schema(
            {
                vol.Optional("auth_code", default=""): str,
                vol.Optional("start_over", default=False): bool,
            }
        )
        return self.async_show_form(step_id="sms", data_schema=schema, errors=errors)

    async def async_step_commands(self, user_input: dict[str, Any] | None = None):
        """Choose whether remote commands should be enabled during setup."""
        errors: dict[str, str] = {}
        if user_input is not None:
            enable_commands = bool(user_input.get(CONF_ENABLE_COMMANDS, False))
            control_pin = str(user_input.get(CONF_CONTROL_PIN) or "").strip()
            if enable_commands and not control_pin:
                errors[CONF_CONTROL_PIN] = "pin_required"
            else:
                login = self._login_result["login"]
                vehicles = self._login_result["vehicles"]
                info = self._login_result["info"]
                return await self._async_create_login_entry(
                    login,
                    vehicles,
                    info,
                    enable_commands=enable_commands,
                    control_pin=control_pin,
                )

        schema = vol.Schema(
            {
                vol.Optional(CONF_ENABLE_COMMANDS, default=False): bool,
                vol.Optional(CONF_CONTROL_PIN): str,
            }
        )
        return self.async_show_form(step_id="commands", data_schema=schema, errors=errors)

    async def _async_create_login_entry(
        self,
        login: dict[str, Any],
        vehicles: list[dict[str, Any]],
        info: dict[str, Any],
        *,
        enable_commands: bool,
        control_pin: str,
    ):
        """Create a config entry from a successful app login."""
        vehicle = vehicles[0]
        vehicle_id = str(vehicle["carId"])
        await self.async_set_unique_id(vehicle_id)
        self._abort_if_unique_id_configured()
        commands_ok = not vehicle_uses_mqtt(vehicle) or vehicle_supports_mqtt_commands(vehicle)
        data = {
            CONF_VEHICLE_ID: vehicle_id,
            CONF_ACCESS_TOKEN: login["token"],
            CONF_REFRESH_TOKEN: login.get("refreshToken"),
            CONF_CAC_TOKEN: login.get("cacToken"),
            CONF_USER_ID: login.get("userId"),
            CONF_CA_USER_ID: login.get("caUserId"),
            CONF_CAC_USER_ID: login.get("cacUserId"),
            CONF_COUNTRY: info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
            CONF_LANGUAGE: info.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
            CONF_APP_VERSION: info.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
            CONF_APP_ID: self._app_id,
            CONF_DEVICE_ID: info[CONF_DEVICE_ID],
            CONF_PRIVATE_KEY: info[CONF_PRIVATE_KEY],
            CONF_ENABLE_COMMANDS: enable_commands and commands_ok,
            # Off for new entries; turn on under Configure -> Vehicle location.
            CONF_ENABLE_LOCATION: False,
        }
        if control_pin and commands_ok:
            data[CONF_CONTROL_PIN] = control_pin
        title = vehicle.get("vin") or vehicle.get("modelName") or f"Deepal {vehicle_id}"
        return self.async_create_entry(title=title, data=data)

    async def _async_finish_reauth(
        self,
        login: dict[str, Any],
        vehicles: list[dict[str, Any]],
        info: dict[str, Any],
        *,
        code_step: str = "sms",
    ):
        """Update the existing entry with fresh app-login material."""
        assert self._reauth_entry is not None
        existing_vehicle_id = str(self._reauth_entry.data[CONF_VEHICLE_ID])
        vehicle = next((item for item in vehicles if str(item.get("carId")) == existing_vehicle_id), None)
        if vehicle is None:
            schema = (
                self._password_schema(str(info.get(CONF_EMAIL) or ""), info.get(CONF_COUNTRY))
                if code_step == "password"
                else vol.Schema({vol.Required("auth_code"): str})
            )
            return self.async_show_form(step_id=code_step, data_schema=schema, errors={"base": "wrong_account"})

        new_data = dict(self._reauth_entry.data)
        new_data.update(
            {
                CONF_ACCESS_TOKEN: login["token"],
                CONF_REFRESH_TOKEN: login.get("refreshToken"),
                CONF_CAC_TOKEN: login.get("cacToken"),
                CONF_USER_ID: login.get("userId"),
                CONF_CA_USER_ID: login.get("caUserId"),
                CONF_CAC_USER_ID: login.get("cacUserId"),
                CONF_COUNTRY: info.get(CONF_COUNTRY, DEFAULT_COUNTRY),
                CONF_LANGUAGE: info.get(CONF_LANGUAGE, DEFAULT_LANGUAGE),
                CONF_APP_VERSION: info.get(CONF_APP_VERSION, DEFAULT_APP_VERSION),
                CONF_APP_ID: self._app_id,
                CONF_DEVICE_ID: info[CONF_DEVICE_ID],
                CONF_PRIVATE_KEY: info[CONF_PRIVATE_KEY],
            }
        )
        if vehicle_uses_mqtt(vehicle) and not vehicle_supports_mqtt_commands(vehicle):
            new_data[CONF_ENABLE_COMMANDS] = False
            new_data.pop(CONF_CONTROL_PIN, None)
        # rcToken is session-derived. A stored control PIN can mint a fresh rcToken later.
        new_data.pop(CONF_RC_TOKEN, None)
        return self.async_update_reload_and_abort(
            self._reauth_entry,
            data_updates=new_data,
            reason="reconfigure_successful" if self._reconfiguring else "reauth_successful",
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        """Create the options flow."""
        return DeepalOptionsFlow()


class DeepalOptionsFlow(config_entries.OptionsFlow):
    """Options flow for Deepal.

    Fields that do nothing for the configured vehicle are left out of the
    form (for example remote commands and live MQTT on an E07), and their
    stored values are kept as they are.
    """

    def _vehicle(self) -> dict[str, Any] | None:
        """Return the loaded vehicle, or None when the entry is not loaded."""
        coordinator = getattr(self.config_entry, "runtime_data", None)
        vehicle = ((getattr(coordinator, "data", None) or {}).get("vehicle")) if coordinator else None
        return vehicle if isinstance(vehicle, dict) and vehicle else None

    def _stored_pin(self) -> str:
        """Return the PIN currently saved for this entry."""
        data = self.config_entry.data | self.config_entry.options
        return str(data.get(CONF_CONTROL_PIN) or "").strip()

    async def _async_pin_error(self, pin: str) -> str | None:
        """Check a changed PIN against the account before saving it.

        Only called when the PIN changed: every wrong try counts against the
        account's attempt limit, so an unchanged PIN is never re-sent. When
        the entry isn't loaded there's no session to check with, so the PIN is
        saved as before and checked at the first command.
        """
        coordinator = getattr(self.config_entry, "runtime_data", None)
        client = getattr(coordinator, "client", None)
        if client is None:
            return None
        try:
            await client.check_control_code(pin)
        except DeepalApiError as err:
            if is_transient_error(err):
                # The network or the server failed, not the PIN: say so
                # instead of calling a good PIN wrong.
                _LOGGER.warning("Deepal: couldn't check the new control PIN: %s", err)
                return "pin_check_failed"
            _LOGGER.warning("Deepal: the new control PIN was not accepted: %s", err)
            return "pin_invalid"
        return None

    def _location_sharing_on(self) -> bool:
        """Return whether the car currently reports location sharing as on."""
        coordinator = getattr(self.config_entry, "runtime_data", None)
        condition = ((getattr(coordinator, "data", None) or {}).get("condition")) if coordinator else None
        loc = condition.get("locationGeo") if isinstance(condition, dict) else None
        return isinstance(loc, dict) and _as_int(loc.get("locationSwitch")) == 1

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            qr_auth_url = str(user_input.pop(CONF_QR_AUTH_URL, "") or "").strip()
            if CONF_ENABLE_COMMANDS in user_input and CONF_CONTROL_PIN not in user_input:
                # The PIN field was shown and emptied: Home Assistant leaves an
                # empty optional field out, which would bring the old PIN back.
                user_input[CONF_CONTROL_PIN] = ""
            options = {**self.config_entry.options, **user_input}
            pin = str(options.get(CONF_CONTROL_PIN) or "").strip()
            pin_error = None
            if pin and pin != self._stored_pin():
                pin_error = await self._async_pin_error(pin)
            if options.get(CONF_ENABLE_COMMANDS) and not pin:
                errors[CONF_CONTROL_PIN] = "pin_required"
            elif pin_error:
                errors[CONF_CONTROL_PIN] = pin_error
            elif qr_auth_url:
                coordinator = getattr(self.config_entry, "runtime_data", None)
                try:
                    if coordinator is None:
                        raise DeepalApiError("Deepal entry is not loaded")
                    await coordinator.async_authorize_qr_code(qr_auth_url)
                except (DeepalApiError, HomeAssistantError):
                    errors[CONF_QR_AUTH_URL] = "qr_auth_failed"
                else:
                    return self.async_create_entry(title="", data=options)
            else:
                return self.async_create_entry(title="", data=options)

        data = self.config_entry.data | self.config_entry.options
        vehicle = self._vehicle()
        # Unknown vehicle (entry not loaded): show everything rather than guess.
        commands = vehicle is None or vehicle_supports_commands(vehicle)
        live_mqtt = vehicle is None or vehicle_supports_live_mqtt(vehicle)
        location = vehicle is None or vehicle_reports_location(vehicle)
        # The QR link only turns location sharing on, and only the S05 uses
        # one: hide it on other cars, while location is off, and while the
        # car already shares its position.
        location_qr = vehicle is None or (
            vehicle_needs_location_qr(vehicle) and location_enabled(data) and not self._location_sharing_on()
        )

        fields: dict[Any, Any] = {
            vol.Optional(CONF_SCAN_INTERVAL, default=data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=30,
                    max=3600,
                    mode=selector.NumberSelectorMode.BOX,
                    step=1,
                    unit_of_measurement="s",
                )
            ),
        }
        if commands:
            # The S05 gets fresh data over MQTT and never uses the vehicle refresh.
            if not (vehicle is not None and vehicle_uses_mqtt(vehicle)):
                fields[
                    vol.Optional(
                        CONF_ACTIVE_REFRESH_INTERVAL,
                        default=data.get(CONF_ACTIVE_REFRESH_INTERVAL, DEFAULT_ACTIVE_REFRESH_INTERVAL),
                    )
                ] = selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=60,
                        max=3600,
                        mode=selector.NumberSelectorMode.BOX,
                        step=1,
                        unit_of_measurement="s",
                    )
                )
            # Suggested, not a default: an emptied field is left out of the
            # submitted form, and a default would put the old PIN back.
            fields[
                vol.Optional(CONF_CONTROL_PIN, description={"suggested_value": data.get(CONF_CONTROL_PIN, "")})
            ] = str
            fields[vol.Optional(CONF_ENABLE_COMMANDS, default=data.get(CONF_ENABLE_COMMANDS, False))] = bool
        fields[vol.Optional(CONF_ENABLE_API_LOGGING, default=data.get(CONF_ENABLE_API_LOGGING, False))] = bool
        if live_mqtt:
            fields[vol.Optional(CONF_ENABLE_LIVE_MQTT, default=live_mqtt_enabled(data, vehicle))] = bool
        fields[
            vol.Optional(
                CONF_LOW_TYRE_PRESSURE_KPA,
                default=data.get(CONF_LOW_TYRE_PRESSURE_KPA, DEFAULT_LOW_TYRE_PRESSURE_KPA),
            )
        ] = selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=150,
                max=350,
                mode=selector.NumberSelectorMode.BOX,
                step=1,
                unit_of_measurement="kPa",
            )
        )
        if location:
            fields[vol.Optional(CONF_ENABLE_LOCATION, default=location_enabled(data))] = bool
        if location_qr:
            fields[vol.Optional(CONF_QR_AUTH_URL, default="")] = str
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)
