"""Teste pentru app/track.py — bookkeeping-ul de urmarire (fara model, fara camera)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import track  # noqa: E402


def test_directie():
    assert track.directie(200, 10) == "stanga→dreapta"
    assert track.directie(-200, 10) == "dreapta→stanga"
    assert track.directie(5, 120) == "sus→jos"
    assert track.directie(5, -120) == "jos→sus"
    assert track.directie(10, 10) == "stationar"


def test_track_confirmat_cu_durata_si_directie():
    t = track.Tracker(14)
    for i in range(8):   # 8 cadre, se misca spre dreapta
        t.update([(1, "car", 100 + i * 30, 200)], now=100.0 + i * 0.25)
    gata = t.expire(now=100.0 + 8 * 0.25 + track.LOST_TTL + 0.1)
    assert len(gata) == 1
    obj = gata[0]
    assert obj["eticheta"] == "car" and obj["cadre"] == 8
    assert obj["directie"] == "stanga→dreapta"
    assert obj["durata"] == 1.8   # 7 intervale x 0.25s = 1.75, rotunjit la o zecimala
    assert t.tracks == {}   # inchis si scos


def test_aparitiile_scurte_nu_se_numara():
    t = track.Tracker(14)
    for i in range(track.MIN_FRAMES - 1):   # sub pragul de confirmare
        t.update([(2, "person", 100, 100 + i)], now=50.0 + i * 0.25)
    assert t.expire(now=200.0) == []


def test_trackul_viu_nu_expira():
    t = track.Tracker(14)
    for i in range(10):
        t.update([(3, "dog", 100 + i, 100)], now=10.0 + i * 0.25)
    # inca in cadru (ultimul update recent) -> nu se inchide
    assert t.expire(now=10.0 + 10 * 0.25 + 0.5) == []
    assert 3 in t.tracks


def test_doua_masini_consecutive_sunt_doua_obiecte():
    t = track.Tracker(14)
    for i in range(8):
        t.update([(10, "car", 50 + i * 40, 200)], now=0.0 + i * 0.25)
    # prima iese; a doua intra la 4 secunde (ID nou de la tracker)
    for i in range(8):
        t.update([(11, "car", 50 + i * 40, 210)], now=6.0 + i * 0.25)
    gata = t.expire(now=6.0 + 8 * 0.25 + track.LOST_TTL + 0.1)
    assert len(gata) == 2   # exact doua, nu un episod comun


def test_ask_prefera_numararea_din_urmarire(monkeypatch):
    import time as _time
    import ask
    import jurnal
    acum = _time.strftime("%Y-%m-%d %H:%M:%S")
    for i in range(5):
        jurnal.insert({'id':f'car-{i}', 't':acum, 'tip':'obiect', 'cam':14, 'eticheta':'car',
                       'directie':'stanga→dreapta', 'durata':3.2, 'cadre':12})
    r = ask.answer("cate masini au trecut azi?", cam_names={14: "Strada"})
    assert r['counts']['tracked'] == 5 and r['counts']['complete'] is False
    assert 'numărătoare completă' in r['raspuns'] and 'exact 5' not in r['raspuns']
    assert "stanga→dreapta" in r["raspuns"]


# ---- vetoul invatat si pe drumul urmaritorului (cam6, 2026-11: 253 de episoade false) ----

class _Scorer:
    """scorer_fp simulat: suprima doar in jumatatea stanga a cadrului, si numara intrebarile."""
    def __init__(self, suprima_x=0.5, arunca=False):
        self.n = 0; self.suprima_x = suprima_x; self.arunca = arunca
    def regim_din_ora(self, ora):
        return "noapte"
    def scor(self, cam, eticheta, regim, box):
        self.n += 1
        if self.arunca:
            raise RuntimeError("PostgreSQL cazut")
        return {"suprima": box[0] + box[2] / 2 < self.suprima_x}


def _cu_veto(monkeypatch, scorer, pornit=True):
    import detect
    import episoade
    monkeypatch.setitem(sys.modules, "scorer_fp", scorer)
    monkeypatch.setattr(detect, "cam_cfg", lambda cam: {"scorer_fp": pornit})
    cadre = []
    monkeypatch.setattr(episoade, "cadru", lambda cam, persoane, now: cadre.append((cam, list(persoane), now)))
    return cadre


def _om(t, tid, x, y, now):
    t.update([(tid, "person", x * 640, y * 360, [x - 0.03, y - 0.1, 0.06, 0.2])], now)


def test_omul_nemiscat_in_loc_invatat_fals_nu_intra_in_episod(monkeypatch):
    sc = _Scorer()
    cadre = _cu_veto(monkeypatch, sc)
    t = track.Tracker(6)
    for i in range(40):                       # 10 s pe loc, in stanga (invatat fals)
        _om(t, 1, 0.2, 0.5, 100.0 + i * 0.25)
    assert cadre == []
    assert sc.n == 1                          # o singura intrebare in OM_REVERIFICA


def test_omul_care_se_misca_e_real_definitiv(monkeypatch):
    cadre = _cu_veto(monkeypatch, _Scorer())
    t = track.Tracker(6)
    for i in range(10):
        _om(t, 1, 0.2, 0.5, 100.0 + i * 0.25)
    assert cadre == []
    for i in range(10):                       # pleaca, dar ramane tot in zona „falsa”
        _om(t, 1, 0.2 + 0.02 * (i + 1), 0.5, 103.0 + i * 0.25)
    n = len(cadre)
    assert n > 0
    _om(t, 1, 0.2, 0.5, 120.0)                # revine pe locul vechi: tot om
    assert len(cadre) == n + 1


def test_in_afara_locului_invatat_omul_trece(monkeypatch):
    cadre = _cu_veto(monkeypatch, _Scorer())
    t = track.Tracker(6)
    for i in range(10):
        _om(t, 1, 0.8, 0.5, 100.0 + i * 0.25)
    assert len(cadre) == 10 - track.MIN_FRAMES + 1


def test_fara_filtru_pe_camera_sau_cu_eroare_omul_trece(monkeypatch):
    for sc, pornit in ((_Scorer(), False), (_Scorer(arunca=True), True)):
        cadre = _cu_veto(monkeypatch, sc, pornit=pornit)
        t = track.Tracker(6)
        for i in range(10):
            _om(t, 1, 0.2, 0.5, 100.0 + i * 0.25)
        assert len(cadre) == 10 - track.MIN_FRAMES + 1


def test_verdictul_se_reverifica(monkeypatch):
    sc = _Scorer()
    cadre = _cu_veto(monkeypatch, sc)
    t = track.Tracker(6)
    for i in range(10):
        _om(t, 1, 0.2, 0.5, 100.0 + i * 0.25)
    sc.suprima_x = 0.0                         # memoria s-a schimbat (un ✓ dat intre timp)
    _om(t, 1, 0.2, 0.5, 102.0 + track.OM_REVERIFICA)       # prima intrebare: la cadrul MIN_FRAMES
    assert len(cadre) == 1 and sc.n == 2
