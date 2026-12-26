"""Basis voor alle entiteiten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAAM, VERSIE
from .coordinator import Coordinator


class PVpilotEntity(CoordinatorEntity[Coordinator]):
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: Coordinator, key: str, naam: str, icon: str
    ) -> None:
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = f"{DOMAIN}_{key}"
        self._attr_name = naam
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)},
            name=NAAM,
            entry_type=DeviceEntryType.SERVICE,
            sw_version=VERSIE,
        )
