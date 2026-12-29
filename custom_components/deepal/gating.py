"""Create sensors only once the vehicle actually reports them.

Cars differ in what they report (an S07 has no speed or gear, an S05 no outside
temperature, an E07 reports different signals again). Instead of creating every
sensor and leaving many "Unknown" forever, an entity is added once its data has
been seen, and added later if the data first appears later (for example when the
car wakes after an empty first report).

Entities that already exist in the entity registry for this config entry are
always kept, so upgrading never removes anything and a value that is missing
after a restart hides nothing. An entity deleted from the registry comes back
only once the car reports its data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.storage import Store

from .const import DOMAIN

Predicate = Callable[[dict[str, Any]], bool]
Candidate = tuple[Any, Predicate]


def partition(
    candidates: Iterable[Candidate],
    *,
    existing: set[str],
    data: dict[str, Any],
) -> tuple[list[Any], list[Candidate]]:
    """Split candidates into (entities to add now, candidates still pending).

    An entity is added when it already exists in the registry or its predicate
    is true for the current data.
    """
    to_add: list[Any] = []
    pending: list[Candidate] = []
    for entity, supported in candidates:
        if entity.unique_id in existing or supported(data):
            to_add.append(entity)
        else:
            pending.append((entity, supported))
    return to_add, pending


async def async_add_supported(
    hass: Any,
    entry: ConfigEntry,
    coordinator: Any,
    async_add_entities: AddEntitiesCallback,
    candidates: list[Candidate],
    platform: str,
) -> None:
    """Add the supported candidates now and the rest as soon as they are reported."""
    registry = er.async_get(hass)
    existing = {
        item.unique_id
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.domain == platform
    }
    # Up to 0.5.1-beta22 a saved list brought deleted entities back.
    await _seen_store(hass, entry.entry_id, platform).async_remove()

    to_add, pending = partition(candidates, existing=existing, data=coordinator.data or {})
    if to_add:
        async_add_entities(to_add)

    if not pending:
        return

    @callback
    def _check() -> None:
        nonlocal pending
        newly, pending = partition(pending, existing=set(), data=coordinator.data or {})
        if newly:
            async_add_entities(newly)

    entry.async_on_unload(coordinator.async_add_listener(_check))


#: Platforms that add entities once the car reports them (async_add_supported).
GATED_PLATFORMS = ("binary_sensor", "sensor")


def _seen_store(hass: HomeAssistant, entry_id: str, platform: str) -> Store[list[str]]:
    return Store(hass, 1, f"{DOMAIN}_{entry_id}_{platform}_seen")


async def async_remove_seen(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the lists of reported entities older versions saved, when an entry is removed."""
    for platform in GATED_PLATFORMS:
        await _seen_store(hass, entry_id, platform).async_remove()
