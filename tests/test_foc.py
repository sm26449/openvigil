"""Foc si fum in imagine (app/foc.py): confirmarea in timp, a doua parere, proba, verdictele."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import foc  # noqa: E402
import foc_verdicte  # noqa: E402
import rules  # noqa: E402
import settings  # noqa: E402

BOX = [0.4, 0.4, 0.05, 0.05]
ALT = [0.8, 0.1, 0.05, 0.05]


def hraneste(c, momente, box=BOX, fel="foc", scor=0.8):
    return [t for t in momente if c.pas([(fel, scor, box)], t)]


def test_un_singur_cadru_nu_ajunge():
    c = foc.Confirmare()
    assert hraneste(c, [100]) == [] and hraneste(c, [105]) == []
    assert hraneste(c, [110]) == [110]


def test_rar_sau_in_locuri_diferite_nu_se_confirma():
    assert hraneste(foc.Confirmare(), [100, 130, 160, 190]) == []
    c = foc.Confirmare()
    for t, x in ((100, .1), (105, .4), (110, .7), (115, .1)):
        assert c.pas([("foc", .9, [x, .5, .04, .04])], t) is None


def test_acelasi_loc_se_anunta_o_singura_data():
    """Un bec luat drept foc ar fi anuntat altfel la fiecare zece minute, toata noaptea."""
    c = foc.Confirmare()
    assert hraneste(c, range(1000, 1000 + 8 * 3600, 5)) == [1010]
    t = 1000 + 24 * 3600                                    # si noaptea urmatoare, tot tacut
    assert hraneste(c, range(t, t + 100, 5)) == []
    t += 2 * foc.TACUT_S
    assert hraneste(c, range(t, t + 100, 5)) == [t + 10]


def test_foc_adevarat_intr_un_loc_obisnuit():
    """Solarul luat mereu drept fum chiar ia foc: increderea sare peste cea obisnuita acolo."""
    c = foc.Confirmare()
    assert hraneste(c, range(1000, 3000, 5), scor=.55, fel="fum") == [1010]
    assert hraneste(c, range(3000, 3100, 5), scor=.65, fel="fum") == []
    assert hraneste(c, range(3100, 3200, 5), scor=.8) == [3110]


def test_un_fum_cat_cadrul_nu_ascunde_un_foc_mic():
    c = foc.Confirmare()
    hraneste(c, range(1000, 1100, 5), box=[0, 0, 1, 1], fel="fum")
    assert hraneste(c, range(1100, 1200, 5)) == [1110]


def test_ceata_pe_infrarosu():
    g = [("fum", .9, [0, 0, 1, 1])]
    assert foc.filtreaza(g, [], .5, ir=True) == [] and foc.filtreaza(g, [], .5, ir=False) == g
    assert foc.filtreaza([("foc", .9, [0, 0, 1, 1]), ("fum", .9, BOX)], [], .5, ir=True)[0][0] == "foc"


def test_alt_loc_se_anunta_separat():
    c = foc.Confirmare()
    hraneste(c, range(1000, 1100, 5))
    assert hraneste(c, range(1100, 1200, 5), box=ALT) == [1110]


def test_filtrul_ridica_pragul_doar_in_locul_respins():
    g = [("foc", .6, BOX), ("foc", .6, ALT), ("fum", .3, ALT)]
    assert foc.filtreaza(g, [], .5) == g[:2]
    assert foc.filtreaza(g, [BOX], .5) == [g[1]]
    assert foc.filtreaza([("foc", .9, BOX)], [BOX], .5)            # clar tot trece


@pytest.mark.parametrize("txt,asteptat", [("Da.", True), ("da, se văd flăcări", True), ("Nu", False), ("„Nu.”", False),
                                          ("", None), ("Imaginea arată o curte", None), ("danez", None)])
def test_raspunsul_modelului(txt, asteptat):
    assert foc.raspuns_da(txt) is asteptat


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    cfg = {"foc_activ": True, "foc_proba": True, "foc_vlm": True, "foc_prag": .5, "person_describe": True, "track_cams": [3]}
    monkeypatch.setattr(settings, "get", cfg.get)
    monkeypatch.setattr(foc, "DIR", str(tmp_path / "foc"))
    monkeypatch.setattr(foc_verdicte, "FILE", str(tmp_path / "v.json"))
    monkeypatch.setattr(foc_verdicte, "_cache", {"m": None, "v": {}})
    return cfg


IMG = np.zeros((360, 640, 3), np.uint8)


def _loc():
    return {"box": BOX, "ori": [1], "fel": {"fum": .9, "foc": .6}}


@pytest.mark.parametrize("parere", ["indisponibila", "infirmata"])
def test_a_doua_parere_insoteste_dar_nu_opreste(mediu, monkeypatch, parere):
    monkeypatch.setattr(foc, "a_doua_parere", lambda *a: parere)
    ev = []
    foc.anunta(3, IMG, _loc(), lambda *a: ev.append(a))
    tip, cam, d = ev[0]
    assert (tip, cam, d["eticheta"], d["proba"], d["confirmare"]) == ("foc", 3, "foc", True, parere)
    assert os.path.isfile(foc.cale_poza(d["foc_id"]))


def test_descrierile_oprite_nu_descarca_modelul_mare(mediu, monkeypatch):
    import describe
    monkeypatch.setattr(describe, "describe_crop", lambda *a: pytest.fail("nu trebuia chemat"))
    mediu["person_describe"] = False
    assert foc.a_doua_parere(3, IMG, BOX) == "dezactivata"


def test_verdictele(mediu):
    foc_verdicte.pune("a" * 12, 3, BOX, False)
    foc_verdicte.pune("b" * 12, 3, ALT, True)
    assert foc_verdicte.respinse() == {3: [BOX]}
    foc_verdicte.pune("a" * 12, 3, BOX, None)
    assert foc_verdicte.respinse() == {}


def test_proba_doar_consemneaza(monkeypatch):
    assert rules.severity("foc", {"eticheta": "foc", "proba": True}, True, True, "plecat") == "info"
    assert rules.severity("foc", {"eticheta": "foc"}, False, False, "acasa") == "critic"
    assert rules.severity("foc", {"eticheta": "fum"}, False, False, "acasa") == "atentie"
    assert rules.severity("foc", {"eticheta": "foc", "confirmare": "infirmata"}, True, True, "plecat") == "atentie"
    ev = {"tip": "foc", "t": "2026-01-10 12:30:00", "eticheta": "foc", "cam": 1}
    assert rules.event_severity({**ev, "proba": True}) == "info" and rules.event_severity(ev) == "critic"
    citite = []
    monkeypatch.setattr(rules, "_journal", lambda *a: True)
    monkeypatch.setattr(rules, "load", lambda: citite.append(1) or [])
    rules.on_event("foc", 1, {"eticheta": "foc", "proba": True})
    assert citite == []
    rules.on_event("foc", 1, {"eticheta": "foc", "proba": False})
    assert citite == [1]
