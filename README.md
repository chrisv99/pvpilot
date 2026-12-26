# PVpilot

<img src="custom_components/pvpilot/brand/logo.png" alt="Logo van PVpilot" height="96">

Home Assistant-integratie die Enphase-zonnepanelen begrenst bij een negatieve
stroomprijs.

[Installeren](#installeren) · [Werking](#werking) · [Veiligheid](#veiligheid) · [Licentie](#licentie)

| Situatie | Panelen |
|---|---|
| Zon lager dan 5° (avond, nacht, vroege ochtend) | Vol, er wordt niet gestuurd |
| Exportprijs op of boven de grens | Vol |
| Exportprijs onder de grens | Eigen gebruik plus een kleine teruglevering |
| Importprijs onder de grens | Uit (0%) |

## Installeren

### Wat je nodig hebt

- Home Assistant 2026.10 of nieuwer
- de Marketplace (voorheen HACS)
- Enphase-panelen met de integratie [Enphase Envoy (Installer)](https://github.com/vincentwolsink/home_assistant_enphase_envoy_installer), met `PV Limit`
- de kaart [echarts-card](https://github.com/tvcsantos/echarts-card) 4 of nieuwer, voor het dashboard
- een P1-meter en sensoren met de import- en exportprijs in €/kWh

### Stappen

1. Voeg in de Marketplace `https://github.com/chrisv99/pvpilot` toe als eigen repository (type *Integratie*), download **PVpilot** en herstart Home Assistant.
2. Voeg bij *Apparaten en diensten* de integratie **PVpilot** toe en kies de bronnen.
3. Plak [`dashboard.yaml`](custom_components/pvpilot/dashboard.yaml) in een nieuw dashboard.
4. Zet **Sturing** aan. Zolang die uit staat, toont PVpilot alleen wat het zou doen.

### Bronnen

| Bron | Voorbeeld | Verplicht |
|---|---|---|
| Exportprijs, importprijs | `sensor.accustrategie_exportprijs_nu`, `…_importprijs_nu` | ja |
| P1-vermogen (positief = afname) | `sensor.p1_meter_…_actueel_vermogen` | ja |
| PV-limiet en schakelaar | `number.…_envoy_pv_limit`, `switch.…_envoy_pv_limit_enabled` | ja |
| Prijzen vooruit | `sensor.accustrategie_prijzen` | nee, zonder dit schakelt hij pas op de wissel |
| Productie van de panelen | `sensor.envoy_…_current_power_production` | nee, wel nodig voor **Verbruik** in het dashboard |
| Laadpercentage en vermogen accu (positief = laden) | `sensor.accupilot_laadpercentage`, `sensor.accupilot_vermogen` | nee |
| Maximaal laadpercentage van de accu | `number.accupilot_maximaal_laadpercentage` | nee, anders geldt **Accu vol vanaf** |
| Modus van de accu | `select.accupilot_modus` | nee, wel aanbevolen |
| Lopende opdracht van de accu | `sensor.accupilot_opdracht` | nee, wel aanbevolen |
| Meldingsdienst | `notify.mobile_app_…` | nee |

Alle grenzen, tijden en vermogens zijn als getal in te stellen.

## Werking

- PVpilot stuurt alleen als de zon hoger staat dan **Sturen vanaf zonhoogte** (standaard 5°, uit `sun.sun`). Zakt de zon eronder, dan gaat de begrenzing eraf, ook bij negatieve prijzen.
- Gaat de begrenzing eraf, dan gaat eerst de limietschakelaar uit en daarna de limiet terug naar 100%.
- Omlaag bijstellen gebeurt hooguit elke 10 minuten, omhoog elke 5 minuten, op het gemiddelde van de laatste 5 minuten.
- In Nul op de meter en Alleen laden neemt de accu extra zon op: is hij niet vol, dan gaat de begrenzing eraf. Neemt hij niet mee, dan regelt PVpilot terug en wacht het 30 minuten met opnieuw proberen.
- In Nul op de meter en Alleen ontladen telt wat de accu levert als tekort, zodat de zon dat overneemt.
- Bij Snel laden gaat de begrenzing direct eraf zolang de accu niet vol is.
- Bij een vast vermogen (Snel ontladen, Handmatig) regelt PVpilot op de P1: wat de accu neemt of levert, zit daar al in.
- Een lopende opdracht gaat voor de gekozen modus.

## Veiligheid

- Ontbreken de prijzen of de P1-meting, dan gaat de begrenzing eraf en volgt na twee minuten een melding. Een melding volgt ook als de Envoy een opdracht niet overneemt.
- Sturing uitzetten of de integratie uitschakelen zet de begrenzing uit.

**Let op:** valt Home Assistant zelf uit, dan blijft de laatste limiet in de Envoy staan tot Home Assistant weer draait.

## Licentie

Deze integratie is gratis voor persoonlijk, niet-commercieel gebruik. Zie [LICENSE](LICENSE).

Hoort niet bij Enphase.
