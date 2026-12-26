from custom_components.pvpilot.kern.regeling import (
    EIGEN,
    UIT,
    VRIJ,
    Instellingen,
    Meting,
    Regelaar,
    accu_volgt,
    prijs_op,
)


def draai(r, van, tot, i=None, **w):
    """Elke 30 s een stap; geeft het laatste besluit."""
    basis = {"export": -0.05, "import_": 0.10, "p1": 0.0}
    for t in range(van, tot + 1, 30):
        b = r.stap(Meting(t=t, **{**basis, **w}), i or Instellingen())
    return b


def test_positieve_prijs_is_vrij():
    assert draai(Regelaar(), 0, 600, export=0.05).stand == VRIJ


def test_grens_zelf_begrenst_niet():
    assert draai(Regelaar(), 0, 60, export=0.0).stand == VRIJ


def test_negatieve_importprijs_is_direct_uit():
    b = draai(Regelaar(), 0, 0, import_=-0.01, p1=None)
    assert (b.stand, b.limiet, b.probleem) == (UIT, 0, None)


def test_te_veel_export_verlaagt_na_een_volle_middelperiode():
    r = Regelaar()
    assert draai(r, 0, 210, p1=-590).limiet == 100
    # 390 W te veel op het net = 10% van 3900 W
    assert draai(r, 240, 240, p1=-590).limiet == 90


def test_omlaag_pas_weer_na_10_minuten():
    r = Regelaar()
    draai(r, 0, 240, p1=-590)
    assert draai(r, 270, 810, p1=-590).limiet == 90
    assert draai(r, 840, 840, p1=-590).limiet == 80


def test_omhoog_na_5_minuten():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150)
    assert r.limiet == 50
    assert draai(r, 270, 510, p1=190).limiet == 50
    assert draai(r, 540, 540, p1=190).limiet > 50


def test_productie_is_het_vertrekpunt_bij_verlagen():
    # limiet 100%, panelen leveren 1950 W, 390 W te veel: naar 40%
    assert draai(Regelaar(), 0, 240, p1=-590, productie=1950).limiet == 40


def test_kleine_afwijking_doet_niets():
    assert draai(Regelaar(), 0, 600, p1=-230).limiet == 100


def test_ontladende_accu_telt_als_tekort():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150)
    assert draai(r, 270, 900, p1=0, accu=-190, soc=100).limiet > 50


def test_accu_kan_laden_haalt_de_begrenzing_eraf():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150, soc=100, accu=0)
    b = draai(r, 540, 540, p1=0, soc=50, accu=0)
    assert (b.stand, b.limiet) == (EIGEN, 100)


def test_accu_die_niet_meeneemt_wordt_even_genegeerd():
    r = Regelaar()
    draai(r, 0, 0, p1=-2150, soc=50, accu=0)
    draai(r, 30, 900, p1=-2150, soc=50, accu=0)
    laag = r.limiet
    assert laag < 100
    assert draai(r, 930, 1500, p1=-200, soc=50, accu=0).limiet == laag


def test_accu_op_vol_vermogen_geeft_niet_vrij():
    r = Regelaar()
    assert draai(r, 0, 240, p1=-590, soc=50, accu=3900).limiet == 90


def test_accu_uit_wordt_genegeerd():
    i = Instellingen(accu_meenemen=False)
    assert draai(Regelaar(), 0, 240, i, p1=-590, soc=50, accu=0).limiet == 90


def test_grenzen_van_de_limiet():
    i = Instellingen(limiet_min=20)
    assert draai(Regelaar(), 0, 240, i, p1=-9000).limiet == 20


def test_van_uit_naar_eigen_begint_op_nul():
    r = Regelaar()
    draai(r, 0, 600, import_=-0.01, p1=190)
    assert draai(r, 630, 630, p1=190).limiet == 10


def test_ontbrekende_gegevens_geven_vrij_met_probleem():
    for w in ({"p1": None}, {"export": None}):
        r = Regelaar()
        draai(r, 0, 240, p1=-590)
        b = draai(r, 270, 270, **w)
        assert (b.stand, b.limiet) == (VRIJ, 100) and b.probleem


