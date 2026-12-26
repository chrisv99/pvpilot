"""De regeling, zonder Home Assistant.

Teken: P1 positief bij afname; accuvermogen positief bij laden.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math

VRIJ, EIGEN, UIT = "vrij", "eigen", "uit"
# Zoveel onder het maximum geldt de accu als "kan nog meer laden".
ACCU_RUIMTE_W = 200
# Een verlaging zo kort na vrijgeven voor de accu = de accu nam niet mee.
ACCU_PROEF_S = 1200
# Zoveel van de middelperiode moet gemeten zijn voor er bijgesteld wordt.
DEKKING = 0.8
# Modi van Accupilot waarin de accu zelf meeregelt met het huis. In de andere
# modi (ook Snel laden en Handmatig) staat het vermogen vast: dan zegt de P1
# al hoeveel zon er te veel of te weinig is.
VOLGT_OVERSCHOT = ("Nul op de meter", "Alleen laden")
VOLGT_VRAAG = ("Nul op de meter", "Alleen ontladen")


def accu_volgt(modus: str | None) -> tuple[bool, bool]:
    """(neemt extra zon op, ontlaadt wat het huis vraagt)."""
    return modus in VOLGT_OVERSCHOT, modus in VOLGT_VRAAG


@dataclass
class Instellingen:
    doel_teruglevering: float = 200  # W
    grens_export: float = 0.0  # €/kWh
    grens_import: float = 0.0  # €/kWh
    interval_omlaag: float = 10  # min
    interval_omhoog: float = 5  # min
    middelperiode: float = 5  # min
    vooruit: float = 5  # min
    min_stap: float = 2  # %
    limiet_min: float = 0  # %
    limiet_max: float = 100  # %
    panelen_vermogen: float = 3900  # W bij 100%
    accu_vol: float = 100  # %
    accu_max_laden: float = 4000  # W
    accu_wachttijd: float = 30  # min
    verouderd: float = 15  # min
    accu_meenemen: bool = True
    zonhoogte: float = 5  # ° boven de horizon; eronder geen sturing


@dataclass
class Meting:
    t: float
    export: float | None
    import_: float | None
    p1: float | None  # None = ontbreekt of verouderd
    soc: float | None = None
    accu: float | None = None
    volgt_overschot: bool = True  # de accu neemt extra zon op
    volgt_vraag: bool = True  # ontladen gaat terug als er meer zon is
    snel_laden: bool = False  # laadt vast op vol vermogen, ook van het net
    productie: float | None = None  # None = onbekend of verouderd
    zonhoogte: float | None = None  # None = onbekend: gewoon sturen


@dataclass
class Besluit:
    stand: str
    limiet: int  # %, bij VRIJ altijd 100
    reden: str
    probleem: str | None = None


def prijs_op(lijst: dict | None, t: float) -> tuple[float, float] | None:
    """(import, export) op tijdstip t uit {start, interval_s, import, export}."""
    try:
        i = int((t - lijst["start"]) // lijst["interval_s"])
        if i < 0:
            return None
        return float(lijst["import"][i]), float(lijst["export"][i])
    except KeyError, IndexError, TypeError, ValueError, ZeroDivisionError:
        return None


class Regelaar:
    def __init__(self) -> None:
        self.stand = VRIJ
        self.limiet = 100
        self._monsters: deque[tuple[float, float]] = deque()
        self._gewijzigd: float | None = None
        self._accu_vrij: float | None = None
        self._accu_blok = 0.0
        self._snel = False

    def stap(self, m: Meting, i: Instellingen) -> Besluit:
        self._meet(m, i)
        if m.snel_laden and not self._snel:
            self._accu_blok = 0.0  # nieuwe situatie: opnieuw proberen
        self._snel = m.snel_laden
        if m.zonhoogte is not None and m.zonhoogte < i.zonhoogte:
            # Geen opwek van betekenis. 's Avonds gaat de begrenzing er zo af
            # terwijl de omvormers nog wakker zijn.
            return self._vrij("Zon te laag: begrenzing uit")
        if m.export is None or m.import_ is None:
            return self._vrij("Prijzen ontbreken: geen begrenzing", "Prijzen ontbreken")
        if m.import_ < i.grens_import:
            self.stand, self.limiet = UIT, 0
            self._gewijzigd = None
            return Besluit(UIT, 0, "Importprijs onder de grens: zon uit")
        if m.export >= i.grens_export:
            return self._vrij("Exportprijs niet onder de grens")
        if m.p1 is None:
            return self._vrij(
                "P1 ontbreekt: geen begrenzing", "P1-meting ontbreekt of is verouderd"
            )
        if self.stand == VRIJ:
            self.limiet, self._gewijzigd = 100, None
        self.stand = EIGEN
        laag, hoog = int(i.limiet_min), int(max(i.limiet_min, i.limiet_max))
        begrensd = min(max(self.limiet, laag), hoog)
        if begrensd != self.limiet:
            self.limiet = begrensd
        reden = self._regel(m, i, laag, hoog)
        return Besluit(EIGEN, self.limiet, reden)

    def _vrij(self, reden: str, probleem: str | None = None) -> Besluit:
        self.stand, self.limiet = VRIJ, 100
        self._gewijzigd = self._accu_vrij = None
        return Besluit(VRIJ, 100, reden, probleem)

    def _meet(self, m: Meting, i: Instellingen) -> None:
        """Bewaar het tekort: afname plus wat de meeregelende accu levert."""
        if m.p1 is None:
            self._monsters.clear()
            return
        volgt = i.accu_meenemen and m.volgt_vraag
        ontladen = max(-(m.accu or 0), 0) if volgt else 0
        self._monsters.append((m.t, m.p1 + ontladen))
        while self._monsters[0][0] < m.t - i.middelperiode * 60:
            self._monsters.popleft()

    def _sinds(self, t: float) -> float:
        return math.inf if self._gewijzigd is None else t - self._gewijzigd

    def _zet(self, t: float, limiet: int) -> None:
        self.limiet, self._gewijzigd = limiet, t

    def _accu_kan_laden(self, m: Meting, i: Instellingen) -> bool:
        if not i.accu_meenemen or m.soc is None or m.soc >= i.accu_vol:
            return False
        if m.snel_laden:
            # Ook op vol vermogen: elke watt zon scheelt een watt van het net.
            return True
        return (
            m.volgt_overschot
            and m.accu is not None
            and m.accu < i.accu_max_laden - ACCU_RUIMTE_W
        )

    def _regel(self, m: Meting, i: Instellingen, laag: int, hoog: int) -> str:
        if (
            self.limiet < hoog
            and self._accu_kan_laden(m, i)
            and m.t >= self._accu_blok
            and (m.snel_laden or self._sinds(m.t) >= i.interval_omhoog * 60)
        ):
            self._zet(m.t, hoog)
            self._accu_vrij = m.t
            return "Accu kan laden: begrenzing eraf"
        if m.t - self._monsters[0][0] < DEKKING * i.middelperiode * 60:
            return "Wachten op genoeg metingen"
        tekort = sum(w for _, w in self._monsters) / len(self._monsters)
        fout = tekort + i.doel_teruglevering  # positief = meer zon nodig
        # Na vrijgeven voor de accu niet de lange wachttijd: neemt de accu niet
        # mee, dan gaat de hele opbrengst het net op.
        kort = fout > 0 or self._accu_vrij is not None
        interval = i.interval_omhoog if kort else i.interval_omlaag
        if self._sinds(m.t) < interval * 60:
            return "Wachten tot het volgende bijstellen"
        basis = self.limiet / 100 * i.panelen_vermogen
        if fout < 0 and m.productie is not None:
            # Wat de panelen nu leveren kan ver onder de limiet liggen.
            basis = min(basis, m.productie)
        nieuw = math.ceil(round((basis + fout) / i.panelen_vermogen * 100, 6))
        nieuw = min(max(nieuw, laag), hoog)
        if (fout > 0) != (nieuw > self.limiet) or nieuw == self.limiet:
            return "Op het doel"
        if abs(nieuw - self.limiet) < i.min_stap and nieuw not in (laag, hoog):
            return "Op het doel"
        if fout < 0 and self._accu_vrij is not None:
            if m.t - self._accu_vrij <= ACCU_PROEF_S:
                self._accu_blok = m.t + i.accu_wachttijd * 60
            self._accu_vrij = None
        self._zet(m.t, nieuw)
        return "Verhoogd: te weinig zon" if fout > 0 else "Verlaagd: te veel op het net"
