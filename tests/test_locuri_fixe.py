"""Lucrurile fixe luate drept om (app/locuri_fixe.py) si felul in care le arata panoul camerei (app/vizite.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import detect  # noqa: E402
import detectie_feedback  # noqa: E402
import jurnal  # noqa: E402
import locuri_fixe  # noqa: E402
import scena_web  # noqa: E402
import snaps  # noqa: E402
import vizite  # noqa: E402

BRAD = [0.40, 0.45, 0.06, 0.12]
LANGA = [0.44, 0.45, 0.06, 0.12]         # un om care trece pe langa brad


@pytest.fixture(autouse=True)
def izolat(tmp_path, monkeypatch):
    monkeypatch.setattr(locuri_fixe, "FILE", str(tmp_path / "locuri.json"))
    monkeypatch.setattr(snaps, "SNAP_DIR", str(tmp_path / "snap"))
    monkeypatch.setattr(locuri_fixe, "_cache", {"m": None, "v": {}})
    snaps._index.clear()


def ev(ts, chenar=BRAD, tip="detectie", **d):
    return {"id": f"e{ts}{tip}", "ts": ts, "t": "2026-01-10 12:00:00", "tip": tip, "sev": "info", "cam": 1,
            "eticheta": "person", "chenar": chenar, **d}


def test_locul_ignora_doar_acelasi_chenar():
    x = locuri_fixe.adauga(1, BRAD, "person", "ana")
    assert locuri_fixe.ignorat(1, [0.402, 0.452, 0.058, 0.121])
    assert not locuri_fixe.ignorat(1, LANGA) and not locuri_fixe.ignorat(2, BRAD)
    assert locuri_fixe.adauga(1, BRAD, "car", "ana")["id"] == x["id"]
    assert locuri_fixe.scoate(1, x["id"]) and not locuri_fixe.ignorat(1, BRAD)
    assert not locuri_fixe.scoate(1, x["id"])


def test_detectia_respecta_locul():
    locuri_fixe.adauga(1, BRAD, "person", "ana")
    d = detect.CamState.__new__(detect.CamState)
    d.cam_id = 1
    ctx = {"e_noapte": False, "prag_vreme": 0, "zone": None, "invata": False}
    b = lambda c: {"x": c[0], "y": c[1], "w": c[2], "h": c[3], "lbl": "person", "conf": .9}
    assert d._gate_comun(b(BRAD), ctx) == "loc_fix" and d._gate_comun(b(LANGA), ctx) is None


def test_repetat_inseamna_des_si_mult_timp():
    r = locuri_fixe.repetate
    assert r([(i * 600, BRAD) for i in range(5)]) == [BRAD]
    assert r([(i * 600, BRAD) for i in range(4)]) == []                 # de prea putine ori
    assert r([(i * 60, BRAD) for i in range(9)]) == []                  # cineva care a stat 8 minute
    assert r([(i * 600, [0.1 * i, .4, .05, .1]) for i in range(8)]) == []


def test_omul_de_langa_brad_are_randul_lui():
    evs = [ev(i * 600) for i in range(8)] + [ev(2000, LANGA)]
    gr = vizite.intamplari(sorted(evs, key=lambda e: -e["ts"]))
    assert sorted((g["fix"], g["n"]) for g in gr) == [(False, 1), (True, 8)]


def test_episodul_de_pe_locul_fix_merge_cu_el():
    pe_loc = [[0.43, 0.51, 0.06], [0.431, 0.512, 0.059]]
    assert locuri_fixe.traseu_in(pe_loc, BRAD)
    assert not locuri_fixe.traseu_in(pe_loc + [[0.6, 0.51, 0.06]], BRAD) and not locuri_fixe.traseu_in([], BRAD)
    assert not locuri_fixe.traseu_in([[0.43, 0.51, 0.02]], BRAD)        # mult mai mic: altcineva, in spate


def test_poza_e_a_aparitiei_nu_a_vecinului(tmp_path):
    zi = tmp_path / "snap" / "2026-01-10"
    zi.mkdir(parents=True)
    (zi / "120001_cam1_car.jpg").write_bytes(b"x")
    assert vizite.poza_exacta(ev(1)) is None
    (zi / "120002_cam1_person.jpg").write_bytes(b"x")
    snaps._index.clear()
    assert vizite.poza_exacta(ev(1)) == ("2026-01-10", "120002_cam1_person.jpg")


def test_decupajul_nu_iese_din_camera_ceruta(tmp_path):
    from PIL import Image
    zi = tmp_path / "snap" / "2026-01-10"
    zi.mkdir(parents=True)
    Image.new("RGB", (640, 360)).save(zi / "120002_cam1_person.jpg")
    assert vizite.decupaj(1, "2026-01-10", "120002_cam1_person.jpg")[:2] == b"\xff\xd8"
    for cam, z, fn in ((2, "2026-01-10", "120002_cam1_person.jpg"), (1, "../x", "120002_cam1_person.jpg"), (1, "2026-01-10", "../a.jpg")):
        assert vizite.decupaj(cam, z, fn) is None


@pytest.mark.parametrize("n,loc", [(8, True), (2, False)])
def test_fals_opreste_locul_doar_daca_se_repeta(tmp_path, monkeypatch, n, loc):
    zi = tmp_path / "snap" / "2026-01-10"
    zi.mkdir(parents=True)
    (zi / "120000_cam1_person.jpg").write_bytes(b"x")
    evs = [ev(i * 600) for i in range(n)]
    dat = []
    monkeypatch.setattr(jurnal, "dupa_id", lambda ids: [e for e in evs if e["id"] in ids])
    monkeypatch.setattr(jurnal, "query", lambda **k: evs)
    monkeypatch.setattr(detectie_feedback, "verdict", lambda *a, **k: dat.append((a[4], k["nume"])))
    r = vizite.verdict(1, evs[0]["id"], False, "ana")
    assert bool(r["loc"]) is loc and locuri_fixe.ignorat(1, BRAD) is loc
    assert dat == [("gresit", scena_web.NIMIC if loc else None)]
    assert vizite.verdict(2, evs[0]["id"], False, "ana") is None        # eveniment de pe alta camera
