"""Climate entity for Deepal cabin HVAC."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from .api import DeepalApiError, DeepalCommandAuthError, DeepalCommandNotReady
from .capabilities import controls_available, filter_offered
from .const import AC_MAX_TEMP_C, AC_MIN_TEMP_C, vehicle_uses_tlv
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity


def _tenths_c(value: Any) -> float | None:
    return (value / 10) if isinstance(value, int | float) else None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    async_add_entities(filter_offered(hass, coordinator, "climate", [(DeepalClimate(coordinator), "climate")]))
    _async_register_send_test_ac_command()


def _async_register_send_test_ac_command() -> None:
    """Register ``deepal.send_test_ac_command`` - experimental, see services.yaml."""
    try:
        platform = entity_platform.async_get_current_platform()
        platform.async_register_entity_service(
            "send_test_ac_command",
            {vol.Required("command"): cv.string},
            "async_send_test_ac_command",
        )
    except (RuntimeError, AttributeError):
        # Unit tests call async_setup_entry with no entity platform active.
        # Real Home Assistant raises RuntimeError for that; this repo's test
        # stub instead returns a stub object with no matching method, which
        # surfaces as an AttributeError.
        return


class _NativeTemperatures:
    """Temperature properties for Home Assistant 2026.11 and newer.

    Home Assistant renamed the unit and the current/target temperature
    properties to ``native_*`` and deprecated the plain names (removal 2027.11).
    """

    @property
    def native_temperature_unit(self) -> str:
        return UnitOfTemperature.CELSIUS

    @property
    def native_current_temperature(self) -> float | None:
        return self._current_temperature_c()

    @property
    def native_target_temperature(self) -> float | None:
        return self._target_temperature_c()


class _LegacyTemperatures:
    """Temperature properties for Home Assistant before 2026.11, which only know the plain names."""

    @property
    def temperature_unit(self) -> str:
        return UnitOfTemperature.CELSIUS

    @property
    def current_temperature(self) -> float | None:
        return self._current_temperature_c()

    @property
    def target_temperature(self) -> float | None:
        return self._target_temperature_c()


# Defining the plain names on a newer Home Assistant logs a deprecation warning,
# and the native names do not exist on an older one, so pick one set at import.
_TemperatureProperties = (
    _NativeTemperatures if hasattr(ClimateEntity, "native_target_temperature") else _LegacyTemperatures
)


class DeepalClimate(_TemperatureProperties, DeepalEntity, RestoreEntity, ClimateEntity):
    """Thermostat-style entity for the car-wide HVAC state.

    Read-only until remote commands are enabled, and always on the E07.
    """

    _attr_translation_key = "cabin_climate"
    _attr_name = "Cabin climate"
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]
    _attr_target_temperature_step = 0.5
    _attr_min_temp = AC_MIN_TEMP_C
    _attr_max_temp = AC_MAX_TEMP_C

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "cabin_climate")
        # The S07 drops half degrees: 23.5 came back as 23 and 20.5 as 20
        # (AU car, 2026-12-24).
        if vehicle_uses_tlv((coordinator.data or {}).get("vehicle") or {}):
            self._attr_target_temperature_step = 1
        # A target set while the climate is off: kept here and sent with the
        # next turn-on, because the car only takes a temperature in an AC-on
        # command (sending one switches the AC on).
        self._pending_target_c: float | None = None

    async def async_added_to_hass(self) -> None:
        """Bring back a target chosen while the climate was off, after a restart."""
        await super().async_added_to_hass()
        last = await self.async_get_last_extra_data()
        if last is None:
            return
        self._pending_target_c = restored_target_c(last.as_dict().get("pending_target"))
        if self._pending_target_c is not None and self.hvac_mode == HVACMode.HEAT_COOL:
            self._pending_target_c = None  # switched on meanwhile: the car's target applies

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Save only a target chosen here: the shown one is usually the car's own."""
        return RestoredExtraData({"pending_target": self._pending_target_c})

    def _current_temperature_c(self) -> float | None:
        return _tenths_c((self.condition.get("hvac") or {}).get("insideTemp"))

    def _target_temperature_c(self) -> float | None:
        if self._pending_target_c is not None:
            return self._pending_target_c
        return _tenths_c((self.condition.get("hvac") or {}).get("remoteTemp"))

    @property
    def supported_features(self) -> ClimateEntityFeature:
        if not controls_available(self.coordinator):
            return ClimateEntityFeature(0)
        # Without the on and off flags, climate.turn_on and turn_off are refused.
        return ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF

    @property
    def hvac_mode(self) -> HVACMode | None:
        hvac = self.condition.get("hvac") or {}
        ac_status = hvac.get("acStatus")
        if ac_status is None:
            return None
        return HVACMode.HEAT_COOL if ac_status != 0 else HVACMode.OFF

    @property
    def current_humidity(self) -> float | None:
        humidity = (self.condition.get("hvac") or {}).get("insideHumidity")
        return float(humidity) if isinstance(humidity, int | float) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        hvac = self.condition.get("hvac") or {}
        return {
            "outside_temperature": _tenths_c(hvac.get("outsideTemp")),
            "defrost_status": hvac.get("defrostStatus"),
            "inside_air_quality_level": hvac.get("insideAirQualityLevel"),
            "inside_pm25": hvac.get("insidePm25"),
            "target_temperature_requires_fan": True,
        }

    @callback
    def _handle_coordinator_update(self) -> None:
        # Climate switched on some other way (the app, a schedule): the car's
        # own target applies again.
        if self._pending_target_c is not None and self.hvac_mode == HVACMode.HEAT_COOL:
            self._pending_target_c = None
        super()._handle_coordinator_update()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        self._raise_if_read_only()
        temperature = kwargs.get("temperature")
        if temperature is None:
            return
        hvac_mode = kwargs.get("hvac_mode")
        if hvac_mode == HVACMode.OFF:
            self._pending_target_c = float(temperature)
            await self.async_turn_off()
            return
        if hvac_mode is None and self.hvac_mode != HVACMode.HEAT_COOL:
            # Off or unknown: don't start the AC just because the temperature changed.
            self._pending_target_c = float(temperature)
            self.async_write_ha_state()
            return
        await self._async_send(enabled=True, target_temperature=float(temperature))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        self._raise_if_read_only()
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        if hvac_mode == HVACMode.HEAT_COOL:
            await self.async_turn_on()
            return
        raise HomeAssistantError(f"Unsupported HVAC mode: {hvac_mode}")

    async def async_turn_on(self) -> None:
        self._raise_if_read_only()
        await self._async_send(enabled=True, target_temperature=self._target_temperature_c() or 21)

    async def async_turn_off(self) -> None:
        self._raise_if_read_only()
        await self._async_send(enabled=False, target_temperature=self._target_temperature_c() or 21)

    def _climate_is(self, enabled: bool) -> bool:
        """Whether the car reports the climate in the wanted state (or reports none)."""
        status = (self.condition.get("hvac") or {}).get("acStatus")
        return status is None or (status != 0) is enabled

    def _raise_if_read_only(self) -> None:
        if not controls_available(self.coordinator):
            raise HomeAssistantError("Climate control needs remote commands, which are off or not supported for this car")

    async def _async_send(self, *, enabled: bool, target_temperature: float) -> None:
        chosen = self._pending_target_c
        if enabled:
            # Starting: show the new target until the car reports it. Already
            # running: the car's own target applies.
            self._pending_target_c = target_temperature if self.hvac_mode == HVACMode.OFF else None
        try:
            await self._async_send_command(enabled=enabled, target_temperature=target_temperature)
            if enabled:
                self._pending_target_c = None
        except HomeAssistantError:
            if self.hvac_mode == HVACMode.OFF:
                self._pending_target_c = chosen  # it didn't start: keep the target for the next try
            raise

    async def _async_send_command(self, *, enabled: bool, target_temperature: float) -> None:
        try:
            if self.coordinator.vehicle_uses_mqtt:
                await self.async_execute_command(
                    lambda: self.coordinator.client.mqtt_control_air_conditioner(
                        vehicle_id=self.coordinator.vehicle_id,
                        enabled=enabled,
                        target_temp_c=target_temperature,
                    )
                )
            else:
                note_on = getattr(self.coordinator, "note_climate_on_requested", None)
                if enabled and note_on is not None:
                    note_on()
                await self.async_execute_command(
                    lambda: self.coordinator.client.control_air_conditioner(
                        vehicle_id=self.coordinator.vehicle_id,
                        enabled=enabled,
                        target_temp_c=target_temperature,
                    ),
                    # Live pushes move lastUpdatedAt all the time, so wait for
                    # the climate state itself.
                    is_done=lambda: self._climate_is(enabled),
                )
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal AC command failed: {err}") from err

    async def async_send_test_ac_command(self, command: str) -> None:
        """Experimental: send a raw, guessed ``command`` value to the
        air-conditioner endpoint, keeping every other field the same as a normal
        AC-on command. For testing undocumented vendor command strings found in
        the official app's code (e.g. rapid cooling/warming, pre-defrost, air
        purification) - unconfirmed to do anything, and never sent by this
        integration on its own. REST (S07) only: the MQTT (S05) command shape
        is unrelated.
        """
        self._raise_if_read_only()
        if self.coordinator.vehicle_uses_mqtt:
            raise HomeAssistantError("send_test_ac_command only supports REST (S07) vehicles")
        try:
            await self.async_execute_command(
                lambda: self.coordinator.client.control_air_conditioner(
                    vehicle_id=self.coordinator.vehicle_id,
                    enabled=True,
                    target_temp_c=self._target_temperature_c() or 21,
                    command=command,
                )
            )
        except DeepalCommandAuthError as err:
            self.raise_command_reauth_required(err)
        except (DeepalApiError, DeepalCommandNotReady) as err:
            raise HomeAssistantError(f"Deepal test AC command failed: {err}") from err


def restored_target_c(value: Any) -> float | None:
    """A saved target temperature, if it is a number the car accepts."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if AC_MIN_TEMP_C <= value <= AC_MAX_TEMP_C else None
