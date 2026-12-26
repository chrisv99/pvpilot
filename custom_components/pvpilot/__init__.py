"""PVpilot: begrenst de zonnepanelen bij een negatieve prijs."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from . import const as c
from .coordinator import Coordinator, PVpilotEntry


async def async_setup_entry(hass: HomeAssistant, entry: PVpilotEntry) -> bool:
    coordinator = Coordinator(hass, entry)
    await coordinator.laden()
    entry.runtime_data = coordinator
    # De eerste ronde zet na een herstart een oude begrenzing uit als die niet
    # meer nodig is.
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, c.PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_opties_gewijzigd))
    return True


async def _opties_gewijzigd(hass: HomeAssistant, entry: PVpilotEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PVpilotEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, c.PLATFORMS)
    if ok and entry.runtime_data.schakelaars["sturing"]:
        # Niemand regelt meer: de panelen niet begrensd achterlaten.
        await entry.runtime_data.vrijgeven()
    return ok
