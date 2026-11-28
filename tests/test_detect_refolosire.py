"""Detectia refoloseste rezultatul urmaririi (acelasi model, clase, prag) in loc sa infereze
a doua oara pe acelasi cadru — dar numai cand e echivalent si proaspat (optimizare 2026-11-28)."""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))


def _pregateste(monkeypatch, conf_track=None):
    import ai_track
    import detect
    monkeypatch.setattr(detect, "IS_HOST", True)
    monkeypatch.setattr(detect, "_model", object())
    monkeypatch.setattr(detect, "CLASSES", {0: "person", 2: "car"})
    monkeypatch.setattr(ai_track, "_model", object())
    monkeypatch.setattr(ai_track, "_clase", {0: "person", 2: "car"})
    monkeypatch.setattr(ai_track, "_model_gen", 7)
    monkeypatch.setattr(ai_track, "CONF", detect.CONF if conf_track is None else conf_track)
    cadru = np.zeros((360, 640, 3), np.uint8)
    monkeypatch.setattr(ai_track, "_rezultate", {3: (time.monotonic(), cadru, "REZ", 7)})
    monkeypatch.setattr(detect, "_fetch_frame", lambda cam, sufix="": "CADRU-GO2RTC")
    return ai_track, detect, cadru


def test_refoloseste_rezultatul_proaspat_al_aceluiasi_model(monkeypatch):
    ai_track, detect, cadru = _pregateste(monkeypatch)
    img, rez = detect._cadru_si_rezultat(3)
    assert rez == "REZ" and img.shape == cadru.shape and img is not cadru   # copie, nu acelasi buffer


def test_alt_prag_alte_clase_sau_alt_model_inseamna_inferenta_proprie(monkeypatch):
    ai_track, detect, _ = _pregateste(monkeypatch, conf_track=0.3)
    assert detect._cadru_si_rezultat(3) == ("CADRU-GO2RTC", None)          # alt prag
    ai_track, detect, _ = _pregateste(monkeypatch)
    monkeypatch.setattr(ai_track, "_clase", {0: "person"})
    assert detect._cadru_si_rezultat(3) == ("CADRU-GO2RTC", None)          # alte clase
    ai_track, detect, _ = _pregateste(monkeypatch)
    monkeypatch.setattr(ai_track, "_model_gen", 8)                         # model reincarcat
    assert detect._cadru_si_rezultat(3) == ("CADRU-GO2RTC", None)


def test_rezultat_vechi_sau_camera_neurmarita_inseamna_inferenta_proprie(monkeypatch):
    ai_track, detect, cadru = _pregateste(monkeypatch)
    ai_track._rezultate[3] = (time.monotonic() - detect.REZ_MAX_S - 1, cadru, "REZ", 7)
    assert detect._cadru_si_rezultat(3) == ("CADRU-GO2RTC", None)
    assert detect._cadru_si_rezultat(99) == ("CADRU-GO2RTC", None)


def test_in_web_nu_se_refoloseste_nimic(monkeypatch):
    ai_track, detect, _ = _pregateste(monkeypatch)
    monkeypatch.setattr(detect, "IS_HOST", False)
    assert detect._cadru_si_rezultat(3) == ("CADRU-GO2RTC", None)
