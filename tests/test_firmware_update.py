"""The firmware update entity, built from the 2.0 vota OTA backend.

Confirmed on a real AU S07 (beta29): the vota reads return the installed and
latest version as "Deepal OS 2.5.2.1", plus install/issue dates, estimated
install time, upgrade state/progress and multi-language release notes. The
entity trims the "Deepal OS " prefix so versions read as "2.5.2.1", and is
read-only (never triggers an install).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from custom_components.deepal import update
from custom_components.deepal.const import short_firmware_version

RELEASE_NOTES = [
    {"lang": "en-GB", "releaseNote": "GB note"},
    {"lang": "en-AU", "releaseNote": "AU note"},
    {"lang": "zh-CN", "releaseNote": "CN note"},
]


def _vota(*, installed="Deepal OS 2.5.2.1", latest="Deepal OS 2.5.2.1", state="INSTALLED", process=0):
    return {
        "current_version": {
            "version": installed,
            "installDate": 1777363855259,
            "issueDate": 1776312648000,
            "estimatedInstallTime": 100,
            "releaseNotes": RELEASE_NOTES,
        },
        "latest_version": {
            "existLatest": True,
            "versionInfo": {
                "version": latest,
                "taskId": "d4e8860fd75decfb1831c366a08e96e0",
                "releaseNotes": RELEASE_NOTES,
            },
        },
        "upgrade_status": {"state": state, "process": process, "stage": 1, "taskId": "d4e8860f"},
    }


def _make_entity(*, vota=None, firmware_version=None, last_update_success=True):
    entity = object.__new__(update.DeepalFirmwareUpdate)
    data = {"ota_vota": vota, "firmware_version": firmware_version}
    entity.coordinator = SimpleNamespace(data=data, last_update_success=last_update_success)
    return entity


class TestVersionShortening:
    def test_strips_deepal_os_prefix(self):
        assert short_firmware_version("Deepal OS 2.5.2.1") == "2.5.2.1"

    def test_leaves_a_bare_version_alone(self):
        assert short_firmware_version("2.5.2.1") == "2.5.2.1"

    def test_handles_none_and_empty(self):
        assert short_firmware_version(None) is None
        assert short_firmware_version("") == ""

    def test_entity_installed_and_latest_are_short(self):
        entity = _make_entity(vota=_vota())
        assert entity.installed_version == "2.5.2.1"
        assert entity.latest_version == "2.5.2.1"


class TestUpdateAvailability:
    def test_up_to_date_reports_latest_equal_to_installed(self):
        entity = _make_entity(vota=_vota(installed="Deepal OS 2.5.2.1", latest="Deepal OS 2.5.2.1"))
        assert entity.installed_version == entity.latest_version

    def test_newer_firmware_shows_as_available(self):
        entity = _make_entity(vota=_vota(installed="Deepal OS 2.5.2.1", latest="Deepal OS 2.6.0.0"))
        assert entity.installed_version == "2.5.2.1"
        assert entity.latest_version == "2.6.0.0"

    def test_latest_falls_back_to_installed_when_missing(self):
        vota = _vota()
        vota["latest_version"] = {}
        entity = _make_entity(vota=vota)
        assert entity.latest_version == "2.5.2.1"

    def test_installed_falls_back_to_firmware_version(self):
        vota = _vota()
        vota["current_version"] = {"version": None}
        entity = _make_entity(vota=vota, firmware_version="Deepal OS 2.4.0.0")
        # available needs a current version, but installed still resolves the fallback
        assert entity.installed_version == "2.4.0.0"

    def test_unavailable_without_a_current_version(self):
        vota = _vota()
        vota["current_version"] = {}
        entity = _make_entity(vota=vota)
        assert entity.available is False

    def test_available_with_data(self):
        assert _make_entity(vota=_vota()).available is True


class TestProgress:
    def test_not_in_progress_when_installed(self):
        entity = _make_entity(vota=_vota(state="INSTALLED", process=0))
        assert entity.in_progress is False
        assert entity.update_percentage is None

    def test_in_progress_while_downloading(self):
        entity = _make_entity(vota=_vota(state="DOWNLOADING", process=42))
        assert entity.in_progress is True
        assert entity.update_percentage == 42


class TestReleaseNotesAndAttributes:
    def test_release_notes_prefer_en_au(self):
        entity = _make_entity(vota=_vota())
        assert asyncio.run(entity.async_release_notes()) == "AU note"

    def test_attributes_expose_dates_and_task(self):
        attrs = _make_entity(vota=_vota()).extra_state_attributes
        assert attrs["install_date"].startswith("2026-")
        assert attrs["issue_date"].startswith("2026-")
        assert attrs["estimated_install_minutes"] == 100
        assert attrs["update_state"] == "INSTALLED"
        assert attrs["task_id"] == "d4e8860f"


class TestSetupGating:
    def _run_setup(self, *, mqtt, vota):
        added, added_later = [], []
        coordinator = SimpleNamespace(
            vehicle_uses_mqtt=mqtt,
            data={"ota_vota": vota},
            last_update_success=True,
            vehicle_id="VID1",
        )
        coordinator.async_add_listener = lambda update: added_later.append(update)
        entry = SimpleNamespace(runtime_data=coordinator, async_on_unload=lambda _: None)
        asyncio.run(update.async_setup_entry(None, entry, lambda ents: added.extend(ents)))
        self.coordinator, self.listeners = coordinator, added_later
        return added

    def test_added_for_rest_car_with_vota(self):
        assert len(self._run_setup(mqtt=False, vota=_vota())) == 1

    def test_skipped_for_mqtt_car(self):
        assert self._run_setup(mqtt=True, vota=_vota()) == []

    def test_skipped_without_vota(self):
        assert self._run_setup(mqtt=False, vota=None) == []

    def test_added_once_when_vota_answers_later(self):
        added = self._run_setup(mqtt=False, vota=None)
        self.listeners[0]()
        assert added == []
        self.coordinator.data = {"ota_vota": _vota()}
        self.listeners[0]()
        self.listeners[0]()
        assert len(added) == 1


class TestIcon:
    def test_no_entity_picture_so_the_firmware_icon_shows(self):
        # UpdateEntity would otherwise fall back to the brand logo.
        assert _make_entity(vota=_vota()).entity_picture is None
