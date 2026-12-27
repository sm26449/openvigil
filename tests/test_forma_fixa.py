"""Orice inferenta pe un DECUPAJ cere forma fixa (rect=False): altfel fiecare marime noua costa ~1 s pe placa."""
import os
import re
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import detect  # noqa: E402

APP = os.path.join(os.path.dirname(__file__), "..", "app")
# (fisier, ce se da modelului): locurile care lucreaza pe decupaje de marimi oarecare
DECUPAJE = [("detect.py", "crop"), ("scena_clasa.py", "crop_bgr"), ("scena_lume.py", "crop_bgr"),
            ("verify.py", "crop_bgr"), ("cadere_pose.py", "crop")]


@pytest.mark.parametrize("fisier,arg", DECUPAJE)
def test_decupajele_au_forma_fixa(fisier, arg):
    with open(os.path.join(APP, fisier), encoding="utf-8") as f:
        sursa = f.read()
    apeluri = re.findall(r"\.predict\(" + arg + r",.*?\)\[0\]", sursa, re.S)
    assert apeluri and all("rect=False" in a for a in apeluri), apeluri


def test_loturile_se_despart_pe_forme_si_rezultatele_raman_in_ordine():
    loturi = []

    class Model:
        def predict(self, cadre, **k):
            loturi.append({f.shape[:2] for f in cadre})
            return [int(f[0, 0, 0]) for f in cadre]
    cadre = [np.full((h, 640, 3), i, np.uint8) for i, h in enumerate((480, 360, 360, 480, 360))]
    assert detect.predict_pe_forme(Model(), cadre, imgsz=640) == [0, 1, 2, 3, 4]
    assert loturi == [{(480, 640)}, {(360, 640)}]
    assert detect.predict_pe_forme(Model(), []) == []
