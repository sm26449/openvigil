"""Verdictele ✓/✕ date pe Telegram ajung in triaj, iar precizia se calculeaza din ele (F3)."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import incidents  # noqa: E402
import rules  # noqa: E402

T = 1_790_000_000.0


@pytest.fixture
def ack(tmp_path, monkeypatch):
    monkeypatch.setattr(incidents, "ACK_FILE", str(tmp_path / "incidents.json"))
    return incidents


def ep(eid, cam=6, ts=T, durata=120, **kw):
    return {"id": eid, "tip": "episod", "cam": cam, "ts": ts, "inceput": "x", "durata_sec": durata, **kw}


def test_potriveste_episodul_pe_tot_intervalul():
    e = ep("a", ts=T, durata=300)
    assert incidents.potriveste(e, T - 300, "person")              # inceputul
    assert incidents.potriveste(e, T - 150, "person")              # mijlocul
    assert incidents.potriveste(e, T + incidents.FEREASTRA, "person")
    assert not incidents.potriveste(e, T + incidents.FEREASTRA + 5, "person")
    assert not incidents.potriveste(e, T - 150, "car")             # episodul e despre oameni


def test_potriveste_intrusul_dupa_eticheta():
    e = {"id": "i", "tip": "intrus", "cam": 6, "ts": T, "eticheta": "car"}
    assert incidents.potriveste(e, T + 30, "car")
    assert not incidents.potriveste(e, T + 30, "person")
    assert not incidents.potriveste({"id": "p", "tip": "parcare_inceput", "cam": 6, "ts": T}, T, "car")


def test_stare_din_verdicte():
    assert incidents.stare_din_verdicte({"a": "ok", "b": "gresit"}) == "confirmat"   # a fost cineva
    assert incidents.stare_din_verdicte({"a": "gresit", "b": "gresit"}) == "fals"
    assert incidents.stare_din_verdicte({}) is None


def test_verdictul_trateaza_incidentul_si_e_idempotent(ack):
    evs = [ep("e1"), ep("e2", cam=7), ep("e3", ts=T + 3600)]
    assert ack.din_verdict(6, T - 60, "person", "gresit", "d-1", cine="telegram:S", evenimente=evs) == ["e1"]
    st = ack._load()["e1"]
    assert st["stare"] == "fals" and st["cine"] == "verdict:telegram:S"
    ack.din_verdict(6, T - 60, "person", "gresit", "d-1", evenimente=evs)            # acelasi verdict
    assert ack._load()["e1"]["verdicte"] == {"d-1": "gresit"}
    ack.din_verdict(6, T - 30, "person", "ok", "d-2", evenimente=evs)                # alt cadru: om real
    assert ack._load()["e1"]["stare"] == "confirmat"
    assert set(ack._load()) == {"e1"}                                                # alta camera / ora: neatinse


def test_necunoscut_nu_schimba_nimic(ack):
    assert ack.din_verdict(6, T, "person", "necunoscut", "d-1", evenimente=[ep("e1")]) == []
    assert ack._load() == {}


def test_decizia_din_triaj_nu_se_suprascrie(ack):
    ack.set_state("e1", "confirmat", who="admin")
    ack.din_verdict(6, T, "person", "gresit", "d-1", evenimente=[ep("e1")])
    assert ack._load()["e1"] == {**ack._load()["e1"], "stare": "confirmat", "cine": "admin"}
    # auto-rezolvarea nu e o decizie umana: verdictul o inlocuieste
    ack.set_state("e2", "confirmat", who="auto")
    ack.din_verdict(6, T, "person", "gresit", "d-2", evenimente=[ep("e2")])
    assert ack._load()["e2"]["stare"] == "fals"


def test_triajul_peste_verdict_castiga(ack):
    ack.din_verdict(6, T, "person", "gresit", "d-1", evenimente=[ep("e1")])
    ack.set_state("e1", "confirmat", who="admin")
    assert ack._load()["e1"]["cine"] == "admin" and "verdicte" not in ack._load()["e1"]


def test_precizia_pe_tip_si_camera(ack, monkeypatch):
    acum = time.time()
    evs = [ep("e1", ts=acum - 1000, sev="critic"), ep("e2", ts=acum - 2000, sev="critic"),
           ep("e3", ts=acum - 3000, sev="critic"),
           {"id": "i1", "tip": "intrus", "cam": 7, "ts": acum - 50, "eticheta": "person", "sev": "atentie"},
           {"id": "v", "tip": "camera_offline", "cam": 7, "ts": acum - 40, "sev": "atentie"},
           ep("vechi", ts=acum - 40 * 86400, sev="critic")]
    import jurnal
    monkeypatch.setattr(jurnal, "query", lambda **kw: [dict(e) for e in evs if e["ts"] >= kw.get("since", 0)])
    monkeypatch.setattr(rules, "event_severity", lambda e: e["sev"])
    ack.din_verdict(6, acum - 1000, "person", "gresit", "d-1", evenimente=evs)
    ack.din_verdict(6, acum - 2000, "person", "ok", "d-2", evenimente=evs)
    ack.set_state("i1", "fals", who="admin")
    ack.set_state("v", "confirmat", who="auto")          # auto: nu e verdict uman
    p = ack.precizie(30)
    tip = {r["cheie"]: r for r in p["pe_tip"]}
    assert tip["episod"] == {"cheie": "episod", "incidente": 3, "confirmate": 1, "false": 1,
                             "fara_verdict": 1, "precizie": 0.5}
    assert tip["intrus:person"]["precizie"] == 0.0
    assert tip["camera_offline"]["precizie"] is None and tip["camera_offline"]["fara_verdict"] == 1
    cam = {r["cheie"]: r for r in p["pe_camera"]}
    assert cam[6]["incidente"] == 3 and cam[7]["incidente"] == 2     # cel de acum 40 de zile nu intra
    assert p["total"]["incidente"] == 5 and p["zile"] == 30


def test_reaplicarea_citeste_verdictele_vechi(ack, monkeypatch):
    import jurnal
    import scena_web
    t_local = time.time() - 3600
    zi, hms = time.strftime("%Y%m%d", time.localtime(t_local)), time.strftime("%H%M%S", time.localtime(t_local))
    monkeypatch.setattr(scena_web, "feedback_citeste", lambda: {
        f"d-{zi}-{hms}-6-person": {"id": f"d-{zi}-{hms}-6-person", "verdict": "gresit", "cine": "telegram:S"},
        "scena-abc": {"id": "scena-abc", "verdict": "gresit"},                     # alt fel de verdict
    })
    evs = [ep("e1", ts=t_local + 30)]
    monkeypatch.setattr(jurnal, "query", lambda **kw: [e for e in evs if e["tip"] == kw.get("tip")])
    assert ack.reaplica_verdicte() == 1
    assert ack._load()["e1"]["stare"] == "fals"
    assert ack.reaplica_verdicte() == 1 and ack._load()["e1"]["verdicte"] == {f"d-{zi}-{hms}-6-person": "gresit"}
