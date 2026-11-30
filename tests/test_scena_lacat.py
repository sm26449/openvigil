"""Clasificarea scenei tine lacatul placii doar pe YOLO-ul impartit cu urmarirea (revizia 7, X-04)."""
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
np = pytest.importorskip("numpy")
scena_clasa = pytest.importorskip("scena_clasa")


def test_lacatul_doar_pe_yolo(monkeypatch):
    lacat = threading.Lock()
    vazut = {}
    monkeypatch.setattr(scena_clasa, "_yolo", lambda *a, **k: vazut.setdefault("yolo", lacat.locked()) and None)
    monkeypatch.setattr(scena_clasa, "_lume", lambda *a, **k: vazut.setdefault("lume", lacat.locked()) and None)
    monkeypatch.setattr(scena_clasa, "_vocab", lambda *a, **k: (vazut.setdefault("vocab", lacat.locked()), None))
    monkeypatch.setattr(scena_clasa, "_decide", lambda rez: rez)
    scena_clasa.clasifica(np.zeros((8, 8, 3), dtype=np.uint8), model=object(), lock=lacat)
    assert vazut == {"yolo": True, "lume": False, "vocab": False} and not lacat.locked()
