"""Vaste waarden en de lijst instellingen."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.const import Platform

DOMAIN = "pvpilot"
NAAM = "PVpilot"
VERSIE = "0.2.0"
PLATFORMS = [Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

# Bronnen (config flow)
CONF_EXPORT = "exportprijs"
CONF_IMPORT = "importprijs"
CONF_PRIJSLIJST = "prijslijst"
CONF_P1 = "p1_vermogen"
CONF_LIMIET = "limiet"
CONF_SCHAKELAAR = "limiet_schakelaar"
CONF_PRODUCTIE = "productie"
CONF_ACCU_SOC = "accu_soc"
CONF_ACCU_VERMOGEN = "accu_vermogen"
CONF_ACCU_MAXIMUM = "accu_maximum"
CONF_ACCU_MODUS = "accu_modus"
CONF_ACCU_OPDRACHT = "accu_opdracht"
CONF_MELDING = "meldingsdienst"

TIK_S = 30
# Zo lang mag een probleem duren voor er een melding komt (herstarten e.d.).
MELDING_NA_S = 120
# Zo lang mag de Envoy erover doen om een nieuwe waarde te tonen.
OVERNAME_NA_S = 180


@dataclass(frozen=True)
class Instelling:
    """Een instelling als getal. De beginwaarde staat in kern.Instellingen."""

    key: str
    naam: str
    laag: float
    hoog: float
    stap: float
    eenheid: str
    icon: str


INSTELLINGEN: tuple[Instelling, ...] = (
    Instelling("doel_teruglevering", "Doel teruglevering", 0, 2000, 10, "W", "mdi:transmission-tower-export"),
    Instelling("grens_export", "Begrenzen onder exportprijs", -0.5, 0.5, 0.001, "€/kWh", "mdi:cash-minus"),
    Instelling("grens_import", "Zon uit onder importprijs", -0.5, 0.5, 0.001, "€/kWh", "mdi:cash-remove"),
    Instelling("interval_omlaag", "Interval omlaag", 1, 60, 1, "min", "mdi:timer-arrow-down-outline"),
    Instelling("interval_omhoog", "Interval omhoog", 1, 60, 1, "min", "mdi:timer-arrow-up-outline"),
    Instelling("middelperiode", "Periode voor het gemiddelde", 1, 30, 1, "min", "mdi:chart-bell-curve"),
    Instelling("vooruit", "Vooruit schakelen", 0, 14, 1, "min", "mdi:clock-fast"),
    Instelling("min_stap", "Kleinste aanpassing", 1, 20, 1, "%", "mdi:stairs"),
    Instelling("limiet_min", "Laagste limiet bij eigen gebruik", 0, 100, 1, "%", "mdi:arrow-collapse-down"),
    Instelling("limiet_max", "Hoogste limiet bij eigen gebruik", 0, 100, 1, "%", "mdi:arrow-collapse-up"),
    Instelling("panelen_vermogen", "Vermogen panelen bij 100%", 500, 20000, 10, "W", "mdi:solar-power"),
    Instelling("accu_vol", "Accu vol vanaf", 50, 100, 1, "%", "mdi:battery"),
    Instelling("accu_max_laden", "Maximaal laadvermogen accu", 200, 20000, 50, "W", "mdi:battery-charging-high"),
    Instelling("accu_wachttijd", "Wachttijd als de accu niet meeneemt", 0, 240, 5, "min", "mdi:battery-clock"),
    Instelling("zonhoogte", "Sturen vanaf zonhoogte", 0, 20, 0.5, "°", "mdi:weather-sunset"),
    Instelling("verouderd", "Gegevens verouderd na", 1, 60, 1, "min", "mdi:clock-alert-outline"),
)  # fmt: skip

SCHAKELAARS = (
    ("sturing", "Sturing", "mdi:solar-power", False),
    ("accu_meenemen", "Accu meenemen", "mdi:home-battery-outline", True),
    ("melding", "Melding bij problemen", "mdi:bell-alert-outline", True),
)
