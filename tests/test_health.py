"""health._rec_size: marimea inregistrarilor e refolosita un minut (Setari sondeaza /api/system
la 5 s, iar fiecare calcul face stat pe toate segmentele — audit de performanta P-13)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import health  # noqa: E402


def test_marimea_inregistrarilor_refolosita(tmp_path, monkeypatch):
    (tmp_path / "cam1").mkdir()
    (tmp_path / "cam1" / "a.mp4").write_bytes(b"x" * 10)
    (tmp_path / "cam1" / "a.txt").write_bytes(b"x" * 99)
    monkeypatch.setattr(health, "_rec_memo", {"t": 0.0, "dir": None, "v": 0})
    t = [1000.0]
    monkeypatch.setattr(health.time, "time", lambda: t[0])
    assert health._rec_size(str(tmp_path)) == 10
    (tmp_path / "cam1" / "b.mp4").write_bytes(b"x" * 5)
    t[0] += 30
    assert health._rec_size(str(tmp_path)) == 10              # din memorie
    t[0] += 31
    assert health._rec_size(str(tmp_path)) == 15              # expirat: recalculat
    assert health._rec_size(str(tmp_path / "lipsa")) == 0     # alt director, inexistent


def test_eroarea_la_mijloc_pastreaza_ultimul_total_bun(tmp_path, monkeypatch):
    (tmp_path / "cam1").mkdir()
    (tmp_path / "cam1" / "a.mp4").write_bytes(b"x" * 10)
    monkeypatch.setattr(health, "_rec_memo", {"t": 0.0, "dir": None, "v": 0})
    t = [1000.0]
    monkeypatch.setattr(health.time, "time", lambda: t[0])
    assert health._rec_size(str(tmp_path)) == 10
    t[0] += 61
    real = health.os.scandir

    def stricat(p):
        raise PermissionError("acces")
    monkeypatch.setattr(health.os, "scandir", stricat)
    assert health._rec_size(str(tmp_path)) == 10              # nu un total partial (0)
    monkeypatch.setattr(health.os, "scandir", real)


def test_rezumatul_urmaririi_pentru_centrul_de_sanatate():
    """W-02: ce ajunge in interfata din /health al lui ai."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
    import pytest
    rs = pytest.importorskip("routes_system")
    assert rs.urmarire_rezumat(None) is None
    r = rs.urmarire_rezumat({"tura_s": 0.43, "fara_cadre": [9], "cititoare_lente": {"12": 0.7, "3": 0.8},
                             "emit_coada": 0, "semantic_reconciliere": {"amanate": {"a": 300, "b": 12}}})
    assert r["fara_cadre"] == [9] and r["cititoare_lente"] == ["3", "12"]
    assert r["amanate"] == {"directoare": 2, "vectori": 312}
