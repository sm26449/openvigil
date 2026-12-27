"""LPR pe decupajul vehiculului, pe mai multe cadre (plates._process)."""
import os
import sys
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import detect  # noqa: E402
import faces  # noqa: E402
import hooks  # noqa: E402
import notify  # noqa: E402
import plates  # noqa: E402
import snaps  # noqa: E402
import stationar  # noqa: E402

CAM = {"user": "u", "pass": "p", "ip": "x"}
CADRU = np.zeros((1000, 2000, 3), np.uint8)
MASINA = [400.0, 300.0, 800.0, 600.0]


def _rez(text, conf, box=(10, 20, 60, 40)):
    return N(ocr=N(text=text, confidence=[conf]),
             detection=N(bounding_box=N(x1=box[0], y1=box[1], x2=box[2], y2=box[3])))


@pytest.fixture
def lpr(monkeypatch, tmp_path):
    """citiri = ce raspunde ALPR la fiecare apel; intoarce starea probei."""
    s = N(citiri=[], marimi=[], cadre=0, emise=[], masini=[MASINA], parcata=None)

    class Alpr:
        def predict(self, img):
            s.marimi.append(img.shape[:2])
            return s.citiri.pop(0) if s.citiri else []

    def hd(cam):
        s.cadre += 1
        return CADRU.copy()
    monkeypatch.setattr(plates, "_get_alpr", lambda: Alpr())
    monkeypatch.setattr(plates, "_vehicule", lambda img: s.masini)
    monkeypatch.setattr(plates, "CADRE_PAUZA", 0)
    monkeypatch.setattr(plates, "enabled", lambda: True)
    monkeypatch.setattr(plates.settings, "get", lambda k: {"lpr_min_conf": 0.8, "lpr_sure_conf": 0.9}.get(k))
    monkeypatch.setattr(plates, "known", lambda: {"B101AAA": "a mea"})
    monkeypatch.setattr(plates, "_save_crop", lambda *a: None)
    monkeypatch.setattr(plates, "_append_log", lambda e: None)
    monkeypatch.setattr(stationar, "suprapune", lambda *a, **k: s.parcata)
    monkeypatch.setattr(faces, "hd_frame", hd)
    monkeypatch.setattr(snaps, "save_frame", lambda *a, **k: None)
    monkeypatch.setattr(notify, "plate", lambda *a, **k: None)
    monkeypatch.setattr(hooks, "emit", lambda tip, cam, **k: s.emise.append(k["numar"]))
    plates._read_last.clear()
    plates._pending.clear()
    return s


def test_citeste_pe_decupajul_masinii_si_se_opreste_la_prima_citire_sigura(lpr):
    lpr.citiri = [[], [_rez("B 123 XYZ", 0.95)]]
    assert plates.process(3, None, CAM) == ["B123XYZ"]
    assert lpr.cadre == 2 and all(h < 400 and w < 500 for h, w in lpr.marimi)


def test_citirea_nesigura_cere_acelasi_numar_pe_alt_cadru(lpr):
    lpr.citiri = [[_rez("B123XYZ", 0.85)], [_rez("B128XYZ", 0.85)], [], []]
    assert plates.process(3, None, CAM) == [] and lpr.cadre == plates.CADRE
    plates._pending.clear()
    lpr.citiri = [[_rez("B123XYZ", 0.85)], [_rez("B123XYZ", 0.84)]]
    assert plates.process(3, None, CAM) == ["B123XYZ"]


def test_aceeasi_masina_cu_un_caracter_gresit_nu_se_scrie_iar(lpr):
    lpr.citiri = [[_rez("B100AAA", 0.95)]]
    assert plates.process(3, None, CAM) == ["B100AAA"]
    lpr.citiri = [[_rez("B100AAB", 0.95)]]
    assert plates.process(3, None, CAM) == []
    lpr.citiri = [[_rez("B101AAA", 0.95)]]                 # numar vecin, dar cunoscut
    assert plates.process(3, None, CAM) == ["B101AAA"]


def test_masina_parcata_nu_se_citeste_iar_fara_vehicule_ramane_cadrul_intreg(lpr):
    lpr.parcata = "car"
    assert plates.process(3, None, CAM) == [] and lpr.marimi == []
    lpr.masini, lpr.citiri = [], [[_rez("B123XYZ", 0.95)]]
    assert plates.process(3, None, CAM) == ["B123XYZ"] and lpr.marimi == [(1000, 2000)]


def test_o_singura_trecere_in_lucru_pe_camera(lpr):
    plates._in_lucru.add(3)
    try:
        assert plates.process(3, None, CAM) == [] and lpr.cadre == 0
    finally:
        plates._in_lucru.discard(3)


def test_modelul_care_crapa_cade_pe_cadrul_intreg(monkeypatch):
    monkeypatch.setattr(detect, "_get_model", lambda: 1 / 0)
    assert plates._vehicule(CADRU) == []
