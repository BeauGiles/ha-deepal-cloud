"""Register the bundled Deepal Lovelace vehicle card."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

WWW_PATH = Path(__file__).parent / "www"
CARD_FILENAME = "deepal-vehicle-card.js"
CARD_URL_BASE = f"/{DOMAIN}_static"
CARD_URL = f"{CARD_URL_BASE}/{CARD_FILENAME}"

_FRONTEND_REGISTERED = "frontend_registered"


async def async_register_frontend(hass: HomeAssistant) -> None:
    """Serve www/ and inject the vehicle card script once per Home Assistant run."""
    data = hass.data.setdefault(DOMAIN, {})
    if data.get(_FRONTEND_REGISTERED):
        return

    card_path = WWW_PATH / CARD_FILENAME
    if not await hass.async_add_executor_job(card_path.is_file):
        _LOGGER.warning("Deepal vehicle card missing at %s", card_path)
        return

    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_BASE, str(WWW_PATH), False)]
    )

    version = "0"
    try:
        integration = await async_get_integration(hass, DOMAIN)
        version = str(integration.version or "0")
    except Exception:  # noqa: BLE001 - version is only used for cache busting
        _LOGGER.debug("Could not read Deepal integration version for card URL", exc_info=True)

    url = f"{CARD_URL}?v={version}"
    add_extra_js_url(hass, url)
    data[_FRONTEND_REGISTERED] = True
    data["card_url"] = url
    _LOGGER.debug("Registered Deepal vehicle card at %s", url)
