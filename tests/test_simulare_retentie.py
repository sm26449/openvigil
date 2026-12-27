"""Simularea retentiei spune exact ce face curatarea reala: aceleasi fisiere sterse, mutate, pastrate."""
import os
import shutil
import time
from collections import namedtuple

import pytest

import probe
import record
import settings
import simulare_retentie as sim

ZI = 86400
Spatiu = namedtuple("Spatiu", "total used free")


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    rec, arh, snap = tmp_path / "rec", tmp_path / "arh", tmp_path / "snap"
    for x in (rec, arh, snap):
        x.mkdir()
    (tmp_path / "data").mkdir()
    cfg = {"retention_days": 5, "retention_event_days": 20, "retention_min_free_gb": 0, "retention_snapshots_days": 90,
           "arhiva_dir": "", "arhiva_zile": 30, "arhiva_min_free_gb": 0}
    monkeypatch.setattr(record, "ROOT", str(tmp_path))
    monkeypatch.setattr(record, "REC_DIR", str(rec))
    monkeypatch.setattr(record, "TMP_DIR", str(tmp_path / "tmp"))
    monkeypatch.setattr(record, "SNAP_DIR", str(snap))
    monkeypatch.setattr(settings, "get", lambda k: cfg.get(k))
    monkeypatch.setattr(probe, "active_ranges", lambda now=None: {})
    import escaladare
    import lant
    monkeypatch.setattr(escaladare, "alerta", lambda *a, **k: None)
    monkeypatch.setattr(lant, "get", lambda c, n: None)
    return rec, arh, snap, cfg


def _seg(d, zile, cam=5, octeti=1000):
    e = time.time() - zile * ZI
    (d / f"cam{cam}").mkdir(exist_ok=True)
    p = d / f"cam{cam}" / time.strftime("%Y-%m-%d_%H-%M-%SZ.mp4", time.gmtime(e))
    p.write_bytes(b"v" * octeti)
    return p


def _poza(snap, zile, cam=5):
    e = time.time() - zile * ZI + 60
    d = snap / time.strftime("%Y-%m-%d", time.localtime(e))
    d.mkdir(exist_ok=True)
    (d / time.strftime(f"%H%M%S_cam{cam}_x.jpg", time.localtime(e))).write_bytes(b"j")


def _fisiere(d):
    return {f for _, _, fs in os.walk(d) for f in fs}


@pytest.mark.parametrize("cu_arhiva", [False, True])
def test_simularea_e_curatarea(mediu, monkeypatch, cu_arhiva):
    rec, arh, snap, cfg = mediu
    if cu_arhiva:
        cfg["arhiva_dir"] = str(arh)
        _seg(arh, 40)
        _seg(arh, 25)
    for z in (1, 3, 6, 8, 12, 22, 35):
        _seg(rec, z)
        _seg(rec, z + 0.5)
        _poza(snap, z)
    a, b = time.time() - 12.6 * ZI, time.time() - 12.4 * ZI
    monkeypatch.setattr(probe, "active_ranges", lambda now=None: {5: [(a, b)]})
    inainte = _fisiere(rec), _fisiere(arh)
    soarta = sim._ruleaza(sim._Date(), {k: cfg[k] for k in sim.GLOBALE})[0]
    assert (_fisiere(rec), _fisiere(arh)) == inainte            # simularea nu atinge nimic
    record._prune_body()
    for p, (_, ce, _, _) in soarta.items():
        muta = os.path.join(str(arh), "cam5", os.path.basename(p))
        assert os.path.exists(p) == (ce == "pastreaza"), (p, ce)
        assert ce != "muta" or os.path.exists(muta)
    assert {ce for _, ce, _, _ in soarta.values()} == ({"pastreaza", "sterge", "muta"} if cu_arhiva else {"pastreaza", "sterge"})


def test_garda_de_spatiu_ca_in_realitate(mediu, monkeypatch):
    rec, _, snap, cfg = mediu
    for z in (1, 2, 3, 4):
        _seg(rec, z)
    _poza(snap, 4)
    cfg["retention_min_free_gb"] = 2500 / sim.GB
    disc = lambda c: Spatiu(10000, 0, 4000 - 1000 * len(_fisiere(rec)))
    monkeypatch.setattr(shutil, "disk_usage", disc)
    r = sim.simuleaza()["acum"]
    assert r["total"]["sterge_spatiu"]["n"] == 3 and r["total"]["sterge_evenimente"]["n"] == 0
    record._prune_body()
    ramas, = _fisiere(rec)
    assert record.fn_epoch(ramas) < time.time() - 3.5 * ZI     # cel cu eveniment


def test_ce_s_ar_sterge_in_plus(mediu):
    rec, _, snap, _ = mediu
    _seg(rec, 4)
    _seg(rec, 10)
    _poza(snap, 10)
    r = sim.simuleaza({"retention_days": 3, "retention_event_days": 7})
    assert r["acum"]["total"]["sterge"]["n"] == 0
    assert (r["in_plus"]["n"], r["in_plus"]["evenimente"]) == (2, 1)
    r = sim.simuleaza(camera={"id": 5, "days": 3})
    assert (r["in_plus"]["n"], r["in_plus"]["evenimente"]) == (1, 0)
    assert sim.simuleaza({"retention_days": 9})["in_plus"]["n"] == 0


def test_trecerea_pe_miscare(mediu):
    rec, _, snap, _ = mediu
    for z in (0.001, 0.02, 0.1, 1):
        _seg(rec, z)
    _poza(snap, 0.02)
    _poza(snap, 1)
    r = sim.simuleaza(camera={"id": 5, "record": "motion"})
    assert r["in_plus"]["n"] == 1
    assert r["nou"]["camere"][0]["detectie_tacuta"] is False


def test_arhiva_disparuta_nu_sterge_evenimentele(mediu):
    rec, arh, snap, _ = mediu
    _seg(rec, 6)
    _poza(snap, 6)
    r = sim.simuleaza({"arhiva_dir": str(arh / "nu")})["nou"]
    assert r["arhiva_lipsa"] and r["total"]["sterge"]["n"] == 0 and r["total"]["muta"]["n"] == 0


def test_probele_necitibile_se_spun(mediu, monkeypatch):
    def pica(now=None):
        raise RuntimeError("baza")
    monkeypatch.setattr(probe, "active_ranges", pica)
    with pytest.raises(RuntimeError):
        sim.simuleaza()
