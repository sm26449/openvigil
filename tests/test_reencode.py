"""Recodarea (R3) nu atinge originalul unei probe si nici un segment fara amprenta."""
import os
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import db  # noqa: E402
import lant  # noqa: E402
import probe  # noqa: E402
import record  # noqa: E402
import reencode  # noqa: E402
import settings  # noqa: E402


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    rec, arh = tmp_path / "rec", tmp_path / "arh"
    (rec / "cam5").mkdir(parents=True)
    arh.mkdir()
    monkeypatch.setattr(record, "REC_DIR", str(rec))
    monkeypatch.setattr(settings, "get", lambda k: str(arh) if k == "arhiva_dir" else None)
    lant._init()
    probe._init()
    with db.conn() as c:
        c.execute("TRUNCATE segmente, probe")
    t0 = (int(time.time()) - 86400) // 300 * 300
    p = rec / "cam5" / time.strftime("%Y-%m-%d_%H-%M-%SZ.mp4", time.gmtime(t0))
    p.write_bytes(b"o" * 30000)
    la_encodare = []

    def encoder(cmd, **k):
        with open(cmd[-1], "wb") as f:
            f.write(b"n" * 15000)
        for fn in la_encodare:
            fn()
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    monkeypatch.setattr(reencode.subprocess, "run", encoder)
    return p, arh / "cam5" / p.name, t0, la_encodare


def _protejeaza(t0):
    loc = lambda x: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(x))
    probe.create(5, loc(t0 + 10), loc(t0 + 20))


def test_recodare_normala_pastreaza_amprenta_originalului(mediu):
    p, dest, t0, _ = mediu
    sha = lant.inregistreaza(5, t0, str(p))["sha256"]
    assert reencode._candidates() == [str(p)]
    assert reencode._reencode_one(str(p), "hevc_nvenc") == 15000
    assert not p.exists() and dest.exists()
    r = lant.get(5, p.name)
    assert r["sha256_orig"] == sha and r["recodat"] and lant.verifica(5, p.name)["ok"]


def test_proba_nu_e_candidat(mediu):
    p, _, t0, _ = mediu
    _protejeaza(t0)
    assert reencode._candidates() == []


def test_protectie_adaugata_in_timpul_encodarii(mediu):
    p, dest, t0, la_encodare = mediu
    lant.inregistreaza(5, t0, str(p))
    la_encodare.append(lambda: _protejeaza(t0))
    assert reencode._reencode_one(str(p), "hevc_nvenc") == 0
    assert p.read_bytes() == b"o" * 30000 and not dest.exists()
    assert os.listdir(p.parent) == [p.name] and os.listdir(dest.parent) == []


def test_fara_amprenta_originalul_ramane(mediu):
    p, dest, _, _ = mediu
    assert reencode._reencode_one(str(p), "hevc_nvenc") == 0
    assert p.exists() and not dest.exists()


def test_probele_necitibile_opresc_runda(mediu, monkeypatch):
    p, _, _, _ = mediu
    monkeypatch.setattr(probe, "active_ranges", lambda now=None: (_ for _ in ()).throw(RuntimeError("PG")))
    with pytest.raises(RuntimeError):
        reencode._candidates()
