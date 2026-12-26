"""Elke 30 seconden: bronnen lezen, rekenen en de Envoy-limiet bijwerken.

Er gaat per keer hooguit één opdracht naar de Envoy: de Enphase-integratie
stuurt limiet en schakelaar samen, en een tweede opdracht direct erna zou de
eerste met de oude waarde overschrijven.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import timedelta
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import const as c
from .kern.regeling import (
    VRIJ,
    Besluit,
    Instellingen,
    Meting,
    Regelaar,
    accu_volgt,
    prijs_op,
)

_LOGGER = logging.getLogger(__name__)

type PVpilotEntry = ConfigEntry[Coordinator]


@dataclass
class Data:
    besluit: Besluit
    probleem: str | None
    # De gekozen bronnen, voor het dashboard. None = niet beschikbaar.
    bronnen: dict[str, float | None]


class Coordinator(DataUpdateCoordinator[Data]):
    config_entry: PVpilotEntry

    def __init__(self, hass: HomeAssistant, entry: PVpilotEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=c.NAAM,
            update_interval=timedelta(seconds=c.TIK_S),
        )
        self.conf: dict[str, Any] = {**entry.data, **entry.options}
        self.regelaar = Regelaar()
        standaard = Instellingen()
        self.instellingen = {i.key: getattr(standaard, i.key) for i in c.INSTELLINGEN}
        self.schakelaars = {key: aan for key, _, _, aan in c.SCHAKELAARS}
        self._store: Store[dict] = Store(hass, 1, f"{c.DOMAIN}.{entry.entry_id}")
        self._probleem_sinds: float | None = None
        self._gemeld: str | None = None
        self._afwijking_sinds: float | None = None

    async def laden(self) -> None:
        data = await self._store.async_load() or {}
        for doel, sleutel in (
            (self.instellingen, "instellingen"),
            (self.schakelaars, "schakelaars"),
        ):
            doel.update({k: v for k, v in data.get(sleutel, {}).items() if k in doel})

    async def bewaren(self) -> None:
        await self._store.async_save(
            {"instellingen": self.instellingen, "schakelaars": self.schakelaars}
        )

    async def zet_schakelaar(self, key: str, aan: bool) -> None:
        was = self.schakelaars[key]
        self.schakelaars[key] = aan
        await self.bewaren()
        if key == "sturing" and aan != was:
            self.regelaar = Regelaar()
            self._afwijking_sinds = None
            if not aan:
                await self.vrijgeven()
        await self.async_refresh()

    # ── Lezen ──

    def _state(self, key: str) -> State | None:
        entiteit = self.conf.get(key)
        state = self.hass.states.get(entiteit) if entiteit else None
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return state

    def _getal(self, key: str, max_oud_s: float | None = None) -> float | None:
        """Waarde als getal, vermogen altijd in W."""
        if (state := self._state(key)) is None:
            return None
        if max_oud_s is not None:
            oud = (dt_util.utcnow() - state.last_reported).total_seconds()
            if oud > max_oud_s:
                return None
        try:
            waarde = float(state.state)
        except ValueError:
            return None
        if state.attributes.get("unit_of_measurement") == "kW":
            waarde *= 1000
        return waarde

    def _accu_modus(self) -> str | None:
        """De modus die nu echt geldt, of None als die niet bekend is.

        Een lopende opdracht (van de strategie) gaat voor de gekozen modus.
        """
        opdracht = self._state(c.CONF_ACCU_OPDRACHT)
        if opdracht and opdracht.state != "Geen":
            return opdracht.state
        modus = self._state(c.CONF_ACCU_MODUS)
        return modus.state if modus else None

    def _instellingen(self) -> Instellingen:
        namen = {f.name for f in fields(Instellingen)}
        i = Instellingen(
            **{k: v for k, v in self.instellingen.items() if k in namen},
            accu_meenemen=self.schakelaars["accu_meenemen"],
        )
        # Het maximum van de accu zelf gaat voor de eigen instelling.
        if (maximum := self._getal(c.CONF_ACCU_MAXIMUM)) is not None:
            i.accu_vol = maximum
        return i

    def _zonhoogte(self) -> float | None:
        zon = self.hass.states.get("sun.sun")
        return zon.attributes.get("elevation") if zon else None

    def _meting(self, i: Instellingen) -> Meting:
        nu = dt_util.utcnow().timestamp()
        imp, exp = self._getal(c.CONF_IMPORT), self._getal(c.CONF_EXPORT)
        lijst = self._state(c.CONF_PRIJSLIJST)
        if lijst and (straks := prijs_op(lijst.attributes, nu + i.vooruit * 60)):
            imp, exp = straks
        oud = i.verouderd * 60
        modus = self._accu_modus()
        # Zonder ingestelde modus telt alleen het laadpercentage en vermogen.
        overschot, vraag = (
            accu_volgt(modus) if self.conf.get(c.CONF_ACCU_MODUS) else (True, True)
        )
        return Meting(
            t=nu,
            export=exp,
            import_=imp,
            p1=self._getal(c.CONF_P1, oud),
            soc=self._getal(c.CONF_ACCU_SOC, oud),
            accu=self._getal(c.CONF_ACCU_VERMOGEN, oud),
            volgt_overschot=overschot,
            volgt_vraag=vraag,
            snel_laden=modus == "Snel laden",
            productie=self._getal(c.CONF_PRODUCTIE, oud),
            zonhoogte=self._zonhoogte(),
        )

    def _verbruik(self, bronnen: dict[str, float | None]) -> float | None:
        """Wat het huis gebruikt: opwek plus net, min wat de accu in gaat."""
        p1, productie = bronnen[c.CONF_P1], bronnen[c.CONF_PRODUCTIE]
        # Geen accu ingesteld telt als 0; een accu zonder meting niet.
        accu = (
            bronnen[c.CONF_ACCU_VERMOGEN] if self.conf.get(c.CONF_ACCU_VERMOGEN) else 0
        )
        if p1 is None or productie is None or accu is None:
            return None
        # De meters lopen niet precies gelijk: nooit onder nul.
        return round(max(productie + p1 - accu, 0))

    # ── Sturen ──

    async def _roep(self, domein: str, actie: str, key: str, **data: Any) -> None:
        await self.hass.services.async_call(
            domein, actie, {"entity_id": self.conf[key], **data}, blocking=True
        )

    async def vrijgeven(self) -> None:
        """Begrenzing uit. Fouten worden gelogd, niet doorgegeven."""
        try:
            await self._roep("switch", "turn_off", c.CONF_SCHAKELAAR)
        except HomeAssistantError:
            _LOGGER.exception("Begrenzing uitzetten mislukt")

    async def _stuur(self, b: Besluit) -> str | None:
        """Breng de Envoy naar het besluit; geeft een probleem of None."""
        limiet, schakelaar = (
            self._getal(c.CONF_LIMIET),
            self._state(c.CONF_SCHAKELAAR),
        )
        if limiet is None or schakelaar is None:
            return "Envoy niet bereikbaar"
        aan = schakelaar.state == "on"
        try:
            if b.stand == VRIJ and aan:
                await self._roep("switch", "turn_off", c.CONF_SCHAKELAAR)
            elif round(limiet) != b.limiet:
                await self._roep("number", "set_value", c.CONF_LIMIET, value=b.limiet)
            elif not aan and b.stand != VRIJ:
                await self._roep("switch", "turn_on", c.CONF_SCHAKELAAR)
            else:
                self._afwijking_sinds = None
                return None
        except HomeAssistantError as fout:
            return f"Opdracht aan de Envoy mislukt: {fout}"
        nu = dt_util.utcnow().timestamp()
        self._afwijking_sinds = self._afwijking_sinds or nu
        if nu - self._afwijking_sinds > c.OVERNAME_NA_S:
            return "De Envoy neemt de limiet niet over"
        return None

    async def _meld(self, probleem: str | None) -> None:
        nu = dt_util.utcnow().timestamp()
        if probleem is None:
            self._probleem_sinds = None
            if self._gemeld:
                self._gemeld = None
                persistent_notification.async_dismiss(self.hass, c.DOMAIN)
            return
        self._probleem_sinds = self._probleem_sinds or nu
        if (
            not self.schakelaars["melding"]
            or self._gemeld == probleem
            or nu - self._probleem_sinds < c.MELDING_NA_S
        ):
            return
        self._gemeld = probleem
        persistent_notification.async_create(self.hass, probleem, c.NAAM, c.DOMAIN)
        if dienst := self.conf.get(c.CONF_MELDING):
            domein, _, naam = dienst.partition(".")
            try:
                await self.hass.services.async_call(
                    domein, naam, {"title": c.NAAM, "message": probleem}
                )
            except HomeAssistantError:
                _LOGGER.exception("Melding via %s mislukt", dienst)

    async def _async_update_data(self) -> Data:
        i = self._instellingen()
        besluit = self.regelaar.stap(self._meting(i), i)
        probleem = besluit.probleem
        if self.schakelaars["sturing"]:
            probleem = await self._stuur(besluit) or probleem
        await self._meld(probleem if self.schakelaars["sturing"] else None)
        bronnen = {
            key: self._getal(key)
            for key in (
                c.CONF_IMPORT,
                c.CONF_EXPORT,
                c.CONF_P1,
                c.CONF_PRODUCTIE,
                c.CONF_ACCU_VERMOGEN,
            )
        }
        bronnen["verbruik"] = self._verbruik(bronnen)
        return Data(besluit, probleem, bronnen)