def test_prijs_op():
    lijst = {"start": 0, "interval_s": 900, "import": [1, 2], "export": [3, 4]}
    assert prijs_op(lijst, 900) == (2.0, 4.0)
    assert prijs_op(lijst, 1800) is None
    assert prijs_op(lijst, -1) is None
    assert prijs_op(None, 0) is None


def test_bewaarmodus_haalt_de_begrenzing_niet_eraf():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150, soc=100, accu=0)
    b = draai(r, 540, 540, p1=-200, soc=50, accu=0, volgt_overschot=False)
    assert b.limiet == 50


def test_vast_laadvermogen_verlaagt_met_het_overschot():
    # Panelen 3900 W, accu laadt vast 3000 W, 900 W op het net: 700 W minder.
    b = draai(
        Regelaar(),
        0,
        240,
        p1=-900,
        soc=50,
        accu=3000,
        productie=3900,
        volgt_overschot=False,
        volgt_vraag=False,
    )
    assert b.limiet == 83


def test_voorbeeld_van_4000_w():
    i = Instellingen(panelen_vermogen=4000)
    b = draai(
        Regelaar(),
        0,
        240,
        i,
        p1=-1000,
        soc=50,
        accu=3000,
        productie=4000,
        volgt_overschot=False,
        volgt_vraag=False,
    )
    assert b.limiet == 80  # 3200 W: 3000 voor de accu, 200 naar het net


def test_vast_ontladen_telt_niet_als_tekort():
    b = draai(Regelaar(), 0, 240, p1=-2150, accu=-2000, volgt_vraag=False)
    assert b.limiet == 50


def test_accumodi():
    assert accu_volgt("Nul op de meter") == (True, True)
    assert accu_volgt("Alleen laden") == (True, False)
    assert accu_volgt("Alleen ontladen") == (False, True)
    for modus in ("Standby", "Snel laden", "Snel ontladen", "Handmatig", None):
        assert accu_volgt(modus) == (False, False)


def test_snel_laden_haalt_direct_de_begrenzing_eraf():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150)
    w = {"p1": 3000, "soc": 50, "accu": 4000, "volgt_overschot": False}
    assert draai(r, 270, 270, snel_laden=True, **w).limiet == 100


def test_snel_laden_bij_volle_accu_geeft_niet_vrij():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150)
    b = draai(r, 270, 270, p1=-200, soc=100, accu=0, snel_laden=True)
    assert b.limiet == 50


VOLGT = ("Nul op de meter", "Alleen laden", "Alleen ontladen")


def test_volle_accu_wordt_in_geen_enkele_modus_vrijgegeven():
    for modus in (*VOLGT, "Standby", "Snel laden", "Snel ontladen", "Handmatig"):
        overschot, vraag = accu_volgt(modus)
        w = {
            "soc": 100,
            "accu": 0,
            "volgt_overschot": overschot,
            "volgt_vraag": vraag,
            "snel_laden": modus == "Snel laden",
        }
        r = Regelaar()
        draai(r, 0, 240, p1=-2150, **w)
        assert draai(r, 270, 600, p1=-200, **w).limiet == 50, modus


def test_lage_zon_is_vrij_ook_bij_negatieve_prijzen():
    b = draai(Regelaar(), 0, 0, import_=-0.01, zonhoogte=4.9)
    assert (b.stand, b.limiet, b.probleem) == (VRIJ, 100, None)


def test_lage_zon_geeft_geen_probleem_als_er_gegevens_ontbreken():
    assert draai(Regelaar(), 0, 0, export=None, p1=None, zonhoogte=-30).probleem is None


def test_zon_hoog_genoeg_stuurt_gewoon():
    assert draai(Regelaar(), 0, 0, import_=-0.01, zonhoogte=5).stand == UIT


def test_avond_haalt_de_begrenzing_eraf():
    r = Regelaar()
    draai(r, 0, 240, p1=-2150, zonhoogte=12)
    assert r.limiet == 50
    b = draai(r, 270, 270, p1=-2150, zonhoogte=4.5)
    assert (b.stand, b.limiet) == (VRIJ, 100)
