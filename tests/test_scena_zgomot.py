"""Zgomotul „Invata scena”: un exemplu pe loc si nume la PAUZA secunde, restul doar numarat."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import scena_zgomot as z  # noqa: E402

NOW = 1_800_000_000.0
LOC = (0.10, 0.10, 0.05, 0.05)
ALT_LOC = (0.80, 0.80, 0.05, 0.05)


@pytest.fixture(autouse=True)
def curat(monkeypatch, tmp_path):
    monkeypatch.setattr(z, "SCENA_DIR", str(tmp_path))


def test_primul_se_scrie_restul_se_numara():
    assert z.de_scris(7, "ploaie", LOC, NOW)
    assert not z.de_scris(7, "ploaie", LOC, NOW + 60)
    assert not z.de_scris(7, "ploaie", LOC, NOW + 120)
    assert z.numar(7, now=NOW + 200) == {"ploaie": 2}


def test_alt_loc_alt_nume_alta_camera_sau_dupa_pauza_se_scriu():
    assert z.de_scris(7, "ploaie", LOC, NOW)
    assert z.de_scris(7, "ploaie", ALT_LOC, NOW + 1)
    assert z.de_scris(7, "nimic", LOC, NOW + 2)
    assert z.de_scris(8, "ploaie", LOC, NOW + 3)
    assert z.de_scris(7, "ploaie", LOC, NOW + z.PAUZA + 1)


def test_cifrele_vechi_ies_si_regiunile_cad_in_celula():
    z.de_scris(7, "nimic", LOC, NOW)
    z.de_scris(7, "nimic", LOC, NOW + 1)
    (x, y, w, h), = z.regiuni(7, 3, now=NOW + 2)
    assert x <= 0.125 <= x + w and y <= 0.125 <= y + h
    assert z.regiuni(7, 3, now=NOW + 5 * 86400) == []
    z.de_scris(7, "nimic", ALT_LOC, NOW + 9 * 86400)
    assert z.numar(7, now=NOW + 9 * 86400) == {}


def test_fisier_stricat_porneste_de_la_zero(tmp_path):
    (tmp_path / "7").mkdir()
    (tmp_path / "7" / "zgomot.json").write_text("[stricat")
    assert z.numar(7) == {} and z.de_scris(7, "ploaie", LOC, NOW)


def test_grila_e_cea_a_recomandarii():
    import recomandari
    assert z.GRILA == recomandari.FIERBINTE_GRILA


def test_disc_plin_scrie_in_jurnal(monkeypatch):
    z.de_scris(7, "ploaie", LOC, NOW)

    def plin(*a, **k):
        raise OSError("plin")
    monkeypatch.setattr(z.store, "atomic_write_json", plin)
    assert z.de_scris(7, "ploaie", LOC, NOW + 1)
