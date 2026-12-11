"""Bundled Deepal Lovelace vehicle card registration."""

from __future__ import annotations

import asyncio
import types
from pathlib import Path

from custom_components.deepal import frontend
from custom_components.deepal.const import DOMAIN


async def _run_sync(fn, *args):
    return fn(*args)


class TestFrontendCardPaths:
    def test_card_js_ships_with_the_integration(self):
        card = Path(frontend.WWW_PATH) / frontend.CARD_FILENAME
        assert card.is_file()
        text = card.read_text(encoding="utf-8")
        assert "deepal-vehicle-card" in text
        assert "Vehicle control" in text
        assert "drv_mileage" in text
        assert "doors_lock" in text

    def test_static_url_uses_domain(self):
        assert frontend.CARD_URL_BASE == f"/{DOMAIN}_static"
        assert frontend.CARD_URL.endswith("/deepal-vehicle-card.js")


class TestAsyncRegisterFrontend:
    def test_registers_static_path_and_extra_js_once(self, monkeypatch):
        registered_paths = []
        extra_urls = []
        hass_data: dict = {}

        class _Http:
            async def async_register_static_paths(self, configs):
                registered_paths.extend(configs)

        async def _get_integration(_hass, domain):
            assert domain == DOMAIN
            return types.SimpleNamespace(version="0.4.7-beta15")

        hass = types.SimpleNamespace(
            data=hass_data,
            http=_Http(),
            async_add_executor_job=_run_sync,
        )

        monkeypatch.setattr(frontend, "StaticPathConfig", lambda *a, **k: ("static", a, k))
        monkeypatch.setattr(frontend, "add_extra_js_url", lambda _hass, url: extra_urls.append(url))
        monkeypatch.setattr(frontend, "async_get_integration", _get_integration)

        asyncio.run(frontend.async_register_frontend(hass))
        asyncio.run(frontend.async_register_frontend(hass))

        assert len(registered_paths) == 1
        assert len(extra_urls) == 1
        assert extra_urls[0] == f"/{DOMAIN}_static/deepal-vehicle-card.js?v=0.4.7-beta15"
        assert hass_data[DOMAIN]["frontend_registered"] is True
        assert hass_data[DOMAIN]["card_url"] == extra_urls[0]

    def test_skips_when_card_file_missing(self, monkeypatch, tmp_path):
        hass_data: dict = {}
        registered_paths = []
        extra_urls = []

        class _Http:
            async def async_register_static_paths(self, configs):
                registered_paths.extend(configs)

        hass = types.SimpleNamespace(
            data=hass_data,
            http=_Http(),
            async_add_executor_job=_run_sync,
        )

        monkeypatch.setattr(frontend, "WWW_PATH", tmp_path)
        monkeypatch.setattr(frontend, "add_extra_js_url", lambda *_a, **_k: extra_urls.append(True))
        monkeypatch.setattr(
            frontend,
            "StaticPathConfig",
            lambda *a, **k: registered_paths.append((a, k)) or (a, k),
        )

        asyncio.run(frontend.async_register_frontend(hass))

        assert registered_paths == []
        assert extra_urls == []
        assert not hass_data.get(DOMAIN, {}).get("frontend_registered")
