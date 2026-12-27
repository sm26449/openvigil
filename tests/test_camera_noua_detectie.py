"""Detectia AI pornita chiar la adaugarea camerei (formular, scanare, demo)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
flask = pytest.importorskip("flask")
import routes_cameras as rc  # noqa: E402


@pytest.fixture
def cutie(monkeypatch):
    """Registrul de camere in memorie; fluxurile, jurnalul si camerele reale nu se ating."""
    st = {"cams": [], "pornite": [], "id": 100}

    def nid(_cams):
        st["id"] += 1
        return st["id"]
    monkeypatch.setattr(rc, "load_ext", lambda: [dict(c) for c in st["cams"]])
    monkeypatch.setattr(rc, "save_ext", lambda c: st.update(cams=[dict(x) for x in c]))
    monkeypatch.setattr(rc, "next_cam_id", nid)
    for f in ("invalidate_cam_cache", "sync_all_watchers", "reload_streams"):
        monkeypatch.setattr(rc, f, lambda *a, **k: None)
    monkeypatch.setattr(rc.audit, "log", lambda *a, **k: None)
    monkeypatch.setattr(rc.drivers, "probe_features", lambda cam: {})
    monkeypatch.setattr(rc.drivers, "setup_camera", lambda cam, f: None)
    monkeypatch.setattr(rc.detect, "set_detect", lambda cid, on=None, **k: st["pornite"].append((cid, on)))
    return st


def _cere(f, corp):
    with flask.Flask("t").test_request_context(json=corp, method="POST"):
        return f().get_json()


def test_demo_porneste_detectia_doar_pe_camerele_noi(cutie):
    assert _cere(rc.api_demo_camere, {"actiune": "adauga"})["ok"]
    assert [on for _, on in cutie["pornite"]] == [True] * 4
    cutie["pornite"].clear()
    _cere(rc.api_demo_camere, {"actiune": "adauga"})          # exista deja: alegerea omului ramane
    assert cutie["pornite"] == []


@pytest.mark.parametrize("corp,pornite", [({"detect": True}, 1), ({"detect": False}, 0), ({}, 0)])
def test_importul_din_scanare(cutie, corp, pornite):
    d = _cere(rc.api_import, {"cameras": [{"ip": "192.168.1.10", "user": "admin", "pass": "x"}], **corp})
    assert len(d["added"]) == 1 and len(cutie["pornite"]) == pornite


def test_camera_ramane_adaugata_daca_detectia_nu_porneste(cutie, monkeypatch):
    def pica(*a, **k):
        raise OSError("disc plin")
    monkeypatch.setattr(rc.detect, "set_detect", pica)
    d = _cere(rc.api_import, {"cameras": [{"ip": "192.168.1.11"}], "detect": True})
    assert d["ok"] and len(cutie["cams"]) == 1
