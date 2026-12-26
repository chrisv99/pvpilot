"""Sturing, accu meenemen en meldingen."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SCHAKELAARS
from .coordinator import PVpilotEntry
from .entity import PVpilotEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PVpilotEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        Knop(entry.runtime_data, key, naam, icon) for key, naam, icon, _ in SCHAKELAARS
    )


class Knop(PVpilotEntity, SwitchEntity):
    @property
    def is_on(self) -> bool:
        return self.coordinator.schakelaars[self.key]

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.zet_schakelaar(self.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.zet_schakelaar(self.key, False)
