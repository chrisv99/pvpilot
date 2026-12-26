from datetime import timedelta
from pathlib import Path
import re

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

CONF = {
    "exportprijs": "sensor.export",
    "importprijs": "sensor.import",
    "p1_vermogen": "sensor.p1",
    "limiet": "number.limiet",
    "limiet_schakelaar": "switch.limiet",
}


@pytest.fixture(autouse=True)
def _aan(enable_custom_integrations):
    return


class Huis:
    """Speelt de Envoy na en onthoudt de opdrachten."""

    def __init__(self, hass: HomeAssistant, freezer) -> None:
        self.hass, self.freezer = hass, freezer
        self.opdrachten: list[tuple[str, object]] = []
        self.zet("number.limiet", 100)
        self.zet("switch.limiet", "off")
        self.prijs(0.10, 0.20)
        self.zet("sensor.p1", 0)

    def zet(self, entiteit, waarde):
        self.hass.states.async_set(entiteit, str(waarde))

    def prijs(self, export, imp):
        self.zet("sensor.export", export)
        self.zet("sensor.import", imp)

    async def start(self) -> MockConfigEntry:
        entry = MockConfigEntry(domain="pvpilot", data=CONF)
        entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(entry.entry_id)
        await self.hass.async_block_till_done()
        # De platforms registreren hun eigen acties; daarna pas de namaak zetten.
        self._namaak_envoy()
        return entry

    def _namaak_envoy(self):
        async def aan_uit(call):
            self.opdrachten.append((call.service, None))
            self.zet("switch.limiet", "on" if call.service == "turn_on" else "off")

        async def getal(call):
            self.opdrachten.append(("limiet", call.data["value"]))
            self.zet("number.limiet", call.data["value"])

        self.hass.services.async_register("switch", "turn_on", aan_uit)
        self.hass.services.async_register("switch", "turn_off", aan_uit)
        self.hass.services.async_register("number", "set_value", getal)

    async def tik(self, keer=1):
        for _ in range(keer):
            self.freezer.tick(timedelta(seconds=31))
            async_fire_time_changed(self.hass)
            await self.hass.async_block_till_done(wait_background_tasks=True)


async def sturing(entry, hass, aan=True):
    await entry.runtime_data.zet_schakelaar("sturing", aan)
    await hass.async_block_till_done()


async def test_entiteiten_en_sturing_uit_doet_niets(hass, freezer):
    huis = Huis(hass, freezer)
    await huis.start()
    huis.prijs(-0.2, -0.1)
    await huis.tik(2)
    assert huis.opdrachten == []
    assert hass.states.get("sensor.pvpilot_stand").state == "Uit"
    assert hass.states.get("switch.pvpilot_sturing").state == "off"
    assert hass.states.get("number.pvpilot_doel_teruglevering").state == "200"


