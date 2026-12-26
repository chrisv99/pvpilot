"""Wat PVpilot doet en waarom."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import const as c
from .coordinator import Coordinator, Data, PVpilotEntry
from .entity import PVpilotEntity

STANDEN = {"vrij": "Vrij", "eigen": "Eigen gebruik", "uit": "Uit"}
SENSOREN: tuple[tuple[str, str, str, str | None, Callable[[Data], Any]], ...] = (
    ("stand", "Stand", "mdi:solar-power-variant", None, lambda d: STANDEN[d.besluit.stand]),
    ("gewenste_limiet", "Gewenste limiet", "mdi:percent", "%", lambda d: d.besluit.limiet),
    ("reden", "Reden", "mdi:information-outline", None, lambda d: d.besluit.reden),
    ("probleem", "Probleem", "mdi:alert-circle-outline", None, lambda d: d.probleem or "Geen"),
)  # fmt: skip
BRONNEN = (
    ("importprijs", "Importprijs", "mdi:transmission-tower-import", "€/kWh", lambda d: d.bronnen[c.CONF_IMPORT]),
    ("exportprijs", "Exportprijs", "mdi:transmission-tower-export", "€/kWh", lambda d: d.bronnen[c.CONF_EXPORT]),
    ("netvermogen", "Netvermogen", "mdi:transmission-tower", "W", lambda d: d.bronnen[c.CONF_P1]),
    ("productie", "Productie panelen", "mdi:solar-power", "W", lambda d: d.bronnen[c.CONF_PRODUCTIE]),
    ("verbruik", "Verbruik", "mdi:home-lightning-bolt", "W", lambda d: d.bronnen["verbruik"]),
    ("accuvermogen", "Accuvermogen", "mdi:home-battery", "W", lambda d: d.bronnen[c.CONF_ACCU_VERMOGEN]),
)  # fmt: skip


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PVpilotEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(Waarde(entry.runtime_data, *s) for s in (*SENSOREN, *BRONNEN))


class Waarde(PVpilotEntity, SensorEntity):
    def __init__(
        self,
        coordinator: Coordinator,
        key: str,
        naam: str,
        icon: str,
        eenheid: str | None,
        lees: Callable[[Data], Any],
    ) -> None:
        super().__init__(coordinator, key, naam, icon)
        self._attr_native_unit_of_measurement = eenheid
        self._lees = lees

    @property
    def native_value(self) -> Any:
        return self._lees(self.coordinator.data)
