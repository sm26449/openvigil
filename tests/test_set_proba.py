"""Setul de proba al detectiei: partile pure din scripts/set_proba.py si accesul din editor (app/adnotare.py)."""
import json
import os
import sys

import pytest

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(R, "app"), os.path.join(R, "scripts")]
import adnotare  # noqa: E402
import set_proba as sp  # noqa: E402

A, B = (0.3, 0.5, 0.1, 0.2), (0.7, 0.5, 0.1, 0.2)


def test_propunerile_se_unesc_pe_obiect():
    u = sp.uneste([[("person", .5, A)], [("chicken", .8, A), ("car", .4, B)]])
    assert [p[0] for p in u] == ["chicken", "car"]


def test_decorul_nu_face_un_cadru_interesant():
    cadre = {f"c{i}": [("car", .9, A)] for i in range(10)}
    cadre["om"] = [("car", .9, A), ("person", .6, B)]
    assert sp.cu_ceva_nou(cadre) == {"om"}


def test_gasite_ratate_gresite():
    b, r, g = sp.potriveste([("om", A), ("animal", B)], [("om", (0.31, 0.5, 0.1, 0.2)), ("om", B)])
    assert b == [("om", A)] and r == [("animal", B)] and g == [("om", B)]      # gaina luata drept om: si ratata, si gresita
    assert sp.potriveste([("om", A)], [("om", A), ("om", A)])[2] == [("om", A)]


@pytest.fixture
def ds(tmp_path, monkeypatch):
    for n, v in (("FINETUNE", tmp_path), ("VERIFICATE", tmp_path / "verificate.json"), ("PROBA", tmp_path / "proba.json")):
        monkeypatch.setattr(adnotare, n, str(v))
    (tmp_path / "dataset.yaml").write_text("names:\n  0: person\n  1: car\n")
    (tmp_path / "images" / "proba").mkdir(parents=True)
    (tmp_path / "labels" / "proba").mkdir(parents=True)
    d = {}
    for i, fn in enumerate(("cam2-20260101-100000.jpg", "cam1-20260101-100000.jpg")):
        (tmp_path / "images" / "proba" / fn).write_bytes(b"x")
        (tmp_path / "labels" / "proba" / (fn[:-4] + ".txt")).write_text("0 0.5 0.5 0.2 0.4\n")
        d[fn] = {"nr": i}
    (tmp_path / "proba.json").write_text(json.dumps(d))
    return tmp_path


def test_setul_e_separat_de_antrenare(ds):
    assert adnotare.lista()["total"] == 0
    lst = adnotare.lista(split="proba")
    assert [c["fn"][:4] for c in lst["cadre"]] == ["cam2", "cam1"] and lst["verificate"] == 0      # ordinea de la sorti
    adnotare.salveaza("proba", "cam2-20260101-100000.jpg", [], cine="ana")
    assert [c["fn"][:4] for c in adnotare.lista(split="proba", doar_neverificate=True)["cadre"]] == ["cam1"]
    assert adnotare.lista()["proba"] == {"total": 2, "facute": 1}
    assert adnotare.lista(split="proba")["verificate"] == 1 and not os.path.exists(ds / "images" / "train")
