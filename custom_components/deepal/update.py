"""Firmware update entity for Deepal vehicles, from the 2.0 vota OTA backend.

The overseas 2.0 app exposes a richer OTA backend than the ``ota_status``
sensor uses: installed and latest version strings, install / issue dates,
estimated install time, upgrade state and progress, and multi-language release
notes, keyed by VIN under ``/app-apigw/ota-service/.../vota``. Confirmed on the
AU S07 (beta29).

This entity is read-only: it reports the state and never triggers an install
(no ``UpdateEntityFeature.INSTALL``), so it cannot start a firmware update. The
``ota_status`` sensor stays as the fallback for cars where vota does not answer.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import short_firmware_version
from .coordinator import DeepalDataUpdateCoordinator
from .entity import DeepalEntity

# Upgrade states that mean a firmware update is actively running on the car.
_IN_PROGRESS_STATES = {"DOWNLOADING", "INSTALLING", "UPGRADING"}
# Preferred release-note languages, in order.
_NOTE_LANGS = ("en-AU", "en-GB", "en-US", "en")


def _pick_release_note(notes: Any) -> str | None:
    """Return the best-language release note from a vota ``releaseNotes`` list."""
    if not isinstance(notes, list):
        return None
    by_lang = {n.get("lang"): n.get("releaseNote") for n in notes if isinstance(n, dict)}
    for lang in _NOTE_LANGS:
        if by_lang.get(lang):
            return by_lang[lang]
    for note in notes:
        if isinstance(note, dict) and note.get("releaseNote"):
            return note["releaseNote"]
    return None


def _ms_to_iso(value: Any) -> str | None:
    """Convert an epoch-milliseconds value to an ISO string, or None."""
    if not isinstance(value, int | float) or value <= 0:
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC).isoformat()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: DeepalDataUpdateCoordinator = entry.runtime_data
    # Only REST (S07) cars reach vota; MQTT (S05) and SDA (E07) cars skip it.
    if coordinator.vehicle_uses_mqtt:
        return
    added = False

    @callback
    def _add_once_answered() -> None:
        """Create the entity once vota has answered, now or at a later poll."""
        nonlocal added
        if not added and (coordinator.data or {}).get("ota_vota"):
            added = True
            async_add_entities([DeepalFirmwareUpdate(coordinator)])

    _add_once_answered()
    if not added:
        entry.async_on_unload(coordinator.async_add_listener(_add_once_answered))


class DeepalFirmwareUpdate(DeepalEntity, UpdateEntity):
    """The car's firmware, read from the vota OTA backend."""

    _attr_translation_key = "firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES | UpdateEntityFeature.PROGRESS

    def __init__(self, coordinator: DeepalDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "firmware_update")

    @property
    def entity_picture(self) -> str | None:
        """No picture, so Home Assistant shows the firmware icon instead of the brand logo.

        UpdateEntity falls back to the brand logo whenever the picture is None, so the
        property is overridden.
        """
        return None

    def _vota(self) -> dict[str, Any]:
        return (self.coordinator.data or {}).get("ota_vota") or {}

    @property
    def available(self) -> bool:
        # CoordinatorEntity.available is last_update_success; read it directly so
        # the entity only shows when the coordinator is healthy and vota answered.
        healthy = getattr(self.coordinator, "last_update_success", True)
        return bool(healthy and (self._vota().get("current_version") or {}).get("version"))

    @property
    def installed_version(self) -> str | None:
        current = self._vota().get("current_version") or {}
        version = current.get("version") or (self.coordinator.data or {}).get("firmware_version")
        return short_firmware_version(version)

    @property
    def latest_version(self) -> str | None:
        info = (self._vota().get("latest_version") or {}).get("versionInfo") or {}
        latest = short_firmware_version(info.get("version"))
        # When the car has no newer firmware, report the installed version so
        # Home Assistant shows "Up to date" rather than an empty latest.
        return latest or self.installed_version

    @property
    def in_progress(self) -> bool:
        return (self._vota().get("upgrade_status") or {}).get("state") in _IN_PROGRESS_STATES

    @property
    def update_percentage(self) -> int | None:
        if not self.in_progress:
            return None
        process = (self._vota().get("upgrade_status") or {}).get("process")
        return int(process) if isinstance(process, int | float) else None

    async def async_release_notes(self) -> str | None:
        """Return the release notes for the latest firmware (falls back to installed)."""
        vota = self._vota()
        latest_notes = ((vota.get("latest_version") or {}).get("versionInfo") or {}).get("releaseNotes")
        note = _pick_release_note(latest_notes)
        if not note:
            note = _pick_release_note((vota.get("current_version") or {}).get("releaseNotes"))
        return note

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        vota = self._vota()
        current = vota.get("current_version") or {}
        upgrade = vota.get("upgrade_status") or {}
        info = (vota.get("latest_version") or {}).get("versionInfo") or {}
        return {
            "install_date": _ms_to_iso(current.get("installDate")),
            "issue_date": _ms_to_iso(current.get("issueDate")),
            "estimated_install_minutes": current.get("estimatedInstallTime"),
            "update_state": upgrade.get("state"),
            "update_stage": upgrade.get("stage"),
            "task_id": upgrade.get("taskId") or info.get("taskId"),
        }
