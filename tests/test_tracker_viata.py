"""A1: trackerul unei camere se construieste o singura data, iar ID-urile nu se reiau niciodata."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
np = pytest.importorskip("numpy")
pytest.importorskip("ultralytics")
import ai_track  # noqa: E402

A, B, C = [10, 10, 60, 110], [300, 10, 360, 120], [500, 200, 560, 320]


class Cutii:
    def __init__(self, lista):
        n = len(lista)
        self.xyxy = np.array(lista, dtype=np.float32).reshape(n, 4)
        self.conf = np.full(n, 0.9, dtype=np.float32)
        self.cls = np.zeros(n, dtype=np.float32)
        self.xywh = np.array([[(a + c) / 2, (b + d) / 2, c - a, d - b] for a, b, c, d in lista],
                             dtype=np.float32).reshape(n, 4)

    def __len__(self):
        return len(self.xyxy)

    def __getitem__(self, i):
        sub = Cutii.__new__(Cutii)
        sub.xyxy, sub.conf, sub.cls, sub.xywh = self.xyxy[i], self.conf[i], self.cls[i], self.xywh[i]
        return sub


@pytest.fixture(autouse=True)
def curat(monkeypatch):
    monkeypatch.setattr(ai_track, "_cam_trackers", {})


def _pas(cam, *cutii):
    return {int(r[4]) for r in ai_track._tracker_cam(cam).update(Cutii(list(cutii)), None)}


def test_al_doilea_obiect_primeste_id_propriu():
    vazute = [_pas(1, A) if i < 2 else _pas(1, A, B) for i in range(5)]
    assert [len(v) for v in vazute] == [1, 1, 1, 2, 2]


def test_camera_adaugata_din_mers_nu_strica_urmarirea():
    for _ in range(2):
        _pas(1, A)
    for _ in range(3):
        doi = _pas(1, A, B)
    _pas(2, A)                                   # camera noua: tracker nou
    for _ in range(3):
        trei, alta = _pas(1, A, B, C), _pas(2, A)
    assert len(trei) == 3 and doi < trei and not (trei & alta)


def test_camera_scoasa_si_repusa_nu_reia_iduri():
    vechi = _pas(1, A)
    ai_track._cam_trackers.pop(1)
    assert _pas(1, A).isdisjoint(vechi)


def test_acelasi_tracker_de_la_un_cadru_la_altul():
    assert ai_track._tracker_cam(3) is ai_track._tracker_cam(3)
