"""Confirmarea intrusului (detect._run_confirm) respecta zona de detectie a camerei: conteaza
unde calca obiectul (mijlocul laturii de jos), nu doar ce e. 14–21 nov 2026: o masina pe drumul
de dincolo de gard, sus in cadru, devenea „intrus masina” (13 incidente, toate false), fiindca
zona setata in camera acoperea tot cadrul."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import detect  # noqa: E402

W, H = 1000, 500
# curtea: jumatatea de jos a cadrului; drumul e sus, peste gard
CURTE = [[0.0, 0.45], [1.0, 0.45], [1.0, 1.0], [0.0, 1.0]]


class _Box:
    def __init__(self, cls_id, conf, xyxy):
        self.cls = np.array(cls_id)
        self.conf = np.array(conf)
        self.xyxy = np.array([xyxy], dtype=float)


class _Res:
    orig_shape = (H, W)

    def __init__(self, boxes):
        self.boxes = boxes

    def plot(self):
        return np.zeros((10, 10, 3), np.uint8)


class _Model:
    def __init__(self, boxes):
        self.boxes = boxes

    def predict(self, *a, **k):
        return [_Res(self.boxes)]


@pytest.fixture
def confirma(monkeypatch):
    monkeypatch.setattr(detect, "CLASSES", {0: "person", 2: "car"})
    monkeypatch.setattr(detect.stationar, "suprapune", lambda *a, **k: False)

    def run(boxes, zona=None):
        monkeypatch.setattr(detect, "_get_model", lambda: _Model(boxes))
        monkeypatch.setattr(detect, "cam_cfg", lambda cid: {"zone": zona} if zona else {})
        found, _, _ = detect._run_confirm(np.zeros((H, W, 3), np.uint8), 640, cam_id=8)
        return found
    return run


MASINA_PE_DRUM = _Box(2, 0.8, (600, 40, 760, 140))      # rotile la y=0,28: peste gard
MASINA_IN_CURTE = _Box(2, 0.8, (300, 300, 520, 420))    # rotile la y=0,84
OM_LA_GARD = _Box(0, 0.8, (100, 120, 140, 260))         # capul sus, picioarele la y=0,52


def test_chenarul_intrusului_iese_din_confirmare(monkeypatch):
    monkeypatch.setattr(detect, "CLASSES", {0: "person", 2: "car"})
    monkeypatch.setattr(detect.stationar, "suprapune", lambda *a, **k: False)
    monkeypatch.setattr(detect, "_get_model", lambda: _Model([MASINA_IN_CURTE]))
    monkeypatch.setattr(detect, "cam_cfg", lambda cid: {})
    found, _, chenare = detect._run_confirm(np.zeros((H, W, 3), np.uint8), 640, cam_id=8)
    x, y, w, h = chenare["car"]
    assert found == {"car": 0.8} and abs(y + h - 420 / H) < 1e-3 and abs(x - 300 / W) < 1e-3


def test_fara_zona_tot_cadrul_conteaza(confirma):
    assert confirma([MASINA_PE_DRUM]) == {"car": 0.8}


def test_masina_de_pe_drum_nu_e_intrus(confirma):
    assert confirma([MASINA_PE_DRUM], CURTE) == {}


def test_masina_din_curte_e_intrus(confirma):
    assert confirma([MASINA_IN_CURTE, MASINA_PE_DRUM], CURTE) == {"car": 0.8}


def test_conteaza_unde_calca_nu_centrul(confirma):
    # centrul chenarului (y=0,38) e peste gard, picioarele (y=0,52) in curte -> intrus
    assert confirma([OM_LA_GARD], CURTE) == {"person": 0.8}


def test_confirmarea_da_toti_oamenii_din_zona(confirma, monkeypatch):
    """Face ID trebuie sa vada fiecare om din zona (audit Codex 01): confirmarea ii da pe toti,
    iar omul de dincolo de zona nu intra in lista."""
    monkeypatch.setattr(detect, "_get_model", lambda: _Model([MASINA_IN_CURTE, OM_LA_GARD]))
    monkeypatch.setattr(detect, "cam_cfg", lambda cid: {})
    found, _, chenare = detect._run_confirm(np.zeros((H, W, 3), np.uint8), 640, cam_id=8)
    assert len(chenare[detect.OAMENI]) == 1 and "person" in found


def test_o_fata_cunoscuta_nu_disculpa_alt_om():
    import faces
    tata = ("tata", 0.15, 0.25)                         # fata lui, in stanga sus
    om_tata, strain = [0.1, 0.2, 0.1, 0.4], [0.6, 0.3, 0.1, 0.4]
    assert faces.nume_pentru_oameni([tata], [om_tata]) == "tata"
    assert faces.nume_pentru_oameni([tata], [strain]) is None          # tata in afara zonei
    assert faces.nume_pentru_oameni([tata], [om_tata, strain]) is None  # strainul ramane intrus
    assert faces.nume_pentru_oameni([], [om_tata]) is None
    assert faces.nume_pentru_oameni([tata], None) == "tata"            # apel vechi, fara chenare


def test_o_fata_acopera_un_singur_om_si_cu_chenare_suprapuse():
    """Audit Codex N01: fata din intersectia a doua chenare nu-i scoate din alarma pe amandoi."""
    import faces
    a, b = [0.1, 0.1, 0.3, 0.7], [0.2, 0.1, 0.3, 0.7]          # se suprapun pe x 0,2–0,4
    assert faces.nume_pentru_oameni([("tata", 0.3, 0.2)], [a, b]) is None
    # doua fete cunoscute, amandoua in intersectie: fiecare om primeste cate una
    assert faces.nume_pentru_oameni([("tata", 0.3, 0.2), ("maria", 0.35, 0.3)], [a, b]) in ("tata", "maria")
    # prima fata incape la ambii, a doua doar la primul: potrivirea o muta pe prima la al doilea
    assert faces.nume_pentru_oameni([("tata", 0.25, 0.2), ("maria", 0.12, 0.3)], [a, b]) is not None
