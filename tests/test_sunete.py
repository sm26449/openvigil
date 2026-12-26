"""Recunoasterea sunetelor (app/sunete.py): ritmul alarmei de fum, cand se intreaba modelul, proba."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import ai_client  # noqa: E402
import hooks  # noqa: E402
import rules  # noqa: E402
import settings  # noqa: E402
import sunete as S  # noqa: E402

R = S.RATA


def fundal(sec, nivel=0.003, seed=1):
    return np.random.default_rng(seed).normal(0, nivel, int(sec * R)).astype(np.float32)


def bipuri(starturi, durata, sec=12, hz=3100, amp=0.05):
    a, t = fundal(sec), np.arange(int(durata * R)) / R
    for s in starturi:
        i = int(s * R)
        b = amp * np.sin(2 * np.pi * hz * t)[:max(0, len(a) - i)]
        a[i:i + len(b)] += b
    return a


def t3(off=0.3):
    return [off + g * 4 + k for g in range(3) for k in range(3) if off + g * 4 + k < 11.4]


@pytest.fixture
def mediu(tmp_path, monkeypatch):
    cfg = {"sunete_activ": True, "sunete_proba": True, "sunete_prag_geam": 0.07}
    monkeypatch.setattr(settings, "get", cfg.get)
    monkeypatch.setattr(S, "DIR", str(tmp_path / "sunete"))
    monkeypatch.setattr(S, "_ultim", {})
    monkeypatch.setattr(S, "_stare", {"intrebari": 0, "esecuri": 0, "ultima": None})
    monkeypatch.setattr(S._coada, "pune", lambda fn, *a: fn(*a) or True)
    ev = []
    monkeypatch.setattr(hooks, "emit", lambda tip, cam, **d: ev.append((tip, cam, d)))
    return cfg, ev


@pytest.mark.parametrize("off", [0.1, 0.9, 2.2, 3.4])
def test_ritmul_standard_e_alarma_de_fum(off):
    r = S.alarma_ton(bipuri(t3(off), 0.5))
    assert r and r["ritm"] == "T3" and abs(r["hz"] - 3100) < 60


def test_un_bip_scurt_pe_secunda_e_ritm_regulat():
    assert S.alarma_ton(bipuri([0.4 + i for i in range(11)], 0.2))["ritm"] == "regulat"


def test_ce_nu_e_alarma():
    assert S.alarma_ton(fundal(12)) is None
    assert S.alarma_ton(bipuri([1, 6], 0.5)) is None                       # baterie descarcata, usa
    assert S.alarma_ton(bipuri(t3(), 0.5, hz=1200)) is None                # camion in marsarier
    assert S.alarma_ton(bipuri([0], 12)) is None                           # ton continuu
    assert S.alarma_ton(bipuri([0.3, 0.9, 2.8, 3.1, 5.5, 8, 8.6, 10.9], 0.3)) is None   # fara ritm
    assert S.alarma_ton(np.zeros(100, np.float32)) is None


def hraneste(asc, a, fond=-50, t0=1000.0):
    x = (np.clip(a, -1, 1) * 32767).astype("<i2")
    for i in range(len(x) // R):
        asc.adauga(x[i * R:(i + 1) * R].tobytes(), fond, now=t0 + i)


def test_alarma_in_proba_se_noteaza_o_singura_data(mediu, monkeypatch):
    monkeypatch.setattr(ai_client, "sunet", lambda pcm: None)              # merge si fara nvr-ai
    hraneste(S.Ascultator(5), np.concatenate([bipuri(t3(), 0.5)] * 3))
    assert [(e[0], e[1], e[2]["eticheta"], e[2]["proba"]) for e in mediu[1]] == [("sunet", 5, "alarma_fum", True)]
    x, = S.lista()
    assert os.path.getsize(S.cale_wav(x["id"])) == 44 + 12 * R * 2
    assert S.lista({7}) == [] and len(S.lista({5})) == 1


def test_ritmul_regulat_cere_sa_tina(mediu, monkeypatch):
    monkeypatch.setattr(ai_client, "sunet", lambda pcm: None)
    a = np.concatenate([bipuri([0.4 + i for i in range(11)] + [11.4], 0.2)] * 3)
    hraneste(S.Ascultator(5), a[:18 * R])
    assert mediu[1] == []
    hraneste(S.Ascultator(6), a)
    assert len(mediu[1]) == 1


def test_modelul_e_intrebat_doar_cand_ceva_iese_din_fond(mediu, monkeypatch):
    intrebat = []
    monkeypatch.setattr(ai_client, "sunet", lambda pcm: intrebat.append(len(pcm)) or {"geam": 0.4, "top": []})
    hraneste(S.Ascultator(5), fundal(20))
    assert intrebat == []
    a = fundal(20)
    a[8 * R:8 * R + 3000] += 0.3 * np.random.default_rng(3).normal(0, 1, 3000).astype(np.float32)
    hraneste(S.Ascultator(5), a)
    assert intrebat == [S.GEAM_S * R * 2]
    assert mediu[1][0][2]["eticheta"] == "geam" and mediu[1][0][2]["scor"] == 0.4


def test_sub_prag_sau_fara_raspuns_nu_e_eveniment(mediu, monkeypatch):
    rasp = iter([{"geam": 0.05, "top": []}, None, {"error": "x"}])
    monkeypatch.setattr(ai_client, "sunet", lambda pcm: next(rasp))
    for i in range(3):
        S._intreaba(5, np.zeros(R, np.int16), np.zeros(R, np.int16), 1000.0 + i)
    assert mediu[1] == [] and S.stare()["intrebari"] == 3 and S.stare()["esecuri"] == 2


def test_lista_e_marginita_si_verdictul_se_retrage(mediu, monkeypatch):
    monkeypatch.setattr(S, "MAX_INTRARI", 3)
    for i in range(5):
        assert S.recunoscut(5, "geam", np.zeros(R, np.int16), 1000 + i * 60, scor=0.5)
    assert not S.recunoscut(5, "geam", np.zeros(R, np.int16), 1245, scor=0.5)      # racire
    lst = S.lista()
    assert len(lst) == 3 and len([f for f in os.listdir(S.DIR) if f.endswith(".wav")]) == 3
    assert S.verdict(lst[0]["id"], False)["corect"] is False
    assert "corect" not in S.verdict(lst[0]["id"], None)
    assert S.verdict("nuexista", True) is None


def test_microfon_mut():
    ora = {"n": 3600, "l90": -70, "max": -69.5}
    assert S.e_mut([ora] * 20) is True
    assert S.e_mut([ora] * 5) is None                                      # prea devreme de spus
    assert S.e_mut([ora] * 19 + [{"n": 3600, "l90": -70, "max": -40}]) is False


def test_proba_nu_da_incident_nici_la_recitire_si_nu_porneste_reguli(monkeypatch):
    ev = {"tip": "sunet", "t": "2026-01-10 23:30:00", "eticheta": "alarma_fum", "cam": 1}
    assert rules.event_severity({**ev, "proba": True}) == "info"
    assert rules.event_severity({**ev, "proba": False}) == "critic"
    assert rules.severity("sunet", {"eticheta": "geam"}, False, False, "acasa") == "atentie"
    monkeypatch.setattr(rules, "_journal", lambda *a: True)
    pornite = []
    monkeypatch.setattr(rules, "load", lambda: pornite.append(1) or [])
    rules.on_event("sunet", 1, {"eticheta": "geam", "proba": True})
    assert pornite == []
    rules.on_event("sunet", 1, {"eticheta": "geam", "proba": False})
    assert pornite == [1]


def test_trasaturile_au_forma_si_scara_modelului():
    m = pytest.importorskip("transformers") and __import__("sunete_model")
    x = m.trasaturi(m.normeaza(fundal(5)))
    assert x.shape == (1024, 128) and np.isfinite(x).all()
    assert abs(float(x[600:].mean()) - (4.2677393 / (2 * 4.5689974))) < 1e-3   # restul = tacere
    with pytest.raises(ValueError):
        m.clasifica(b"\0" * 1000)