async def test_uit_en_weer_vrij(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    huis.prijs(-0.2, -0.1)
    await sturing(entry, hass)
    await huis.tik(2)
    assert huis.opdrachten == [("limiet", 0), ("turn_on", None)]
    huis.prijs(0.1, 0.2)
    await huis.tik(3)
    # Eerst de schakelaar uit, dan de schuif terug; daarna niets meer.
    assert huis.opdrachten[2:] == [("turn_off", None), ("limiet", 100)]


async def test_avond_zet_alles_terug_en_de_nacht_stuurt_niet(hass, freezer):
    huis = Huis(hass, freezer)
    hass.states.async_set("sun.sun", "above_horizon", {"elevation": 12})
    entry = await huis.start()
    huis.prijs(-0.2, -0.1)
    await sturing(entry, hass)
    await huis.tik(2)
    hass.states.async_set("sun.sun", "above_horizon", {"elevation": 4})
    await huis.tik(10)
    assert huis.opdrachten == [
        ("limiet", 0),
        ("turn_on", None),
        ("turn_off", None),
        ("limiet", 100),
    ]
    reden = hass.states.get("sensor.pvpilot_reden").state
    assert reden == "Zon te laag: begrenzing uit"


async def test_sturing_uit_geeft_vrij(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    huis.prijs(-0.2, -0.1)
    await sturing(entry, hass)
    await huis.tik(2)
    await sturing(entry, hass, False)
    assert huis.opdrachten[-1] == ("turn_off", None)


async def test_probleem_geeft_een_melding(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    await sturing(entry, hass)
    huis.zet("sensor.export", "unavailable")
    await huis.tik(6)
    assert entry.runtime_data.data.probleem == "Prijzen ontbreken"
    assert entry.runtime_data._gemeld == "Prijzen ontbreken"


async def test_envoy_die_niet_overneemt(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()

    async def doof(call):
        return

    hass.services.async_register("number", "set_value", doof)
    huis.prijs(-0.2, -0.1)
    await sturing(entry, hass)
    await huis.tik(8)
    assert entry.runtime_data.data.probleem == "De Envoy neemt de limiet niet over"


async def test_prijs_van_straks_telt(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    hass.config_entries.async_update_entry(
        entry, data={**CONF, "prijslijst": "sensor.prijzen"}
    )
    await hass.async_block_till_done()
    huis._namaak_envoy()
    nu = dt_util.utcnow().timestamp()
    hass.states.async_set(
        "sensor.prijzen",
        "0",
        {
            "start": nu - 600,
            "interval_s": 900,
            "import": [0.2, -0.1],
            "export": [0.1, -0.2],
        },
    )
    await huis.tik()
    assert entry.runtime_data.data.besluit.stand == "uit"


async def test_instelling_blijft_na_herladen_en_verwijderen_geeft_vrij(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    entry.runtime_data.instellingen["doel_teruglevering"] = 300
    await sturing(entry, hass)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.instellingen["doel_teruglevering"] == 300
    huis._namaak_envoy()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert huis.opdrachten[-1] == ("turn_off", None)


async def test_formulier(hass):
    r = await hass.config_entries.flow.async_init("pvpilot", context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], CONF)
    assert r["data"] == CONF


async def test_dashboard_noemt_alleen_bestaande_entiteiten(hass, freezer):
    await Huis(hass, freezer).start()
    tekst = Path("custom_components/pvpilot/dashboard.yaml").read_text()
    genoemd = set(re.findall(r"(?:sensor|number|switch)\.pvpilot_\w+", tekst))
    assert genoemd and not [e for e in genoemd if hass.states.get(e) is None]


async def test_opdracht_gaat_voor_de_modus(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    co = entry.runtime_data
    co.conf |= {"accu_modus": "select.modus", "accu_opdracht": "sensor.opdracht"}
    huis.zet("select.modus", "Nul op de meter")
    huis.zet("sensor.opdracht", "Geen")
    assert co._accu_modus() == "Nul op de meter"
    huis.zet("sensor.opdracht", "Handmatig")
    assert co._accu_modus() == "Handmatig"
    huis.zet("sensor.opdracht", "Geen")
    huis.zet("select.modus", "Alleen ontladen")
    assert co._accu_modus() == "Alleen ontladen"


async def test_maximum_van_de_accu_gaat_voor_de_instelling(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    co = entry.runtime_data
    co.conf["accu_maximum"] = "number.maximum"
    huis.zet("number.maximum", 90)
    assert co._instellingen().accu_vol == 90
    huis.zet("number.maximum", "unavailable")
    assert co._instellingen().accu_vol == 100


async def test_bronnen_staan_op_eigen_sensoren(hass, freezer):
    huis = Huis(hass, freezer)
    await huis.start()
    hass.states.async_set("sensor.p1", "1.5", {"unit_of_measurement": "kW"})
    await huis.tik()
    assert float(hass.states.get("sensor.pvpilot_netvermogen").state) == 1500
    assert float(hass.states.get("sensor.pvpilot_exportprijs").state) == 0.10
    assert hass.states.get("sensor.pvpilot_productie_panelen").state == "unknown"


async def test_verbruik_is_opwek_plus_net_min_accu(hass, freezer):
    huis = Huis(hass, freezer)
    entry = await huis.start()
    co = entry.runtime_data

    def verbruik():
        return hass.states.get("sensor.pvpilot_verbruik").state

    await huis.tik()
    assert verbruik() == "unknown"  # zonder productie valt er niets te rekenen
    co.conf |= {"productie": "sensor.zon", "accu_vermogen": "sensor.accu"}
    huis.zet("sensor.zon", 300)
    huis.zet("sensor.p1", -5)
    huis.zet("sensor.accu", -450)  # ontladen
    await huis.tik()
    assert float(verbruik()) == 745
    huis.zet("sensor.accu", 200)  # laden
    huis.zet("sensor.p1", 500)
    await huis.tik()
    assert float(verbruik()) == 600
    assert float(hass.states.get("sensor.pvpilot_accuvermogen").state) == 200
    huis.zet("sensor.accu", "unavailable")
    await huis.tik()
    assert verbruik() == "unknown"
    assert hass.states.get("sensor.pvpilot_accuvermogen").state == "unknown"
