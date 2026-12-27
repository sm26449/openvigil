"""Retentia nu sterge segmente cu evenimente (R1), nici cand arhiva pica (V5), nici la
schimbarea orei (V4): curatarea „la miscare” judeca doar ce poate verifica."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import continuity  # noqa: E402
import record  # noqa: E402
import settings  # noqa: E402

ZI = 86400


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    rec, arh, snap = tmp_path / "rec", tmp_path / "arh", tmp_path / "snap"
    for d in (rec, arh, snap):
        d.mkdir()
    cfg = {"retention_days": 14, "retention_event_days": 60, "retention_min_free_gb": 0,
           "retention_snapshots_days": 90, "arhiva_dir": "", "arhiva_zile": 180, "arhiva_min_free_gb": 0}
    monkeypatch.setattr(record, "REC_DIR", str(rec))
    monkeypatch.setattr(record, "TMP_DIR", str(tmp_path / "tmp"))
    monkeypatch.setattr(record, "SNAP_DIR", str(snap))
    monkeypatch.setattr(settings, "get", lambda k: cfg.get(k))
    monkeypatch.setattr(record, "_cam_retention",
                        lambda cid: (cfg["retention_days"], cfg["retention_event_days"]))
    import probe
    monkeypatch.setattr(probe, "active_ranges", lambda now=None: {})
    return rec, arh, snap, cfg


def _seg(rec, epoch, cam=5):
    (rec / f"cam{cam}").mkdir(exist_ok=True)
    p = rec / f"cam{cam}" / time.strftime("%Y-%m-%d_%H-%M-%SZ.mp4", time.gmtime(epoch))
    p.write_bytes(b"v")
    return p


def _poza(snap, epoch, cam=5):
    d = snap / time.strftime("%Y-%m-%d", time.localtime(epoch))
    d.mkdir(exist_ok=True)
    (d / time.strftime(f"%H%M%S_cam{cam}_x.jpg", time.localtime(epoch))).write_bytes(b"j")


@pytest.mark.parametrize("zile", [1, 2, 3, 6, 14, 59])
def test_miscare_pastreaza_evenimentele_vechi(mediu, zile):
    rec, _, snap, _ = mediu
    now = time.time()
    vechi = _seg(rec, now - zile * ZI)
    _poza(snap, now - zile * ZI + 60)
    gol = _seg(rec, now - 7200)
    _poza(snap, now - 1200 + 60)
    _seg(rec, now - 1200)
    _seg(rec, now - 100)
    assert record.prune_motion(5, record.event_times_toate().get(5, [])) == 1
    assert vechi.exists() and not gol.exists()


def test_miscare_fara_evenimente_recente_nu_sterge(mediu):
    rec, _, snap, _ = mediu
    now = time.time()
    s = _seg(rec, now - 7200)
    _seg(rec, now - 100)
    assert record.prune_motion(5, []) == 0 and s.exists()


def test_fereastra_nu_depaseste_viata_pozelor(mediu):
    rec, _, snap, cfg = mediu
    cfg["retention_snapshots_days"] = 1
    now = time.time()
    s = _seg(rec, now - 1.5 * ZI)
    _poza(snap, now - 100)
    _seg(rec, now - 100)
    assert record.prune_motion(5, record.event_times(5)) == 0 and s.exists()


def test_poze_expirate_inseamna_necunoscut_nu_gol(mediu):
    rec, _, _, cfg = mediu
    cfg["retention_snapshots_days"] = 10
    now = time.time()
    s, expirat = _seg(rec, now - 20 * ZI), _seg(rec, now - 61 * ZI)
    record._prune_body()
    assert s.exists() and not expirat.exists()


def test_segment_ramas_in_urma_ajunge_in_arhiva(mediu, monkeypatch):
    """Serviciu oprit mult: evenimentul e mai vechi decat retentia, dar segmentul il are."""
    rec, arh, snap, cfg = mediu
    cfg.update(arhiva_dir=str(arh), retention_days=2, retention_event_days=2)
    import lant
    monkeypatch.setattr(lant, "get", lambda c, n: None)
    t0 = time.time() - 9 * ZI
    s = _seg(rec, t0)
    _poza(snap, t0 + 30)
    record._prune_body()
    assert not s.exists() and (arh / "cam5" / s.name).exists()


def test_arhiva_indisponibila_pastreaza_segmentul(mediu, monkeypatch):
    rec, arh, snap, cfg = mediu
    cfg.update(arhiva_dir=str(arh / "nemontat"), retention_days=2, retention_event_days=2)
    import escaladare
    alerte = []
    monkeypatch.setattr(escaladare, "alerta", lambda *a, **k: alerte.append(k.get("key")))
    t0 = time.time() - 9 * ZI
    s = _seg(rec, t0)
    _poza(snap, t0 + 30)
    record._prune_body()
    assert s.exists() and alerte == ["arhiva-esuata"]
    assert not (arh / "nemontat").exists()


def test_zi_necitibila_amana_curatarea(mediu, monkeypatch):
    rec, _, snap, _ = mediu
    (snap / time.strftime("%Y-%m-%d")).mkdir()
    real = os.listdir

    def listdir(p):
        if str(p).startswith(str(snap) + os.sep):
            raise PermissionError("x")
        return real(p)
    monkeypatch.setattr(record.os, "listdir", listdir)
    with pytest.raises(PermissionError):
        record.event_times_toate()


def test_dublura_pe_ambele_niveluri_apare_o_data(mediu):
    rec, arh, _, cfg = mediu
    cfg["arhiva_dir"] = str(arh)
    t0 = time.time() - 5 * ZI
    p = _seg(rec, t0)
    _seg(arh, t0)
    assert [f[1] for f in record._files(5)] == [str(p)]


@pytest.fixture
def bucuresti(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Bucharest")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_ora_de_vara(mediu, bucuresti):
    _, _, snap, _ = mediu
    for zi, ore in (("2026-03-29", 23), ("2026-10-25", 25), ("2026-07-01", 24)):
        a, b = continuity._day_bounds(zi)
        assert (b - a) / 3600 == ore
        (snap / zi).mkdir()
        (snap / zi / "120000_cam5_x.jpg").write_bytes(b"j")
    (snap / "2026-10-25" / "033000_cam5_x.jpg").write_bytes(b"j")
    ev = record.event_times(5, days=5000)
    for zi in ("2026-03-29", "2026-10-25", "2026-07-01"):
        assert time.mktime(time.strptime(zi + " 12", "%Y-%m-%d %H")) in ev
    # ora repetata: ambele aparitii, ca niciun segment sa nu para gol
    rep = [e for e in ev if time.strftime("%m%d%H%M", time.localtime(e)) == "10250330"]
    assert len(rep) == 2 and abs(rep[0] - rep[1]) == 3600
